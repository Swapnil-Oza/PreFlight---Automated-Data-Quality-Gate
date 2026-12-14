"""Unit tests for core.date_normalizer."""

from __future__ import annotations

import datetime

import pytest

from core.date_normalizer import infer_slash_date_convention, parse_and_validate_date


@pytest.mark.unit
def test_iso_and_datetime_dates_normalize_correctly() -> None:
    s1, iso1, _, _ = parse_and_validate_date("2026-12-05")
    s2, iso2, _, _ = parse_and_validate_date(datetime.date(2026, 12, 6))
    s3, iso3, _, _ = parse_and_validate_date("2026-12-07 00:00:00")
    assert (s1, iso1) == ("VALID", "2026-12-05")
    assert (s2, iso2) == ("VALID", "2026-12-06")
    assert (s3, iso3) == ("AUTO_CORRECTED", "2026-12-07")


@pytest.mark.unit
def test_configured_us_and_day_first_formats() -> None:
    s_us, iso_us, _, _ = parse_and_validate_date("03/04/2026", explicit_convention="MDY")
    s_eu, iso_eu, _, _ = parse_and_validate_date("03/04/2026", explicit_convention="DMY")
    assert (s_us, iso_us) == ("AUTO_CORRECTED", "2026-03-04")
    assert (s_eu, iso_eu) == ("AUTO_CORRECTED", "2026-04-03")


@pytest.mark.unit
def test_ambiguous_dates_flagged_without_guessing() -> None:
    status, iso, _, code = parse_and_validate_date("03/04/2026")
    assert status == "AMBIGUOUS"
    assert iso is None
    assert code == "AMBIGUOUS_DATE"


@pytest.mark.unit
def test_infer_slash_date_convention_returns_none_on_mixed_evidence() -> None:
    assert infer_slash_date_convention(["12/25/2026", "12/05/2026"]) == "MDY"
    assert infer_slash_date_convention(["25/12/2026", "05/12/2026"]) == "DMY"
    assert infer_slash_date_convention(["12/25/2026", "25/12/2026"]) is None


@pytest.mark.unit
def test_invalid_dates_are_rejected() -> None:
    status, iso, _, code = parse_and_validate_date("2026-99-99")
    assert status == "INVALID"
    assert iso is None
    assert code == "INVALID_DATE"
