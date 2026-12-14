"""
Target schema definitions, primitive cell helpers, and schema-level checks.
"""

from __future__ import annotations

import datetime
import math
import re
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from config.settings import (
    ALLOWED_CATEGORIES,
    CATEGORY_LOOKUP,
    REQUIRED_COLUMNS,
    TARGET_SCHEMA,
)


def get_target_schema() -> Dict[str, Dict[str, Any]]:
    """Return a copy of the expected target schema specification."""
    return {k: dict(v) for k, v in TARGET_SCHEMA.items()}


def get_required_columns() -> List[str]:
    """Return the ordered list of mandatory target schema columns."""
    return list(REQUIRED_COLUMNS)


def get_allowed_categories() -> List[str]:
    """Return the allowed transaction categories."""
    return list(ALLOWED_CATEGORIES)


def is_null_like(value: Any) -> bool:
    """Return True if a value represents null, NaN, or an empty placeholder."""
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    try:
        if pd.isna(value):
            return True
    except (TypeError, ValueError):
        pass
    text = str(value).strip().lower()
    return text in ("", "nan", "none", "null", "na", "n/a", "<na>")


def safe_str(value: Any) -> str:
    """Safely convert any cell value to string without crashing on NaN or dates."""
    if value is None:
        return ""
    if isinstance(value, float):
        if math.isnan(value):
            return ""
        if value.is_integer():
            return str(int(value))
    try:
        if pd.isna(value):
            return ""
    except (TypeError, ValueError):
        pass
    if isinstance(value, (datetime.datetime, datetime.date)):
        return value.strftime("%Y-%m-%d")
    return str(value)


def looks_like_plain_number(text: str) -> bool:
    """Return True only when text is a strict numeric/currency literal (never a formula)."""
    s = text.strip()
    if not s:
        return False
    return bool(
        re.match(r"^[+-]?\$?\s*\d{1,3}(?:,\d{3})*(?:\.\d+)?$", s)
        or re.match(r"^[+-]?\$?\s*\d+(?:\.\d+)?$", s)
        or re.match(r"^[+-]?\.\d+$", s)
    )


def validate_schema_presence(resolved_targets: Dict[str, str]) -> Tuple[bool, List[str]]:
    """Verify all mandatory target columns have a unique incoming column mapping."""
    missing = [col for col in REQUIRED_COLUMNS if col not in resolved_targets]
    return len(missing) == 0, missing


def validate_category_value(raw_val: Any) -> Tuple[str, Optional[str], Optional[str]]:
    """
    Validate category against allowed list.

    Returns:
        (status, canonical_value, issue_code)
        status in {"VALID", "AUTO_CORRECTED", "INVALID", "MISSING"}
    """
    if is_null_like(raw_val):
        return "MISSING", None, "MISSING_CATEGORY"
    raw_str = safe_str(raw_val)
    trimmed = raw_str.strip()
    matched = CATEGORY_LOOKUP.get(trimmed.lower())
    if matched:
        if matched != raw_str:
            return "AUTO_CORRECTED", matched, None
        return "VALID", matched, None
    return "INVALID", trimmed, "INVALID_CATEGORY"
