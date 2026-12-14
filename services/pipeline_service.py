"""
Central pipeline orchestration service for PreFlight.
Coordinates ingestion/schema resolution, header mapping, cleaning, validation,
decision classification, guard evaluation, human review integration, export
authorization, and trace generation without any Streamlit UI dependencies.
"""

from __future__ import annotations

import datetime
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import pandas as pd

from config.settings import (
    DEFAULT_INPUT_COST_PER_1M,
    DEFAULT_OUTPUT_COST_PER_1M,
    REQUIRED_COLUMNS,
)
from core.cleaner import clean_and_prepare_rows
from core.data_loader import ingest_file_bytes
from core.decision_engine import classify_decisions
from core.execution_trace import build_dynamic_execution_trace, build_six_layer_summary
from core.export_manager import (
    build_clean_dataframe,
    build_diff_rows,
    build_error_report_dataframe,
)
from core.review_manager import apply_review_decisions
from core.schema import validate_schema_presence
from core.schema_mapper import compute_header_mappings
from guards.guard_manager import evaluate_all_guards


@dataclass
class PreFlightResult:
    """Complete structured output from a PreFlight validation run."""

    execution_id: str
    timestamp: str
    filename: str
    preset_key: Optional[str]
    preset_name: Optional[str]
    total_rows: int
    total_cols: int
    schema_valid: bool
    missing_required_cols: List[str]
    duplicate_raw_headers: List[str]
    mappings: List[Dict[str, Any]]
    mapping_meta: Dict[str, Any]
    row_records: List[Dict[str, Any]]
    clean_df: pd.DataFrame
    error_report_df: pd.DataFrame
    diff_rows: List[Dict[str, Any]]
    auto_fixed_count: int
    flagged_human_count: int
    rejected_count: int
    valid_clean_count: int
    distinct_error_rows: int
    error_pct: float
    guard_statuses: List[Dict[str, str]]
    guard_1_triggered: bool
    guard_2_triggered: bool
    guard_3_triggered: bool
    kill_switch_on: bool
    export_eligible: bool
    export_block_reasons: List[str]
    status_banner: str
    decision_summary: Dict[str, Any]
    six_layers: List[Dict[str, Any]]
    execution_trace: List[str]
    estimated_llm_cost: float
    rule_execution_cost: float
    total_estimated_cost: float


