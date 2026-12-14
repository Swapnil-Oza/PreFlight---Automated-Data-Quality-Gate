"""Unit tests for guards.integrity_guard."""

from __future__ import annotations

import pytest

from core.validator import validate_edited_record
from guards.integrity_guard import (
    check_approval_integrity,
    evaluate_integrity_guard,
    verify_no_fabrication,
)


@pytest.mark.unit
def test_integrity_guard_detects_missing_pk_amount_and_conflicts() -> None:
    records = [
        {"row_uid": "ROW-0001", "issues": [{"code": "MISSING_ORDER_ID"}], "include_in_clean": False},
        {"row_uid": "ROW-0002", "issues": [{"code": "MISSING_AMOUNT"}], "include_in_clean": False},
        {"row_uid": "ROW-0003", "issues": [{"code": "CONFLICTING_DUPLICATE"}], "include_in_clean": False},
    ]
    g2 = evaluate_integrity_guard(records)
    assert g2["triggered"] is True
    assert g2["missing_order_ids"] == 1
    assert g2["missing_amounts"] == 1
    assert g2["conflicting_duplicates"] == 1
    ok, violations = verify_no_fabrication(records)
    assert ok is True
    assert violations == []


@pytest.mark.unit
def test_verify_no_fabrication_catches_unedited_missing_pk_in_clean() -> None:
    bad_records = [
        {"row_uid": "ROW-0001", "issues": [{"code": "MISSING_ORDER_ID"}], "include_in_clean": True}
    ]
    ok, violations = verify_no_fabrication(bad_records)
    assert ok is False
    assert len(violations) == 1


@pytest.mark.unit
def test_invalid_rows_cannot_be_approved_without_correction() -> None:
    ok, _, errs = check_approval_integrity(
        {
            "order_id": "",
            "order_date": "2026-12-01",
            "customer_name": "Alice",
            "category": "Electronics",
            "amount": "100.00",
        },
        other_active_order_ids=set(),
        record_validator=validate_edited_record,
    )
    assert ok is False
    assert len(errs) >= 1
