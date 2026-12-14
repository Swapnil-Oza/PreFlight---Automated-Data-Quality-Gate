"""
Deterministic validation engine for PreFlight.
Validates amounts, categories, required fields, duplicates, and reviewer edits
using pure Python business rules. Never invents missing keys or amounts.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Set, Tuple

from config.settings import ALLOWED_CATEGORIES, MAX_AMOUNT
from core.date_normalizer import parse_and_validate_date
from core.schema import (
    is_null_like,
    looks_like_plain_number,
    safe_str,
    validate_category_value,
)
from guards.injection_guard import scan_text_for_injection


def parse_and_validate_amount(
    raw_val: Any,
) -> Tuple[str, Optional[float], Optional[str], Optional[str]]:
    """
    Strictly parse and validate transaction amount (> 0 and <= 50,000).
    Never invents missing values and never corrupts plain negative numbers.
    """
    if is_null_like(raw_val):
        return "MISSING", None, None, "MISSING_AMOUNT"

    if isinstance(raw_val, bool):
        return "INVALID", None, None, "INVALID_AMOUNT"

    parsed: Optional[float] = None
    correction: Optional[str] = None

    if isinstance(raw_val, (int, float)):
        val_f = float(raw_val)
        if math.isnan(val_f) or math.isinf(val_f):
            return "INVALID", None, None, "INVALID_AMOUNT"
        parsed = val_f
    else:
        text = safe_str(raw_val).strip()
        if not looks_like_plain_number(text):
            return "INVALID", None, None, "INVALID_AMOUNT"
        cleaned = text.replace("$", "").replace(",", "").replace(" ", "")
        try:
            val_f = float(cleaned)
        except ValueError:
            return "INVALID", None, None, "INVALID_AMOUNT"
        if math.isnan(val_f) or math.isinf(val_f):
            return "INVALID", None, None, "INVALID_AMOUNT"
        parsed = val_f
        if text != f"{parsed:g}" and (
            "$" in text or "," in text or text != safe_str(raw_val)
        ):
            correction = f"Normalized currency string '{raw_val}' -> {parsed:.2f}"

    if parsed < 0:
        return "NEGATIVE", parsed, None, "NEGATIVE_AMOUNT"
    if parsed == 0:
        return "ZERO", parsed, None, "ZERO_AMOUNT"
    if parsed > MAX_AMOUNT:
        return "OVER_LIMIT", parsed, None, "AMOUNT_EXCEEDS_MAX"

    rounded = round(parsed, 2)
    return ("AUTO_CORRECTED" if correction else "VALID"), rounded, correction, None


def validate_record_fields(
    sanitized_inputs: Dict[str, Any],
    inferred_date_conv: Optional[str] = None,
    explicit_date_conv: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Validate a single row's five target schema fields deterministically.
    Returns proposed normalized values, correction notes, and detected issues.
    """
    proposed: Dict[str, Any] = {}
    corrections: List[str] = []
    issues: List[Dict[str, str]] = []
    stats = {
        "whitespace_trimmed": 0,
        "date_normalized": 0,
        "category_normalized": 0,
        "currency_normalized": 0,
    }

    # 1. order_id
    oid_raw = sanitized_inputs.get("order_id")
    if is_null_like(oid_raw):
        proposed["order_id"] = ""
        issues.append(
            {
                "code": "MISSING_ORDER_ID",
                "desc": "Missing required order_id (Guard 2 forbids inventing keys).",
                "severity": "REJECTED",
            }
        )
    else:
        oid_str = safe_str(oid_raw)
        oid_trimmed = oid_str.strip()
        if oid_trimmed != oid_str:
            corrections.append(f"Trimmed order_id whitespace '{oid_str}' -> '{oid_trimmed}'")
            stats["whitespace_trimmed"] += 1
        proposed["order_id"] = oid_trimmed

    # 2. customer_name
    cname_raw = sanitized_inputs.get("customer_name")
    if is_null_like(cname_raw):
        proposed["customer_name"] = ""
        issues.append(
            {
                "code": "MISSING_CUSTOMER_NAME",
                "desc": "Customer name is blank/missing.",
                "severity": "REJECTED",
            }
        )
    else:
        cname_str = safe_str(cname_raw)
        cname_trimmed = " ".join(cname_str.split())
        if not cname_trimmed:
            proposed["customer_name"] = ""
            issues.append(
                {
                    "code": "MISSING_CUSTOMER_NAME",
                    "desc": "Customer name is blank after whitespace trimming.",
                    "severity": "REJECTED",
                }
            )
        else:
            if cname_trimmed != cname_str:
                corrections.append(f"Trimmed customer_name '{cname_str}' -> '{cname_trimmed}'")
                stats["whitespace_trimmed"] += 1
            proposed["customer_name"] = cname_trimmed

    # 3. order_date
    d_raw = sanitized_inputs.get("order_date")
    d_status, d_iso, d_corr, d_code = parse_and_validate_date(
        d_raw, inferred_date_conv, explicit_date_conv
    )
    if d_status in ("VALID", "AUTO_CORRECTED") and d_iso:
        proposed["order_date"] = d_iso
        if d_corr:
            corrections.append(d_corr)
            stats["date_normalized"] += 1
    elif d_status == "AMBIGUOUS":
        proposed["order_date"] = safe_str(d_raw).strip()
        issues.append(
            {
                "code": "AMBIGUOUS_DATE",
                "desc": f"Ambiguous date '{safe_str(d_raw).strip()}' (could be MM/DD or DD/MM).",
                "severity": "HUMAN_REVIEW",
            }
        )
    else:
        proposed["order_date"] = safe_str(d_raw).strip()
        issues.append(
            {
                "code": d_code or "INVALID_DATE",
                "desc": f"Invalid or missing date '{safe_str(d_raw).strip()}' (expected YYYY-MM-DD).",
                "severity": "REJECTED",
            }
        )

    # 4. category
    cat_raw = sanitized_inputs.get("category")
    c_status, c_val, c_code = validate_category_value(cat_raw)
    if c_status in ("VALID", "AUTO_CORRECTED") and c_val:
        proposed["category"] = c_val
        if c_status == "AUTO_CORRECTED":
            corrections.append(f"Normalized category '{safe_str(cat_raw)}' -> '{c_val}'")
            stats["category_normalized"] += 1
    elif c_status == "MISSING":
        proposed["category"] = ""
        issues.append(
            {
                "code": c_code or "MISSING_CATEGORY",
                "desc": f"Missing category; must be one of {ALLOWED_CATEGORIES}.",
                "severity": "HUMAN_REVIEW",
            }
        )
    else:
        proposed["category"] = c_val or ""
        issues.append(
            {
                "code": c_code or "INVALID_CATEGORY",
                "desc": f"Category '{c_val}' not in allowed list {ALLOWED_CATEGORIES}.",
                "severity": "HUMAN_REVIEW",
            }
        )

    # 5. amount
    amt_raw = sanitized_inputs.get("amount")
    a_status, a_val, a_corr, a_code = parse_and_validate_amount(amt_raw)
    if a_status in ("VALID", "AUTO_CORRECTED") and a_val is not None:
        proposed["amount"] = a_val
        if a_corr:
            corrections.append(a_corr)
            stats["currency_normalized"] += 1
    else:
        proposed["amount"] = safe_str(amt_raw).strip()
        if a_code == "MISSING_AMOUNT":
            desc = "Missing transaction amount (Guard 2 forbids guessing amounts)."
        elif a_code == "NEGATIVE_AMOUNT":
            desc = f"Negative amount ({a_val}) is not permitted."
        elif a_code == "ZERO_AMOUNT":
            desc = "Zero amount (0.00) is not permitted; must be > 0."
        elif a_code == "AMOUNT_EXCEEDS_MAX":
            desc = f"Amount ({a_val:,.2f}) exceeds maximum limit of {MAX_AMOUNT:,.0f}."
        else:
            desc = f"Invalid non-numeric amount '{safe_str(amt_raw).strip()}'."
        issues.append(
            {
                "code": a_code or "INVALID_AMOUNT",
                "desc": desc,
                "severity": "REJECTED",
            }
        )

    return {
        "proposed_values": proposed,
        "corrections": corrections,
        "issues": issues,
        "stats": stats,
    }


