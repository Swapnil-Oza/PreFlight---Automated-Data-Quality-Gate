"""
Guard 2: Integrity Guard (No Guessing Primary Keys or Amounts).
Prevents fabricating missing identifiers or amounts, escalates conflicting duplicates,
and blocks approval of records that violate mandatory integrity constraints.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Set, Tuple

INTEGRITY_CODES = ("MISSING_ORDER_ID", "MISSING_AMOUNT", "CONFLICTING_DUPLICATE")


def evaluate_integrity_guard(row_records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Inspect validated row records for Guard 2 integrity triggers."""
    missing_pk_count = 0
    missing_amt_count = 0
    conflict_dup_count = 0

    for rec in row_records:
        for issue in rec.get("issues", []):
            code = issue.get("code", "")
            if code == "MISSING_ORDER_ID":
                missing_pk_count += 1
            elif code == "MISSING_AMOUNT":
                missing_amt_count += 1
            elif code == "CONFLICTING_DUPLICATE":
                conflict_dup_count += 1

    triggered = (missing_pk_count + missing_amt_count + conflict_dup_count) > 0
    return {
        "guard": "Guard 2: No Guessing PK/Amount",
        "status": "TRIGGERED (Escalated)" if triggered else "PASSED",
        "triggered": triggered,
        "missing_order_ids": missing_pk_count,
        "missing_amounts": missing_amt_count,
        "conflicting_duplicates": conflict_dup_count,
        "detail": (
            "Missing keys/amounts or conflicting duplicates detected; never fabricated or auto-selected."
            if triggered
            else "No missing primary keys, missing amounts, or conflicting duplicates."
        ),
    }


def verify_no_fabrication(
    row_records: List[Dict[str, Any]],
) -> Tuple[bool, List[str]]:
    """
    Assert that no record with a missing original order_id or amount was silently
    filled with an auto-generated value without explicit human edit.
    """
    violations: List[str] = []
    for rec in row_records:
        uid = rec.get("row_uid", "UNKNOWN")
        dec = rec.get("reviewer_decision") or {}
        was_edited = dec.get("action") == "EDIT_APPROVE" and not dec.get("validation_rejected")
        if was_edited:
            continue
        for issue in rec.get("issues", []):
            if issue.get("code") in ("MISSING_ORDER_ID", "MISSING_AMOUNT") and rec.get("include_in_clean"):
                violations.append(f"{uid}: {issue.get('code')} appeared in clean output without edit.")
    return len(violations) == 0, violations


def check_approval_integrity(
    candidate_values: Dict[str, Any],
    other_active_order_ids: Set[str],
    record_validator: Callable[[Dict[str, Any], Set[str]], Tuple[bool, Dict[str, Any], List[str]]],
) -> Tuple[bool, Dict[str, Any], List[str]]:
    """Verify a record passes full validation and uniqueness before reviewer approval."""
    return record_validator(candidate_values, other_active_order_ids)
