"""
Data cleaning module for PreFlight.
Performs only safe, reversible formatting corrections (whitespace trimming,
unambiguous date normalization, category casing, currency formatting), preserves
original uploaded values, and never fabricates missing keys or amounts.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from config.settings import REQUIRED_COLUMNS
from core.date_normalizer import infer_slash_date_convention
from core.validator import classify_duplicate_groups, validate_record_fields
from guards.injection_guard import scan_text_for_injection


def normalize_whitespace(value: str) -> str:
    """Trim leading/trailing whitespace and collapse repeated internal spaces."""
    return " ".join(str(value).split())


def clean_and_prepare_rows(
    raw_df: pd.DataFrame,
    target_to_raw: Dict[str, str],
    kill_switch_on: bool = True,
    explicit_date_convention: Optional[str] = None,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """
    Scan raw rows with Guard 3, validate all fields deterministically, build safe
    proposed clean values while preserving original values, and detect duplicates.

    When kill_switch_on is False (Read-Only Audit Mode), working_values retains the
    unmodified original values while proposed_values and corrections remain available
    for inspection.
    """
    raw_headers = list(raw_df.columns)
    raw_date_series = raw_df[target_to_raw["order_date"]].tolist()
    inferred_date_conv = infer_slash_date_convention(raw_date_series)

    row_records: List[Dict[str, Any]] = []
    totals = {
        "guard_3_hits": 0,
        "whitespace_trimmed": 0,
        "date_normalized": 0,
        "category_normalized": 0,
        "currency_normalized": 0,
        "exact_duplicates": 0,
        "conflicting_duplicate_ids": [],
    }

    for idx in range(int(raw_df.shape[0])):
        orig_row_num = idx + 1
        row_uid = f"ROW-{orig_row_num:04d}"
        raw_row = raw_df.iloc[idx]

        orig_vals: Dict[str, Any] = {
            col: raw_row[target_to_raw[col]] for col in REQUIRED_COLUMNS
        }
        extra_orig: Dict[str, Any] = {
            col: raw_row[col]
            for col in raw_headers
            if col not in target_to_raw.values()
        }

        issues: List[Dict[str, str]] = []
        corrections: List[str] = []
        injection_detected = False

        # Scan unmapped columns with Guard 3
        for ecol, eval_raw in extra_orig.items():
            e_trig, e_flags, _, e_detail = scan_text_for_injection(
                eval_raw, is_amount_field=False
            )
            if e_trig:
                injection_detected = True
                totals["guard_3_hits"] += 1
                issues.append(
                    {
                        "code": "+".join(e_flags),
                        "desc": f"Column '{ecol}': {e_detail}",
                        "severity": "HUMAN_REVIEW",
                    }
                )

        # Scan mapped target columns with Guard 3 before validation
        sanitized_inputs: Dict[str, Any] = {}
        for col in REQUIRED_COLUMNS:
            raw_v = orig_vals[col]
            is_amt = col == "amount"
            trig, flags, san_text, detail = scan_text_for_injection(
                raw_v, is_amount_field=is_amt
            )
            if trig:
                injection_detected = True
                totals["guard_3_hits"] += 1
                issues.append(
                    {
                        "code": "+".join(flags),
                        "desc": f"{col}: {detail}",
                        "severity": "HUMAN_REVIEW",
                    }
                )
                sanitized_inputs[col] = san_text
                corrections.append(f"Guard 3 sanitized '{col}' value safely.")
            else:
                sanitized_inputs[col] = raw_v

        val_res = validate_record_fields(
            sanitized_inputs=sanitized_inputs,
            inferred_date_conv=inferred_date_conv,
            explicit_date_conv=explicit_date_convention,
        )
        proposed_vals = val_res["proposed_values"]
        corrections.extend(val_res["corrections"])
        issues.extend(val_res["issues"])

        for stat_key in (
            "whitespace_trimmed",
            "date_normalized",
            "category_normalized",
            "currency_normalized",
        ):
            totals[stat_key] += val_res["stats"][stat_key]

        row_records.append(
            {
                "row_uid": row_uid,
                "orig_row_num": orig_row_num,
                "orig_values": orig_vals,
                "extra_orig": extra_orig,
                "proposed_values": proposed_vals,
                "working_values": dict(proposed_vals) if kill_switch_on else dict(orig_vals),
                "corrections": corrections,
                "issues": issues,
                "injection_detected": injection_detected,
                "auto_dedup": False,
                "conflicting_duplicate": False,
                "reviewer_decision": None,
                "final_status": "PENDING_CLASSIFICATION",
                "include_in_clean": False,
            }
        )

    exact_dups, conflicting_ids = classify_duplicate_groups(row_records)
    totals["exact_duplicates"] = exact_dups
    totals["conflicting_duplicate_ids"] = conflicting_ids

    return row_records, totals