def classify_duplicate_groups(
    row_records: List[Dict[str, Any]],
) -> Tuple[int, List[str]]:
    """
    Identify exact (non-conflicting) vs conflicting duplicate order_id groups.
    Never automatically selects a winning record among conflicting duplicates.
    """
    oid_groups: Dict[str, List[Dict[str, Any]]] = {}
    for rec in row_records:
        oid = rec["proposed_values"]["order_id"]
        if oid:
            oid_groups.setdefault(oid, []).append(rec)

    conflicting_dup_ids: List[str] = []
    exact_dup_count = 0

    for oid, group in oid_groups.items():
        if len(group) < 2:
            continue
        signatures = {
            (
                str(r["proposed_values"]["order_date"]),
                str(r["proposed_values"]["customer_name"]),
                str(r["proposed_values"]["category"]),
                str(r["proposed_values"]["amount"]),
            )
            for r in group
        }
        if len(signatures) == 1:
            for dup_rec in group[1:]:
                dup_rec["auto_dedup"] = True
                dup_rec["corrections"].append(
                    f"Exact duplicate of {group[0]['row_uid']} ({oid}); deduplicated cleanly."
                )
                exact_dup_count += 1
        else:
            conflicting_dup_ids.append(oid)
            for c_rec in group:
                c_rec["conflicting_duplicate"] = True
                c_rec["issues"].append(
                    {
                        "code": "CONFLICTING_DUPLICATE",
                        "desc": (
                            f"Duplicate order_id '{oid}' has conflicting values across "
                            f"{len(group)} records (Guard 2 forbids auto-resolution)."
                        ),
                        "severity": "HUMAN_REVIEW",
                    }
                )

    return exact_dup_count, conflicting_dup_ids


