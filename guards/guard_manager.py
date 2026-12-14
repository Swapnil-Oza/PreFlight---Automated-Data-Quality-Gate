"""
Guard Manager: Aggregates Schema Gate, Guard 1, Guard 2, Guard 3, and Kill Switch
into a single central export authorization decision independent of the UI.
"""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

from config.settings import (
    CORRUPTION_THRESHOLD_PCT,
    STATUS_BLOCKED,
    STATUS_READY,
    STATUS_REVIEW,
)
from guards.corruption_guard import evaluate_corruption_guard
from guards.injection_guard import evaluate_injection_guard
from guards.integrity_guard import evaluate_integrity_guard


def determine_export_eligibility(
    schema_valid: bool,
    guard_1_triggered: bool,
    kill_switch_on: bool,
    pending_mapping_confs: int,
    pending_row_reviews: int,
    unresolved_rejected_rows: int,
    clean_row_count: int,
) -> Tuple[bool, str, List[str]]:
    """
    Single central Python source of truth for export authorization and status banner.
    """
    reasons: List[str] = []

    if not schema_valid:
        reasons.append("Required target schema columns are missing or unmapped.")
    if guard_1_triggered:
        reasons.append(
            f"Guard 1 (Corruption Stop) triggered: error percentage exceeds {CORRUPTION_THRESHOLD_PCT:.0f}%."
        )
    if not kill_switch_on:
        reasons.append("Kill Switch is OFF (Read-Only Audit Mode active).")
    if pending_mapping_confs > 0:
        reasons.append(
            f"{pending_mapping_confs} header mapping(s) require explicit human confirmation."
        )
    if pending_row_reviews > 0:
        reasons.append(f"{pending_row_reviews} record(s) require human review decisions.")
    if unresolved_rejected_rows > 0:
        reasons.append(
            f"{unresolved_rejected_rows} invalid/rejected record(s) must be excluded or validly corrected."
        )
    if (
        schema_valid
        and not guard_1_triggered
        and clean_row_count == 0
        and pending_row_reviews == 0
        and unresolved_rejected_rows == 0
    ):
        reasons.append("Zero valid records remain for downstream export.")

    eligible = len(reasons) == 0

    if not schema_valid or guard_1_triggered or not kill_switch_on:
        status_banner = STATUS_BLOCKED
    elif (
        pending_mapping_confs > 0
        or pending_row_reviews > 0
        or unresolved_rejected_rows > 0
        or clean_row_count == 0
    ):
        status_banner = STATUS_REVIEW
    else:
        status_banner = STATUS_READY

    return eligible, status_banner, reasons


def evaluate_all_guards(
    schema_valid: bool,
    missing_required_cols: List[str],
    row_records: List[Dict[str, Any]],
    distinct_error_rows: int,
    total_rows: int,
    guard_3_hits: int,
    kill_switch_on: bool,
    pending_mapping_confs: int,
    pending_row_reviews: int,
    unresolved_rejected_rows: int,
    clean_row_count: int,
) -> Dict[str, Any]:
    """
    Execute all guards and compute aggregate guard statuses + export eligibility.
    """
    if not schema_valid:
        guard_statuses = [
            {
                "Guard": "Schema Gate",
                "Status": "BLOCKED",
                "Detail": f"Missing required column(s): {', '.join(missing_required_cols)}",
            },
            {
                "Guard": f"Guard 1: Corruption Stop (>{CORRUPTION_THRESHOLD_PCT:.0f}%)",
                "Status": "NOT RUN (Schema Failed)",
                "Detail": "Halted prior to row validation due to missing mandatory schema.",
            },
            {
                "Guard": "Guard 2: No Guessing PK/Amount",
                "Status": "ENFORCED",
                "Detail": "No missing keys or amounts invented.",
            },
            {
                "Guard": "Guard 3: Formula & Prompt Sanitizer",
                "Status": "STANDBY",
                "Detail": "Raw text preserved safely without formula evaluation.",
            },
            {
                "Guard": "Kill Switch (Auto-Clean & Export)",
                "Status": "ON" if kill_switch_on else "OFF (Read-Only)",
                "Detail": "Export disabled due to schema failure.",
            },
        ]
        eligible, banner, block_reasons = determine_export_eligibility(
            schema_valid=False,
            guard_1_triggered=False,
            kill_switch_on=kill_switch_on,
            pending_mapping_confs=pending_mapping_confs,
            pending_row_reviews=0,
            unresolved_rejected_rows=0,
            clean_row_count=0,
        )
        return {
            "guard_statuses": guard_statuses,
            "guard_1": {"triggered": False, "error_pct": 100.0},
            "guard_2": {"triggered": False},
            "guard_3": {"triggered": False},
            "export_eligible": eligible,
            "status_banner": banner,
            "block_reasons": block_reasons,
        }

    g1 = evaluate_corruption_guard(distinct_error_rows, total_rows)
    g2 = evaluate_integrity_guard(row_records)
    g3 = evaluate_injection_guard(guard_3_hits)

    eligible, banner, block_reasons = determine_export_eligibility(
        schema_valid=True,
        guard_1_triggered=g1["triggered"],
        kill_switch_on=kill_switch_on,
        pending_mapping_confs=pending_mapping_confs,
        pending_row_reviews=pending_row_reviews,
        unresolved_rejected_rows=unresolved_rejected_rows,
        clean_row_count=clean_row_count,
    )

    guard_statuses = [
        {
            "Guard": "Schema Gate",
            "Status": "PASSED",
            "Detail": "All 5 required target columns resolved uniquely.",
        },
        {
            "Guard": g1["guard"],
            "Status": g1["status"],
            "Detail": g1["detail"],
        },
        {
            "Guard": g2["guard"],
            "Status": g2["status"],
            "Detail": g2["detail"],
        },
        {
            "Guard": g3["guard"],
            "Status": g3["status"],
            "Detail": g3["detail"],
        },
        {
            "Guard": "Kill Switch (Auto-Clean & Export)",
            "Status": "ON" if kill_switch_on else "OFF (Read-Only Audit Mode)",
            "Detail": (
                "Safe auto-clean and export checks enabled."
                if kill_switch_on
                else "Read-Only Audit Mode: source data unmodified and downloads disabled."
            ),
        },
    ]

    return {
        "guard_statuses": guard_statuses,
        "guard_1": g1,
        "guard_2": g2,
        "guard_3": g3,
        "export_eligible": eligible,
        "status_banner": banner,
        "block_reasons": block_reasons,
    }
