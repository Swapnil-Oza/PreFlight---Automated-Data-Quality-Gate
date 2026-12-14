"""Unit tests for core.cleaner."""

from __future__ import annotations

import pandas as pd
import pytest

from core.cleaner import clean_and_prepare_rows, normalize_whitespace
from core.data_loader import normalize_header_key


@pytest.mark.unit
def test_whitespace_and_headers_are_normalized() -> None:
    assert normalize_whitespace("  Alice   Johnson  ") == "Alice Johnson"
    assert normalize_header_key("  Order   ID  ") == "order id"

    raw_df = pd.DataFrame(
        [
            {
                "Order ID": " ORD-1 ",
                "order_date": "12/25/2026",
                "customer_name": "  Bob   Smith  ",
                "category": " electronics ",
                "amount": "$1,250.50",
            }
        ]
    )
    target_to_raw = {
        "order_id": "Order ID",
        "order_date": "order_date",
        "customer_name": "customer_name",
        "category": "category",
        "amount": "amount",
    }
    records, stats = clean_and_prepare_rows(raw_df, target_to_raw, kill_switch_on=True)
    rec = records[0]
    assert rec["working_values"]["order_id"] == "ORD-1"
    assert rec["working_values"]["customer_name"] == "Bob Smith"
    assert rec["working_values"]["order_date"] == "2026-12-25"
    assert rec["working_values"]["category"] == "Electronics"
    assert rec["working_values"]["amount"] == 1250.5
    # Original data remains untouched
    assert rec["orig_values"]["customer_name"] == "  Bob   Smith  "
    assert rec["orig_values"]["amount"] == "$1,250.50"
    assert stats["whitespace_trimmed"] >= 2


@pytest.mark.unit
def test_cleaner_never_fabricates_missing_ids_or_amounts() -> None:
    raw_df = pd.DataFrame(
        [
            {
                "order_id": "",
                "order_date": "2026-12-01",
                "customer_name": "Alice",
                "category": "Food",
                "amount": "",
            }
        ]
    )
    target_to_raw = {c: c for c in raw_df.columns}
    records, _ = clean_and_prepare_rows(raw_df, target_to_raw, kill_switch_on=True)
    codes = {i["code"] for i in records[0]["issues"]}
    assert "MISSING_ORDER_ID" in codes
    assert "MISSING_AMOUNT" in codes
    assert records[0]["proposed_values"]["order_id"] == ""
    assert records[0]["proposed_values"]["amount"] == ""