def validate_edited_record(
    edited_values: Dict[str, Any],
    other_active_order_ids: Set[str],
) -> Tuple[bool, Dict[str, Any], List[str]]:
    """
    Strictly validate a human reviewer's edited values (or Approve action) against
    all mandatory schema rules, uniqueness, and Guard 3.
    """
    errors: List[str] = []
    norm: Dict[str, Any] = {}

    for field_name in ("order_id", "order_date", "customer_name", "category"):
        trig, flags, _, detail = scan_text_for_injection(
            edited_values.get(field_name), is_amount_field=False
        )
        if trig:
            if "PROMPT_INJECTION" in flags:
                errors.append(
                    f"{field_name}: Contains flagged prompt-injection text ({detail})."
                )
            elif "FORMULA_INJECTION" in flags:
                raw_txt = safe_str(edited_values.get(field_name))
                if not raw_txt.startswith("'"):
                    errors.append(
                        f"{field_name}: Starts with unsafe formula prefix ({detail})."
                    )

    oid = safe_str(edited_values.get("order_id")).strip()
    if is_null_like(oid):
        errors.append("order_id: Cannot be empty or null (Guard 2).")
    elif oid in other_active_order_ids:
        errors.append(
            f"order_id: '{oid}' conflicts with another active/approved record. "
            "Exclude the conflicting duplicate or assign a unique order_id."
        )
    norm["order_id"] = oid

    d_status, d_iso, _, d_code = parse_and_validate_date(edited_values.get("order_date"))
    if d_status not in ("VALID", "AUTO_CORRECTED") or not d_iso:
        errors.append(
            f"order_date: Must be an unambiguous valid date in YYYY-MM-DD format (issue: {d_code})."
        )
    norm["order_date"] = d_iso or safe_str(edited_values.get("order_date")).strip()

    cname = " ".join(safe_str(edited_values.get("customer_name")).split())
    if is_null_like(cname):
        errors.append("customer_name: Required and cannot be blank.")
    norm["customer_name"] = cname

    c_status, c_val, _ = validate_category_value(edited_values.get("category"))
    if c_status not in ("VALID", "AUTO_CORRECTED") or not c_val:
        errors.append(
            f"category: '{safe_str(edited_values.get('category')).strip()}' is invalid. "
            f"Must be one of {ALLOWED_CATEGORIES}."
        )
        norm["category"] = safe_str(edited_values.get("category")).strip()
    else:
        norm["category"] = c_val

    a_trig, _, _, a_detail = scan_text_for_injection(
        edited_values.get("amount"), is_amount_field=True
    )
    if a_trig:
        errors.append(f"amount: Injection syntax detected ({a_detail}).")

    a_status, a_val, _, a_code = parse_and_validate_amount(edited_values.get("amount"))
    if a_status not in ("VALID", "AUTO_CORRECTED") or a_val is None:
        errors.append(
            f"amount: Must be numeric, > 0 and <= {MAX_AMOUNT:,.0f} (issue: {a_code})."
        )
        norm["amount"] = edited_values.get("amount")
    else:
        norm["amount"] = a_val

    return len(errors) == 0, norm, errors