def run_preflight_pipeline(
    raw_df: pd.DataFrame,
    filename: str,
    execution_id: str,
    trigger_label: str = "Manual File Upload",
    preset_key: Optional[str] = None,
    preset_name: Optional[str] = None,
    duplicate_raw_headers: Optional[List[str]] = None,
    manual_overrides: Optional[Dict[str, Optional[str]]] = None,
    review_decisions: Optional[Dict[str, Dict[str, Any]]] = None,
    kill_switch_on: bool = True,
    api_key: Optional[str] = None,
    input_cost_per_1m: float = DEFAULT_INPUT_COST_PER_1M,
    output_cost_per_1m: float = DEFAULT_OUTPUT_COST_PER_1M,
    explicit_date_convention: Optional[str] = None,
) -> PreFlightResult:
    """Execute all six PreFlight layers end-to-end on an ingested DataFrame."""
    timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    duplicate_raw_headers = duplicate_raw_headers or []
    manual_overrides = manual_overrides or {}
    review_decisions = review_decisions or {}

    total_rows = int(raw_df.shape[0])
    total_cols = int(raw_df.shape[1])
    raw_headers = list(raw_df.columns)

    # 1. Smart Header Mapping
    mappings, mapping_meta = compute_header_mappings(
        raw_headers=raw_headers,
        manual_overrides=manual_overrides,
        api_key=api_key,
        input_cost_per_1m=input_cost_per_1m,
        output_cost_per_1m=output_cost_per_1m,
    )

    target_to_raw: Dict[str, str] = {}
    for m in mappings:
        t = m["target_col"]
        if t and not m["conflict"]:
            target_to_raw[t] = m["raw_header"]

    schema_valid, missing_required_cols = validate_schema_presence(target_to_raw)
    est_llm = float(mapping_meta["estimated_llm_cost"])

    # Halt prior to row cleaning if mandatory schema columns are missing
    if not schema_valid:
        guard_eval = evaluate_all_guards(
            schema_valid=False,
            missing_required_cols=missing_required_cols,
            row_records=[],
            distinct_error_rows=total_rows,
            total_rows=total_rows,
            guard_3_hits=0,
            kill_switch_on=kill_switch_on,
            pending_mapping_confs=mapping_meta["pending_confirmation_count"],
            pending_row_reviews=0,
            unresolved_rejected_rows=0,
            clean_row_count=0,
        )
        decision_summary = classify_decisions(mappings, [], kill_switch_on)
        trace = build_dynamic_execution_trace(
            trigger_label=trigger_label,
            filename=filename,
            total_rows=total_rows,
            total_cols=total_cols,
            mappings=mappings,
            mapping_meta=mapping_meta,
            duplicate_raw_headers=duplicate_raw_headers,
            missing_required_cols=missing_required_cols,
        )
        six_layers = build_six_layer_summary(
            execution_id=execution_id,
            trigger_label=trigger_label,
            filename=filename,
            total_rows=total_rows,
            total_cols=total_cols,
            raw_header_count=len(raw_headers),
            duplicate_header_count=len(duplicate_raw_headers),
            schema_valid=False,
            missing_required_cols=missing_required_cols,
            mapping_method_summary=mapping_meta["mapping_method_summary"],
            flagged_human_count=0,
            pending_mapping_confs=mapping_meta["pending_confirmation_count"],
            auto_fixed_count=0,
            clean_row_count=0,
            kill_switch_on=kill_switch_on,
            export_eligible=guard_eval["export_eligible"],
            guard_1_triggered=False,
            guard_2_triggered=False,
            guard_3_triggered=False,
            guard_3_hits=0,
            error_pct=100.0,
            estimated_llm_cost=est_llm,
        )
        return PreFlightResult(
            execution_id=execution_id,
            timestamp=timestamp,
            filename=filename,
            preset_key=preset_key,
            preset_name=preset_name,
            total_rows=total_rows,
            total_cols=total_cols,
            schema_valid=False,
            missing_required_cols=missing_required_cols,
            duplicate_raw_headers=duplicate_raw_headers,
            mappings=mappings,
            mapping_meta=mapping_meta,
            row_records=[],
            clean_df=pd.DataFrame(columns=REQUIRED_COLUMNS),
            error_report_df=build_error_report_dataframe(
                [],
                schema_valid=False,
                raw_headers=raw_headers,
                missing_required_cols=missing_required_cols,
            ),
            diff_rows=[],
            auto_fixed_count=0,
            flagged_human_count=0,
            rejected_count=total_rows,
            valid_clean_count=0,
            distinct_error_rows=total_rows,
            error_pct=100.0,
            guard_statuses=guard_eval["guard_statuses"],
            guard_1_triggered=False,
            guard_2_triggered=False,
            guard_3_triggered=False,
            kill_switch_on=kill_switch_on,
            export_eligible=guard_eval["export_eligible"],
            export_block_reasons=guard_eval["block_reasons"],
            status_banner=guard_eval["status_banner"],
            decision_summary=decision_summary,
            six_layers=six_layers,
            execution_trace=trace,
            estimated_llm_cost=est_llm,
            rule_execution_cost=0.0,
            total_estimated_cost=est_llm,
        )

    # 2. Clean & Validate Rows + Guard 3 Scan
    row_records, cleaning_stats = clean_and_prepare_rows(
        raw_df=raw_df,
        target_to_raw=target_to_raw,
        kill_switch_on=kill_switch_on,
        explicit_date_convention=explicit_date_convention,
    )

    # Distinct error rows counted prior to human fixes (for Guard 1)
    distinct_error_rows = sum(1 for r in row_records if len(r["issues"]) > 0)

    # 3. Apply Human Review Decisions
    apply_review_decisions(row_records, review_decisions, kill_switch_on)

    auto_fixed_count = sum(
        1
        for r in row_records
        if r["final_status"]
        in ("AUTO_CORRECTED", "AUTO_DEDUPLICATED", "PENDING_AUTO_CLEAN (READ-ONLY)")
        and len(r["corrections"]) > 0
    )
    flagged_human_count = sum(
        1 for r in row_records if r["final_status"] == "NEEDS_REVIEW"
    )
    rejected_count = sum(
        1
        for r in row_records
        if r["final_status"] in ("REJECTED", "EXCLUDED_BY_HUMAN")
    )
    unresolved_rejected_rows = sum(
        1 for r in row_records if r["final_status"] == "REJECTED"
    )
    clean_row_count = sum(1 for r in row_records if r["include_in_clean"])

    # 4. Evaluate All Guards & Central Export Eligibility
    guard_eval = evaluate_all_guards(
        schema_valid=True,
        missing_required_cols=[],
        row_records=row_records,
        distinct_error_rows=distinct_error_rows,
        total_rows=total_rows,
        guard_3_hits=cleaning_stats["guard_3_hits"],
        kill_switch_on=kill_switch_on,
        pending_mapping_confs=mapping_meta["pending_confirmation_count"],
        pending_row_reviews=flagged_human_count,
        unresolved_rejected_rows=unresolved_rejected_rows,
        clean_row_count=clean_row_count,
    )
    g1 = guard_eval["guard_1"]
    g2 = guard_eval["guard_2"]
    g3 = guard_eval["guard_3"]

    clean_df = build_clean_dataframe(
        row_records=row_records,
        guard_1_triggered=g1["triggered"],
        export_eligible=guard_eval["export_eligible"],
    )
    error_report_df = build_error_report_dataframe(row_records, schema_valid=True)
    diff_rows = build_diff_rows(row_records)
    decision_summary = classify_decisions(mappings, row_records, kill_switch_on)

    trace = build_dynamic_execution_trace(
        trigger_label=trigger_label,
        filename=filename,
        total_rows=total_rows,
        total_cols=total_cols,
        mappings=mappings,
        mapping_meta=mapping_meta,
        duplicate_raw_headers=duplicate_raw_headers,
        missing_required_cols=[],
        cleaning_stats=cleaning_stats,
        guard_1_info=g1,
        export_eligible=guard_eval["export_eligible"],
        status_banner=guard_eval["status_banner"],
        block_reasons=guard_eval["block_reasons"],
        clean_row_count=int(clean_df.shape[0]),
    )

    six_layers = build_six_layer_summary(
        execution_id=execution_id,
        trigger_label=trigger_label,
        filename=filename,
        total_rows=total_rows,
        total_cols=total_cols,
        raw_header_count=len(raw_headers),
        duplicate_header_count=len(duplicate_raw_headers),
        schema_valid=True,
        missing_required_cols=[],
        mapping_method_summary=mapping_meta["mapping_method_summary"],
        flagged_human_count=flagged_human_count,
        pending_mapping_confs=mapping_meta["pending_confirmation_count"],
        auto_fixed_count=auto_fixed_count,
        clean_row_count=int(clean_df.shape[0]),
        kill_switch_on=kill_switch_on,
        export_eligible=guard_eval["export_eligible"],
        guard_1_triggered=g1["triggered"],
        guard_2_triggered=g2["triggered"],
        guard_3_triggered=g3["triggered"],
        guard_3_hits=cleaning_stats["guard_3_hits"],
        error_pct=g1["error_pct"],
        estimated_llm_cost=est_llm,
    )

    return PreFlightResult(
        execution_id=execution_id,
        timestamp=timestamp,
        filename=filename,
        preset_key=preset_key,
        preset_name=preset_name,
        total_rows=total_rows,
        total_cols=total_cols,
        schema_valid=True,
        missing_required_cols=[],
        duplicate_raw_headers=duplicate_raw_headers,
        mappings=mappings,
        mapping_meta=mapping_meta,
        row_records=row_records,
        clean_df=clean_df,
        error_report_df=error_report_df,
        diff_rows=diff_rows,
        auto_fixed_count=auto_fixed_count,
        flagged_human_count=flagged_human_count,
        rejected_count=rejected_count,
        valid_clean_count=int(clean_df.shape[0]),
        distinct_error_rows=distinct_error_rows,
        error_pct=g1["error_pct"],
        guard_statuses=guard_eval["guard_statuses"],
        guard_1_triggered=g1["triggered"],
        guard_2_triggered=g2["triggered"],
        guard_3_triggered=g3["triggered"],
        kill_switch_on=kill_switch_on,
        export_eligible=guard_eval["export_eligible"],
        export_block_reasons=guard_eval["block_reasons"],
        status_banner=guard_eval["status_banner"],
        decision_summary=decision_summary,
        six_layers=six_layers,
        execution_trace=trace,
        estimated_llm_cost=est_llm,
        rule_execution_cost=0.0,
        total_estimated_cost=est_llm,
    )


def run_preflight_from_bytes(
    file_bytes: bytes,
    filename: str,
    execution_id: str,
    **pipeline_kwargs: Any,
) -> Dict[str, Any]:
    """Convenience helper to ingest raw bytes and execute the full pipeline."""
    df, _, dup_headers, err = ingest_file_bytes(file_bytes, filename)
    if err or df is None:
        return {"ok": False, "error": err or "Unable to parse file.", "result": None}
    res = run_preflight_pipeline(
        raw_df=df,
        filename=filename,
        execution_id=execution_id,
        duplicate_raw_headers=dup_headers,
        **pipeline_kwargs,
    )
    return {"ok": True, "error": None, "result": res}
