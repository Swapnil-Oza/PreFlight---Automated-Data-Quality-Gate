"""
Decision Engine for PreFlight.
Classifies every gate decision into RULE, MODEL, or HUMAN and builds an
explainable decision matrix for auditability.
"""

from __future__ import annotations

from typing import Any, Dict, List


def classify_decisions(
    mappings: List[Dict[str, Any]],
    row_records: List[Dict[str, Any]],
    kill_switch_on: bool,
) -> Dict[str, Any]:
    """
    Classify header mapping, validation, and escalation decisions into RULE, MODEL, or HUMAN.
    """
    matrix: List[Dict[str, str]] = []
    counts = {"RULE": 0, "MODEL": 0, "HUMAN": 0}

    # 1. Header mapping decisions
    for m in mappings:
        method = m.get("method", "Fuzzy Matching")
        if m.get("needs_confirmation") or m.get("conflict"):
            actor = "HUMAN"
            counts["HUMAN"] += 1
            reason = (
                f"Header '{m['raw_header']}' has conflict or confidence {m['confidence']:.2f} < 0.90; "
                "escalated for explicit human confirmation."
            )
        elif method == "Manual Mapping":
            actor = "HUMAN"
            counts["HUMAN"] += 1
            reason = f"Human manually confirmed '{m['raw_header']}' -> '{m.get('target_col')}'."
        elif method == "LLM Mapping":
            actor = "MODEL"
            counts["MODEL"] += 1
            reason = (
                f"Optional LLM suggested '{m['raw_header']}' -> '{m.get('target_col')}' "
                f"(confidence {m['confidence']:.2f})."
            )
        else:
            actor = "RULE"
            counts["RULE"] += 1
            reason = (
                f"Deterministic synonym/fuzzy rule mapped '{m['raw_header']}' -> "
                f"'{m.get('target_col')}' (score {m['confidence']:.2f})."
            )
        matrix.append(
            {
                "scope": f"Header: {m['raw_header']}",
                "actor": actor,
                "outcome": m.get("status", ""),
                "rationale": reason,
            }
        )

    # 2. Row-level validation & triage summary
    rule_valid_or_fixed = 0
    rule_hard_reject = 0
    human_escalated = 0
    human_resolved = 0

    for r in row_records:
        status = r.get("final_status", "")
        if status in ("VALID", "AUTO_CORRECTED", "AUTO_DEDUPLICATED", "PENDING_AUTO_CLEAN (READ-ONLY)"):
            rule_valid_or_fixed += 1
        elif status == "REJECTED":
            rule_hard_reject += 1
        elif status == "NEEDS_REVIEW":
            human_escalated += 1
        elif status in ("APPROVED_BY_HUMAN", "EDITED_AND_APPROVED", "EXCLUDED_BY_HUMAN"):
            human_resolved += 1

    if row_records:
        counts["RULE"] += rule_valid_or_fixed + rule_hard_reject
        counts["HUMAN"] += human_escalated + human_resolved

        matrix.append(
            {
                "scope": "Deterministic Schema & Range Rules",
                "actor": "RULE",
                "outcome": f"{rule_valid_or_fixed} passed/auto-fixed, {rule_hard_reject} rejected",
                "rationale": (
                    "Required fields, numeric bounds (>0, <=50,000), allowed categories, "
                    "and security sanitization always run deterministically in Python."
                ),
            }
        )
        if human_escalated > 0 or human_resolved > 0:
            matrix.append(
                {
                    "scope": "Ambiguous / Conflicting / Flagged Records",
                    "actor": "HUMAN",
                    "outcome": f"{human_escalated} pending, {human_resolved} resolved",
                    "rationale": (
                        "Conflicting duplicates, ambiguous dates, invalid categories, and "
                        "flagged injections require explicit human judgment."
                    ),
                }
            )

    matrix.append(
        {
            "scope": "Kill Switch & Guard Authorization",
            "actor": "RULE",
            "outcome": "ENABLED" if kill_switch_on else "READ-ONLY AUDIT MODE",
            "rationale": "Safety gates and export authorization are enforced strictly in Python code.",
        }
    )
    counts["RULE"] += 1

    return {
        "counts": counts,
        "matrix": matrix,
    }
