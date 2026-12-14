"""
Execution trace generator for PreFlight.
Dynamically constructs chronological execution events and the six-layer summary.
"""

from __future__ import annotations

from typing import Any, Dict, List


def build_six_layer_summary(
    execution_id: str,
    trigger_label: str,
    filename: str,
    total_rows: int,
    total_cols: int,
    raw_header_count: int,
    duplicate_header_count: int,
    schema_valid: bool,
    missing_required_cols: List[str],
    mapping_method_summary: str,
    flagged_human_count: int,
    pending_mapping_confs: int,
    auto_fixed_count: int,
    clean_row_count: int,
    kill_switch_on: bool,
    export_eligible: bool,
    guard_1_triggered: bool,
    guard_2_triggered: bool,
    guard_3_triggered: bool,
    guard_3_hits: int,
    error_pct: float,
    estimated_llm_cost: float,
) -> List[Dict[str, Any]]:
    """Build the structured six-layer execution architecture summary dynamically."""
    if not schema_valid:
        return [
            {
                "layer": "1. Trigger",
                "status": "ACTIVE",
                "summary": f"Triggered by {trigger_label} for '{filename}'.",
                "metrics": f"{total_rows} rows",
            },
            {
                "layer": "2. Data",
                "status": "INGESTED",
                "summary": f"Preserved original data ({total_rows} rows, {total_cols} columns).",
                "metrics": f"{raw_header_count} headers",
            },
            {
                "layer": "3. Decide",
                "status": "FAILED",
                "summary": f"Schema mapping failed: missing {', '.join(missing_required_cols)}.",
                "metrics": f"Method: {mapping_method_summary}",
            },
            {
                "layer": "4. Act",
                "status": "HALTED",
                "summary": "No cleaning or export performed because required schema failed.",
                "metrics": "0 rows cleaned",
            },
            {
                "layer": "5. Guard",
                "status": "BLOCKED",
                "summary": f"Mandatory schema gate rejected dataset (missing {', '.join(missing_required_cols)}).",
                "metrics": "Export blocked",
            },
            {
                "layer": "6. Observe",
                "status": "LOGGED",
                "summary": f"Execution {execution_id} recorded in session audit log.",
                "metrics": f"Est. LLM ${estimated_llm_cost:.6f} | Rule $0.00",
            },
        ]

    return [
        {
            "layer": "1. Trigger",
            "status": "COMPLETED",
            "summary": f"Initiated via {trigger_label} for '{filename}'.",
            "metrics": f"Exec ID: {execution_id}",
        },
        {
            "layer": "2. Data",
            "status": "COMPLETED",
            "summary": f"Ingested and preserved {total_rows} original rows x {total_cols} columns.",
            "metrics": f"{raw_header_count} headers ({duplicate_header_count} dup)",
        },
        {
            "layer": "3. Decide",
            "status": (
                "NEEDS HUMAN"
                if (flagged_human_count > 0 or pending_mapping_confs > 0)
                else "COMPLETED"
            ),
            "summary": (
                f"Rule engine validated {total_rows} rows; mapper used {mapping_method_summary}; "
                f"{flagged_human_count + pending_mapping_confs} item(s) pending human decision."
            ),
            "metrics": f"Rule: {total_rows} rows | Pending Human: {flagged_human_count}",
        },
        {
            "layer": "4. Act",
            "status": (
                "READ-ONLY"
                if not kill_switch_on
                else ("AUTHORIZED" if export_eligible else "WITHHELD")
            ),
            "summary": (
                "Read-Only Audit Mode active (no automatic edits or exports)."
                if not kill_switch_on
                else f"Auto-fixed {auto_fixed_count} row(s); {clean_row_count} clean row(s) staged."
            ),
            "metrics": f"Export Eligible: {'Yes' if export_eligible else 'No'}",
        },
        {
            "layer": "5. Guard",
            "status": (
                "BLOCKED"
                if guard_1_triggered
                else ("ALERT" if (guard_2_triggered or guard_3_triggered) else "PASSED")
            ),
            "summary": (
                f"Guard 1 triggered ({error_pct:.1f}% > 20%)."
                if guard_1_triggered
                else f"Guard 1 passed ({error_pct:.1f}% <= 20%); Guard 2/3 enforced."
            ),
            "metrics": f"G3 Hits: {guard_3_hits}",
        },
        {
            "layer": "6. Observe",
            "status": "LOGGED",
            "summary": "Recorded execution metrics, guard outcomes, and cost in session audit trail.",
            "metrics": f"Est. LLM ${estimated_llm_cost:.6f} | Rule $0.00",
        },
    ]


