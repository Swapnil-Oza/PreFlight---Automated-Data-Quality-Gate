"""
Human-in-the-loop Review Manager for PreFlight.
Applies Approve, Exclude, and Edit & Approve decisions while enforcing mandatory
deterministic validation and preserving full reviewer decision history.
"""

from __future__ import annotations

import datetime
from typing import Any, Dict, List, Set

from core.schema import safe_str
from core.validator import validate_edited_record
from guards.integrity_guard import check_approval_integrity


def get_pending_review_records(row_records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Return records currently awaiting human review or flagged with unresolved issues."""
    return [
        r
        for r in row_records
        if r.get("issues") or r.get("reviewer_decision") is not None
    ]


def _effective_order_id(
    rec: Dict[str, Any], review_decisions: Dict[str, Dict[str, Any]]
) -> str:
    dec = review_decisions.get(rec["row_uid"])
    if dec and dec.get("action") == "EDIT_APPROVE" and dec.get("edited_values"):
        return safe_str(dec["edited_values"].get("order_id")).strip()
    return safe_str(rec["proposed_values"].get("order_id")).strip()


def apply_review_decisions(
    row_records: List[Dict[str, Any]],
    review_decisions: Dict[str, Dict[str, Any]],
    kill_switch_on: bool,
) -> List[Dict[str, Any]]:
    """
    Apply reviewer decisions onto cleaned/validated row_records and assign final_status.
    Reviewer approvals can NEVER bypass mandatory schema or uniqueness validation.
    """
    for rec in row_records:
        uid = rec["row_uid"]
        dec = review_decisions.get(uid)

        if rec["auto_dedup"] and not rec["issues"]:
            rec["final_status"] = "AUTO_DEDUPLICATED"
            rec["include_in_clean"] = False
            continue

        if not rec["issues"]:
            if rec["corrections"]:
                rec["final_status"] = (
                    "AUTO_CORRECTED"
                    if kill_switch_on
                    else "PENDING_AUTO_CLEAN (READ-ONLY)"
                )
            else:
                rec["final_status"] = "VALID"
            rec["include_in_clean"] = kill_switch_on
            continue

        if not kill_switch_on:
            rec["final_status"] = (
                "NEEDS_REVIEW"
                if any(i["severity"] == "HUMAN_REVIEW" for i in rec["issues"])
                else "REJECTED"
            )
            rec["include_in_clean"] = False
            continue

        if dec:
            action = dec.get("action")
            if action == "EXCLUDE":
                rec["reviewer_decision"] = dec
                rec["final_status"] = "EXCLUDED_BY_HUMAN"
                rec["include_in_clean"] = False
                continue

            if action in ("APPROVE", "EDIT_APPROVE"):
                candidate_vals = (
                    dict(dec["edited_values"])
                    if action == "EDIT_APPROVE" and dec.get("edited_values")
                    else dict(rec["proposed_values"])
                )
                other_oids: Set[str] = set()
                for other in row_records:
                    if other["row_uid"] == uid or other["auto_dedup"]:
                        continue
                    o_dec = review_decisions.get(other["row_uid"])
                    if o_dec and o_dec.get("action") == "EXCLUDE":
                        continue
                    oid_other = _effective_order_id(other, review_decisions)
                    if oid_other:
                        other_oids.add(oid_other)

                is_ok, norm_vals, val_errs = check_approval_integrity(
                    candidate_vals, other_oids, validate_edited_record
                )
                if is_ok:
                    rec["working_values"] = norm_vals
                    rec["reviewer_decision"] = dec
                    rec["final_status"] = (
                        "EDITED_AND_APPROVED"
                        if action == "EDIT_APPROVE"
                        else "APPROVED_BY_HUMAN"
                    )
                    rec["include_in_clean"] = True
                    continue

                rec["reviewer_decision"] = {
                    **dec,
                    "validation_rejected": True,
                    "rejection_reasons": val_errs,
                }

        has_hard_reject = any(i["severity"] == "REJECTED" for i in rec["issues"])
        has_human_review = any(i["severity"] == "HUMAN_REVIEW" for i in rec["issues"])
        rec["final_status"] = (
            "NEEDS_REVIEW"
            if has_human_review
            else ("REJECTED" if has_hard_reject else "NEEDS_REVIEW")
        )
        rec["include_in_clean"] = False

    return row_records


def record_reviewer_action(
    history: List[Dict[str, Any]],
    execution_id: str,
    row_uid: str,
    order_id: str,
    action: str,
    note: str,
) -> Dict[str, Any]:
    """Create a timestamped reviewer history entry and prepend it to history."""
    entry = {
        "Timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "Execution ID": execution_id,
        "Row UID": row_uid,
        "Order ID": order_id,
        "Action": action,
        "Note": note,
    }
    history.insert(0, entry)
    return entry
