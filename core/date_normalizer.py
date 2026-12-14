"""
Date normalization module for PreFlight.
Normalizes unambiguous dates to ISO YYYY-MM-DD, supports explicit MDY/DMY
conventions when configured, and flags ambiguous or invalid dates cleanly.
"""

from __future__ import annotations

import datetime
import re
from typing import Any, List, Optional, Tuple

from core.schema import is_null_like, safe_str


def infer_slash_date_convention(raw_dates: List[Any]) -> Optional[str]:
    """
    Infer dataset-wide slash/dash date convention ('MDY' or 'DMY') ONLY when
    unambiguous evidence exists in one direction and zero conflicting evidence
    exists in the other direction.
    """
    mdy_evidence = 0
    dmy_evidence = 0
    for val in raw_dates:
        if isinstance(val, (datetime.datetime, datetime.date)):
            continue
        text = safe_str(val).strip()
        m = re.match(r"^(\d{1,2})[/-](\d{1,2})[/-](\d{4})$", text)
        if not m:
            continue
        p1, p2 = int(m.group(1)), int(m.group(2))
        if p1 <= 12 and p2 > 12:
            mdy_evidence += 1
        elif p1 > 12 and p2 <= 12:
            dmy_evidence += 1

    if mdy_evidence > 0 and dmy_evidence == 0:
        return "MDY"
    if dmy_evidence > 0 and mdy_evidence == 0:
        return "DMY"
    return None


