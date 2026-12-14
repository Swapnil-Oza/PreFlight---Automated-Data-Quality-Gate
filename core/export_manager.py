"""
Export Manager for PreFlight.
Generates clean output DataFrames, error/audit reports, before-after diffs, and
CSV bytes with mandatory independent export authorization and formula protection.
"""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from config.settings import REQUIRED_COLUMNS
from core.schema import safe_str
from guards.guard_manager import determine_export_eligibility
from guards.injection_guard import protect_dataframe_for_csv

ERROR_REPORT_COLUMNS: List[str] = [
    "original_row_number",
    "row_uid",
    "order_id",
    "original_values",
    "error_type",
    "error_description",
    "applied_correction",
    "reviewer_decision",
    "final_record_status",
]


def dataframe_to_safe_csv_bytes(df: pd.DataFrame) -> bytes:
    """Serialize DataFrame to UTF-8 CSV bytes with formula-injection protection."""
    safe_df = protect_dataframe_for_csv(df)
    return safe_df.to_csv(index=False).encode("utf-8")


def build_clean_dataframe(
    row_records: List[Dict[str, Any]],
    guard_1_triggered: bool,
    export_eligible: bool,
) -> pd.DataFrame:
    """
    Build clean output DataFrame containing only validated/approved records.
    Returns an empty schema-typed DataFrame if Guard 1 blocked the dataset.
    """
    if guard_1_triggered:
        return pd.DataFrame(columns=REQUIRED_COLUMNS)
    clean_rows = [
        r["working_values"]
        for r in row_records
        if r.get("include_in_clean")
        and r.get("final_status") not in ("EXCLUDED_BY_HUMAN", "REJECTED", "NEEDS_REVIEW", "AUTO_DEDUPLICATED")
    ]
    if not clean_rows:
        return pd.DataFrame(columns=REQUIRED_COLUMNS)
    return pd.DataFrame(clean_rows, columns=REQUIRED_COLUMNS)


def build_error_report_dataframe(
    row_records: List[Dict[str, Any]],
    schema_valid: bool = True,
    raw_headers: Optional[List[str]] = None,
    missing_required_cols: Optional[List[str]] = None,
) -> pd.DataFrame:
    """Build detailed error and correction audit report DataFrame."""
    if not schema_valid:
        return pd.DataFrame(
            [
                {
                    "original_row_number": 0,
                    "row_uid": "SCHEMA",
                    "order_id": "",
                    "original_values": json.dumps({"headers": raw_headers or []}),
                    "error_type": "MISSING_REQUIRED_SCHEMA",
                    "error_description": (
                        f"Missing required column(s): {', '.join(missing_required_cols or [])}"
                    ),
                    "applied_correction": "None",
                    "reviewer_decision": "Hard Rejection",
                    "final_record_status": "BLOCKED_BY_SCHEMA",
                }
            ],
            columns=ERROR_REPORT_COLUMNS,
        )

    entries: List[Dict[str, Any]] = []
    for r in row_records:
        if (
            r.get("issues")
            or r.get("corrections")
            or r.get("auto_dedup")
            or r.get("reviewer_decision")
        ):
            err_types = (
                ", ".join(i["code"] for i in r["issues"])
                if r["issues"]
                else (
                    "EXACT_DUPLICATE_DEDUP" if r["auto_dedup"] else "SAFE_AUTO_FORMAT"
                )
            )
            err_descs = (
                " | ".join(i["desc"] for i in r["issues"])
                if r["issues"]
                else (
                    "Exact duplicate row deduplicated safely"
                    if r["auto_dedup"]
                    else "Safe reversible formatting normalization"
                )
            )
            dec_info = r.get("reviewer_decision")
            if dec_info:
                dec_label = dec_info.get("action", "Pending")
                if dec_info.get("validation_rejected"):
                    dec_label += " (Blocked by validator)"
            elif r["final_status"] in ("NEEDS_REVIEW", "REJECTED"):
                dec_label = "Pending Human Decision"
            else:
                dec_label = "Not Required"

            entries.append(
                {
                    "original_row_number": r["orig_row_num"],
                    "row_uid": r["row_uid"],
                    "order_id": safe_str(r["orig_values"].get("order_id")),
                    "original_values": json.dumps(
                        {k: safe_str(v) for k, v in r["orig_values"].items()},
                        ensure_ascii=False,
                    ),
                    "error_type": err_types,
                    "error_description": err_descs,
                    "applied_correction": (
                        "; ".join(r["corrections"]) if r["corrections"] else "None"
                    ),
                    "reviewer_decision": dec_label,
                    "final_record_status": r["final_status"],
                }
            )

    return pd.DataFrame(entries, columns=ERROR_REPORT_COLUMNS)


def build_diff_rows(row_records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Build before-and-after diff rows for modified, flagged, or excluded records."""
    diff_rows: List[Dict[str, Any]] = []
    for r in row_records:
        changed_cols = [
            col
            for col in REQUIRED_COLUMNS
            if safe_str(r["orig_values"].get(col))
            != safe_str(r["working_values"].get(col))
        ]
        if (
            changed_cols
            or r.get("corrections")
            or r.get("issues")
            or r.get("final_status") != "VALID"
        ):
            diff_rows.append(
                {
                    "row_uid": r["row_uid"],
                    "orig_row": r["orig_row_num"],
                    "status": r["final_status"],
                    "changed_fields": (
                        ", ".join(changed_cols) if changed_cols else "None"
                    ),
                    "original_snapshot": " | ".join(
                        f"{c}={safe_str(r['orig_values'].get(c))}"
                        for c in REQUIRED_COLUMNS
                    ),
                    "cleaned_snapshot": " | ".join(
                        f"{c}={safe_str(r['working_values'].get(c))}"
                        for c in REQUIRED_COLUMNS
                    ),
                    "notes": "; ".join(r["corrections"])
                    or " | ".join(i["desc"] for i in r["issues"])
                    or "Excluded / Dedup",
                }
            )
    return diff_rows


def export_clean_csv_if_authorized(
    clean_df: pd.DataFrame,
    schema_valid: bool,
    guard_1_triggered: bool,
    kill_switch_on: bool,
    pending_mapping_confs: int,
    pending_row_reviews: int,
    unresolved_rejected_rows: int,
) -> Tuple[bool, Optional[bytes], List[str]]:
    """
    Independently verify export authorization before returning clean CSV bytes.
    Disabling a UI button alone is never relied upon for security.
    """
    eligible, _, reasons = determine_export_eligibility(
        schema_valid=schema_valid,
        guard_1_triggered=guard_1_triggered,
        kill_switch_on=kill_switch_on,
        pending_mapping_confs=pending_mapping_confs,
        pending_row_reviews=pending_row_reviews,
        unresolved_rejected_rows=unresolved_rejected_rows,
        clean_row_count=int(clean_df.shape[0]),
    )
    if not eligible:
        return False, None, reasons
    return True, dataframe_to_safe_csv_bytes(clean_df), []


def export_error_report_csv_if_authorized(
    error_report_df: pd.DataFrame,
    export_eligible: bool,
    block_reasons: Optional[List[str]] = None,
) -> Tuple[bool, Optional[bytes], List[str]]:
    """
    Return protected error report CSV bytes only when export authorization passes.
    """
    if not export_eligible:
        return False, None, block_reasons or ["Export authorization withheld."]
    return True, dataframe_to_safe_csv_bytes(error_report_df), []
