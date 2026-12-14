"""Unit tests for core.validator."""

from __future__ import annotations

import pytest

from core.validator import (
    classify_duplicate_groups,
    parse_and_validate_amount,
    validate_edited_record,
    validate_record_fields,
)


@pytest.mark.unit
def test_valid_record_passes() -> None:
    res = validate_record_fields(
        {
            "order_id": "ORD-1",
            "order_date": "2026-12-01",
            "customer_name": "Alice Smith",
            "category": "Electronics",
            "amount": "150.00",
        }
    )
    assert res["issues"] == []
    assert res["proposed_values"]["amount"] == 150.0


@pytest.mark.unit
def test_null_order_id_flagged() -> None:
    res = validate_record_fields(
        {
            "order_id": "",
            "order_date": "2026-12-01",
            "customer_name": "Alice",
            "category": "Food",
            "amount": "20.00",
        }
    )
    assert any(i["code"] == "MISSING_ORDER_ID" for i in res["issues"])


@pytest.mark.unit
def test_missing_customer_name_flagged() -> None:
    res = validate_record_fields(
        {
            "order_id": "ORD-1",
            "order_date": "2026-12-01",
            "customer_name": "   ",
            "category": "Food",
            "amount": "20.00",
        }
    )
    assert any(i["code"] == "MISSING_CUSTOMER_NAME" for i in res["issues"])


@pytest.mark.unit
def test_invalid_category_flagged() -> None:
    res = validate_record_fields(
        {
            "order_id": "ORD-1",
            "order_date": "2026-12-01",
            "customer_name": "Alice",
            "category": "Automotive",
            "amount": "20.00",
        }
    )
    assert any(i["code"] == "INVALID_CATEGORY" for i in res["issues"])


@pytest.mark.unit
@pytest.mark.parametrize(
    "raw_amt,expected_status,expected_code",
    [
        ("-10.00", "NEGATIVE", "NEGATIVE_AMOUNT"),
        ("0", "ZERO", "ZERO_AMOUNT"),
        ("50000.01", "OVER_LIMIT", "AMOUNT_EXCEEDS_MAX"),
        ("50000.00", "VALID", None),
        (float("inf"), "INVALID", "INVALID_AMOUNT"),
        (float("nan"), "MISSING", "MISSING_AMOUNT"),
    ],
)
def test_amount_boundaries_and_edge_cases(
    raw_amt, expected_status: str, expected_code: str | None
) -> None:
    status, _, _, code = parse_and_validate_amount(raw_amt)
    assert status == expected_status
    assert code == expected_code


@pytest.mark.unit
def test_duplicate_detection_distinguishes_exact_and_conflicting() -> None:
    records = [
        {
            "row_uid": "ROW-0001",
            "proposed_values": {
                "order_id": "ORD-EX",
                "order_date": "2026-12-01",
                "customer_name": "A",
                "category": "Food",
                "amount": 10.0,
            },
            "corrections": [],
            "issues": [],
            "auto_dedup": False,
            "conflicting_duplicate": False,
        },
        {
            "row_uid": "ROW-0002",
            "proposed_values": {
                "order_id": "ORD-EX",
                "order_date": "2026-12-01",
                "customer_name": "A",
                "category": "Food",
                "amount": 10.0,
            },
            "corrections": [],
            "issues": [],
            "auto_dedup": False,
            "conflicting_duplicate": False,
        },
        {
            "row_uid": "ROW-0003",
            "proposed_values": {
                "order_id": "ORD-CONF",
                "order_date": "2026-12-01",
                "customer_name": "B",
                "category": "Office",
                "amount": 20.0,
            },
            "corrections": [],
            "issues": [],
            "auto_dedup": False,
            "conflicting_duplicate": False,
        },
        {
            "row_uid": "ROW-0004",
            "proposed_values": {
                "order_id": "ORD-CONF",
                "order_date": "2026-12-01",
                "customer_name": "B",
                "category": "Office",
                "amount": 99.0,
            },
            "corrections": [],
            "issues": [],
            "auto_dedup": False,
            "conflicting_duplicate": False,
        },
    ]
    exact_cnt, conflict_ids = classify_duplicate_groups(records)
    assert exact_cnt == 1
    assert records[1]["auto_dedup"] is True
    assert conflict_ids == ["ORD-CONF"]
    assert records[2]["conflicting_duplicate"] is True
    assert records[3]["conflicting_duplicate"] is True


@pytest.mark.unit
def test_validate_edited_record_enforces_uniqueness() -> None:
    ok, _, errs = validate_edited_record(
        {
            "order_id": "ORD-TAKEN",
            "order_date": "2026-12-01",
            "customer_name": "Alice",
            "category": "Food",
            "amount": "25.00",
        },
        other_active_order_ids={"ORD-TAKEN"},
    )
    assert ok is False
    assert any("ORD-TAKEN" in e for e in errs)