def parse_and_validate_date(
    raw_val: Any,
    inferred_convention: Optional[str] = None,
    explicit_convention: Optional[str] = None,
) -> Tuple[str, Optional[str], Optional[str], Optional[str]]:
    """
    Parse and normalize a date strictly when unambiguous (or when an explicit
    convention 'MDY' or 'DMY' is configured).

    Returns:
        (status, normalized_iso_or_none, correction_note_or_none, issue_code_or_none)
        status in {"VALID", "AUTO_CORRECTED", "AMBIGUOUS", "INVALID", "MISSING"}
    """
    if is_null_like(raw_val):
        return "MISSING", None, None, "MISSING_DATE"

    if isinstance(raw_val, (datetime.datetime, datetime.date)):
        iso = raw_val.strftime("%Y-%m-%d")
        return "VALID", iso, None, None

    text = safe_str(raw_val).strip()
    if not text:
        return "MISSING", None, None, "MISSING_DATE"

    # Strip Excel midnight timestamp suffix if present
    m_iso_dt = re.match(r"^(\d{4}-\d{2}-\d{2})[T\s]00:00:00(?:\.0+)?$", text)
    if m_iso_dt:
        text_iso = m_iso_dt.group(1)
        try:
            datetime.date.fromisoformat(text_iso)
            return "AUTO_CORRECTED", text_iso, f"Normalized timestamp '{text}' -> '{text_iso}'", None
        except ValueError:
            return "INVALID", None, None, "INVALID_DATE"

    # Strict ISO YYYY-MM-DD
    if re.match(r"^\d{4}-\d{2}-\d{2}$", text):
        try:
            dt = datetime.date.fromisoformat(text)
            iso = dt.strftime("%Y-%m-%d")
            if text != safe_str(raw_val):
                return "AUTO_CORRECTED", iso, f"Trimmed date '{raw_val}' -> '{iso}'", None
            return "VALID", iso, None, None
        except ValueError:
            return "INVALID", None, None, "INVALID_DATE"

    # Unambiguous YYYY/MM/DD
    if re.match(r"^\d{4}/\d{1,2}/\d{1,2}$", text):
        try:
            dt = datetime.datetime.strptime(text, "%Y/%m/%d").date()
            iso = dt.strftime("%Y-%m-%d")
            return "AUTO_CORRECTED", iso, f"Normalized date '{text}' -> '{iso}'", None
        except ValueError:
            return "INVALID", None, None, "INVALID_DATE"

    # Unambiguous named-month formats
    for fmt in ("%b %d, %Y", "%B %d, %Y", "%b %d %Y", "%B %d %Y", "%d-%b-%Y", "%d %b %Y", "%d %B %Y"):
        try:
            dt = datetime.datetime.strptime(text, fmt).date()
            iso = dt.strftime("%Y-%m-%d")
            return "AUTO_CORRECTED", iso, f"Normalized named-month date '{text}' -> '{iso}'", None
        except ValueError:
            pass

    # Slash or dash numeric formats A/B/YYYY or A-B-YYYY
    m = re.match(r"^(\d{1,2})[/-](\d{1,2})[/-](\d{4})$", text)
    if m:
        p1, p2, yr = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if p1 == p2 and 1 <= p1 <= 12:
            try:
                dt = datetime.date(yr, p1, p2)
                iso = dt.strftime("%Y-%m-%d")
                return "AUTO_CORRECTED", iso, f"Normalized symmetric date '{text}' -> '{iso}'", None
            except ValueError:
                return "INVALID", None, None, "INVALID_DATE"

        if p1 <= 12 and p2 > 12:
            if explicit_convention == "DMY":
                return "INVALID", None, None, "INVALID_DATE"
            try:
                dt = datetime.date(yr, p1, p2)
                iso = dt.strftime("%Y-%m-%d")
                return "AUTO_CORRECTED", iso, f"Normalized MM/DD/YYYY '{text}' -> '{iso}'", None
            except ValueError:
                return "INVALID", None, None, "INVALID_DATE"

        if p1 > 12 and p2 <= 12:
            if explicit_convention == "MDY":
                return "INVALID", None, None, "INVALID_DATE"
            try:
                dt = datetime.date(yr, p2, p1)
                iso = dt.strftime("%Y-%m-%d")
                return "AUTO_CORRECTED", iso, f"Normalized DD/MM/YYYY '{text}' -> '{iso}'", None
            except ValueError:
                return "INVALID", None, None, "INVALID_DATE"

        if p1 <= 12 and p2 <= 12:
            valid_mdy = True
            valid_dmy = True
            dt_mdy: Optional[datetime.date] = None
            dt_dmy: Optional[datetime.date] = None
            try:
                dt_mdy = datetime.date(yr, p1, p2)
            except ValueError:
                valid_mdy = False
            try:
                dt_dmy = datetime.date(yr, p2, p1)
            except ValueError:
                valid_dmy = False

            if not valid_mdy and not valid_dmy:
                return "INVALID", None, None, "INVALID_DATE"
            if valid_mdy and not valid_dmy and dt_mdy:
                iso = dt_mdy.strftime("%Y-%m-%d")
                return "AUTO_CORRECTED", iso, f"Normalized valid date '{text}' -> '{iso}'", None
            if valid_dmy and not valid_mdy and dt_dmy:
                iso = dt_dmy.strftime("%Y-%m-%d")
                return "AUTO_CORRECTED", iso, f"Normalized valid date '{text}' -> '{iso}'", None

            convention = explicit_convention or inferred_convention
            if convention == "MDY" and dt_mdy:
                iso = dt_mdy.strftime("%Y-%m-%d")
                src = "configured" if explicit_convention else "file-wide unambiguous"
                return (
                    "AUTO_CORRECTED",
                    iso,
                    f"Normalized '{text}' -> '{iso}' using {src} MM/DD/YYYY convention",
                    None,
                )
            if convention == "DMY" and dt_dmy:
                iso = dt_dmy.strftime("%Y-%m-%d")
                src = "configured" if explicit_convention else "file-wide unambiguous"
                return (
                    "AUTO_CORRECTED",
                    iso,
                    f"Normalized '{text}' -> '{iso}' using {src} DD/MM/YYYY convention",
                    None,
                )
            return "AMBIGUOUS", None, None, "AMBIGUOUS_DATE"

        return "INVALID", None, None, "INVALID_DATE"

    return "INVALID", None, None, "INVALID_DATE"
