"""Unit tests for core.export_manager."""

from __future__ import annotations

import pandas as pd
import pytest

from core.export_manager import (
    build_clean_dataframe,
    build_error_report_dataframe,
    dataframe_to_safe_csv_bytes,
    export_clean_csv_if_authorized,
)


@pytest.mark.unit
def test_clean_output_and_error_report_generation() -> None:
    row_records = [
        {
            "row_uid": "ROW-0001",
            "orig_row_num": 1,
            "orig_values": {"order_id": "O1", "order_date": "2026-12-01", "customer_name": "Alice", "category": "Food", "amount": "20.00"},
            "working_values": {"order_id": "O1", "order_date": "2026-12-01", "customer_name": "Alice", "category": "Food", "amount": 20.0},
            "corrections": [],
            "issues": [],
            "auto_dedup": False,
            "reviewer_decision": None,
            "final_status": "VALID",
            "include_in_clean": True,
        },
        {
            "row_uid": "ROW-0002",
            "orig_row_num": 2,
            "orig_values": {"order_id": "O2", "order_date": "2026-12-01", "customer_name": "Bob", "category": "Food", "amount": "-10.00"},
            "working_values": {"order_id": "O2", "order_date": "2026-12-01", "customer_name": "Bob", "category": "Food", "amount": "-10.00"},
            "corrections": [],
            "issues": [{"code": "NEGATIVE_AMOUNT", "desc": "Negative amount", "severity": "REJECTED"}],
            "auto_dedup": False,
            "reviewer_decision": {"action": "EXCLUDE"},
            "final_status": "EXCLUDED_BY_HUMAN",
            "include_in_clean": False,
        },
    ]
    clean_df = build_clean_dataframe(row_records, guard_1_triggered=False, export_eligible=True)
    err_df = build_error_report_dataframe(row_records, schema_valid=True)
    assert clean_df.shape[0] == 1
    assert list(clean_df["order_id"]) == ["O1"]
    assert err_df.shape[0] == 1
    assert err_df.iloc[0]["final_record_status"] == "EXCLUDED_BY_HUMAN"


@pytest.mark.unit
def test_blocked_dataset_cannot_export_even_directly() -> None:
    df = pd.DataFrame(
        [{"order_id": "O1", "order_date": "2026-12-01", "customer_name": "Alice", "category": "Food", "amount": 20.0}]
    )
    ok, csv_bytes, reasons = export_clean_csv_if_authorized(
        clean_df=df,
        schema_valid=True,
        guard_1_triggered=True,
        kill_switch_on=True,
        pending_mapping_confs=0,
        pending_row_reviews=0,
        unresolved_rejected_rows=0,
    )
    assert ok is False
    assert csv_bytes is None
    assert len(reasons) >= 1


@pytest.mark.unit
def test_csv_export_neutralizes_formula_injection() -> None:
    df = pd.DataFrame(
        [{"order_id": "O1", "customer_name": "=1+1", "note": "@SUM(1,2)"}]
    )
    csv_text = dataframe_to_safe_csv_bytes(df).decode("utf-8")
    assert "'=1+1" in csv_text
    assert "'@SUM(1,2)" in csv_text
