"""
Session audit logger for PreFlight.
Builds structured execution audit records and maintains session history.
"""

from __future__ import annotations

import datetime
from typing import Any, Dict, List


def generate_execution_id(counter: int, now: datetime.datetime | None = None) -> str:
    """Generate a deterministic formatted Execution ID from sequence counter."""
    dt = now or datetime.datetime.now()
    return f"PF-{dt.strftime('%Y%m%d')}-{counter:03d}"


def build_audit_record(result: Any) -> Dict[str, Any]:
    """Convert a PreFlightResult into a flat session audit table record."""
    guard_summary = "; ".join(
        f"{g['Guard'].split(':')[0]}={g['Status']}"
        for g in result.guard_statuses[:4]
    )
    return {
        "Execution ID": result.execution_id,
        "Timestamp": result.timestamp,
        "Filename": result.filename,
        "Preset": result.preset_name or "Uploaded File",
        "Total Rows": result.total_rows,
        "Valid Clean Rows": result.valid_clean_count,
        "Auto-Corrected Rows": result.auto_fixed_count,
        "Human-Review Rows": result.flagged_human_count,
        "Rejected/Excluded Rows": result.rejected_count,
        "Error %": result.error_pct,
        "Guard Statuses": guard_summary,
        "Mapping Method": result.mapping_meta.get(
            "mapping_method_summary", "Fuzzy Matching"
        ),
        "Est. LLM Cost ($)": result.estimated_llm_cost,
        "Rule Cost ($)": result.rule_execution_cost,
        "Total Est. Cost ($)": result.total_estimated_cost,
        "Final Status": result.status_banner,
    }


def upsert_session_audit_log(
    audit_log: List[Dict[str, Any]], result: Any
) -> List[Dict[str, Any]]:
    """Insert or update the execution entry in the session audit log."""
    entry = build_audit_record(result)
    for idx, existing in enumerate(audit_log):
        if existing.get("Execution ID") == result.execution_id:
            audit_log[idx] = entry
            return audit_log
    audit_log.insert(0, entry)
    return audit_log


def filter_audit_log(
    audit_log: List[Dict[str, Any]], status_filter: str = "ALL"
) -> List[Dict[str, Any]]:
    """Filter session audit records by final execution status."""
    if not status_filter or status_filter == "ALL":
        return list(audit_log)
    return [e for e in audit_log if e.get("Final Status") == status_filter]