def build_dynamic_execution_trace(
    trigger_label: str,
    filename: str,
    total_rows: int,
    total_cols: int,
    mappings: List[Dict[str, Any]],
    mapping_meta: Dict[str, Any],
    duplicate_raw_headers: List[str],
    missing_required_cols: List[str],
    cleaning_stats: Dict[str, Any] | None = None,
    guard_1_info: Dict[str, Any] | None = None,
    export_eligible: bool = False,
    status_banner: str = "",
    block_reasons: List[str] | None = None,
    clean_row_count: int = 0,
) -> List[str]:
    """Generate a chronological execution trace strictly from actual runtime events."""
    trace: List[str] = [
        f"Trigger: {trigger_label} — '{filename}' ({total_rows} rows x {total_cols} columns)."
    ]

    for m in mappings:
        t = m.get("target_col")
        if m["raw_header"] != t and t and not m.get("conflict"):
            trace.append(
                f"Header mapper ({m['method']}, conf {m['confidence']:.2f}): "
                f"'{m['raw_header']}' -> '{t}' [{m['status']}]."
            )

    if duplicate_raw_headers:
        trace.append(
            f"Warning: Duplicate incoming header names detected: {', '.join(duplicate_raw_headers)}."
        )
    if mapping_meta.get("conflicts"):
        trace.append(
            f"Mapping conflict blocked auto-selection for target(s): {', '.join(mapping_meta['conflicts'])}."
        )
    if mapping_meta.get("llm_error"):
        trace.append(f"Header mapper note: {mapping_meta['llm_error']}")

    resolved_count = 5 - len(missing_required_cols)
    trace.append(f"Schema check: {resolved_count}/5 required target columns resolved.")

    if missing_required_cols:
        trace.append(
            f"Guard BLOCKED execution: Missing required schema column(s): {', '.join(missing_required_cols)}."
        )
        return trace

    trace.append("Deterministic Python validation started.")
    stats = cleaning_stats or {}
    if stats.get("whitespace_trimmed"):
        trace.append(
            f"Whitespace normalized across {stats['whitespace_trimmed']} field value(s)."
        )
    if stats.get("date_normalized"):
        trace.append(
            f"Dates normalized to YYYY-MM-DD in {stats['date_normalized']} record(s)."
        )
    if stats.get("category_normalized"):
        trace.append(
            f"Category casing normalized in {stats['category_normalized']} record(s)."
        )
    if stats.get("currency_normalized"):
        trace.append(
            f"Currency formatting normalized in {stats['currency_normalized']} record(s)."
        )
    if stats.get("exact_duplicates"):
        trace.append(
            f"Deduplicated {stats['exact_duplicates']} exact non-conflicting duplicate row(s)."
        )
    if stats.get("conflicting_duplicate_ids"):
        trace.append(
            "Guard 2 escalated conflicting duplicate order_id(s): "
            f"{', '.join(stats['conflicting_duplicate_ids'])}."
        )
    if stats.get("guard_3_hits"):
        trace.append(
            f"Guard 3 detected and sanitized {stats['guard_3_hits']} formula/prompt-injection trigger(s)."
        )

    if guard_1_info and guard_1_info.get("triggered"):
        trace.append(f"Guard 1 BLOCKED execution: {guard_1_info.get('detail')}")

    if export_eligible:
        trace.append(
            f"Export authorized: {clean_row_count} validated record(s) READY FOR DOWNSTREAM."
        )
    else:
        trace.append(
            f"Export withheld ({status_banner}): {'; '.join(block_reasons or [])}"
        )

    return trace
