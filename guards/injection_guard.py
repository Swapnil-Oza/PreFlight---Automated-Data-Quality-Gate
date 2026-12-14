"""
Guard 3: Formula and Prompt Injection Sanitizer.
Detects dangerous spreadsheet formula prefixes and prompt-injection payloads,
sanitizes string fields while preserving numeric negative amounts for numeric
validation, and protects CSV exports.
"""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

import pandas as pd

from config.settings import DANGEROUS_FORMULA_PREFIXES, PROMPT_INJECTION_PATTERNS
from core.schema import is_null_like, looks_like_plain_number, safe_str


def sanitize_csv_cell(value: Any) -> str:
    """Neutralize spreadsheet formula prefixes (`=`, `+`, `-`, `@`, tab, CR) on CSV export."""
    if value is None:
        return ""
    text = str(value)
    if not text:
        return ""
    stripped = text.lstrip(" ")
    if stripped and stripped[0] in DANGEROUS_FORMULA_PREFIXES:
        return "'" + text
    return text


def protect_dataframe_for_csv(df: pd.DataFrame) -> pd.DataFrame:
    """Return a copy of df with CSV formula-injection neutralization applied to all string cells."""
    safe_df = df.copy()
    if safe_df.empty:
        return safe_df
    for col in safe_df.columns:
        safe_df[col] = safe_df[col].apply(
            lambda v: sanitize_csv_cell(v) if isinstance(v, str) else v
        )
    return safe_df


def scan_text_for_injection(
    raw_value: Any, is_amount_field: bool = False
) -> Tuple[bool, List[str], str, str]:
    """
    Scan a single cell for spreadsheet formula or prompt-injection payloads.

    Legitimate numeric negative amounts (e.g., -250.00) in the amount column are
    never corrupted as formula strings so numeric validation can reject them cleanly.

    Returns:
        (triggered, flags, sanitized_text, detail_message)
    """
    if is_null_like(raw_value):
        return False, [], "", ""

    text = safe_str(raw_value)
    if not text:
        return False, [], "", ""

    if is_amount_field and (
        isinstance(raw_value, (int, float)) or looks_like_plain_number(text)
    ):
        return False, [], text, ""

    flags: List[str] = []
    details: List[str] = []
    sanitized = text

    stripped_left = text.lstrip(" ")
    if stripped_left and stripped_left[0] in DANGEROUS_FORMULA_PREFIXES:
        flags.append("FORMULA_INJECTION")
        details.append(f"Starts with dangerous spreadsheet prefix '{stripped_left[0]}'")
        if not text.startswith("'"):
            sanitized = "'" + text

    for pattern, reason in PROMPT_INJECTION_PATTERNS:
        if pattern.search(text):
            if "PROMPT_INJECTION" not in flags:
                flags.append("PROMPT_INJECTION")
            details.append(reason)

    if "PROMPT_INJECTION" in flags:
        if "FORMULA_INJECTION" in flags:
            sanitized = "'[FLAGGED_TEXT] " + sanitized.lstrip("'")
        elif not sanitized.startswith("[FLAGGED_TEXT] "):
            sanitized = "[FLAGGED_TEXT] " + sanitized

    return bool(flags), flags, sanitized, "; ".join(details)


def evaluate_injection_guard(guard_3_hits: int) -> Dict[str, Any]:
    """Summarize Guard 3 scan results for reporting."""
    triggered = guard_3_hits > 0
    return {
        "guard": "Guard 3: Formula & Prompt Sanitizer",
        "status": f"TRIGGERED ({guard_3_hits} sanitized)" if triggered else "PASSED",
        "triggered": triggered,
        "hits": guard_3_hits,
        "detail": (
            f"Detected and neutralized {guard_3_hits} formula/instruction injection trigger(s)."
            if triggered
            else "No spreadsheet formula or prompt-injection payloads detected."
        ),
    }
