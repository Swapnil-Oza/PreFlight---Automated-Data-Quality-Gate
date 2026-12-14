"""Unit tests for core.audit_logger."""

from __future__ import annotations

import datetime

import pytest

from core.audit_logger import (
    filter_audit_log,
    generate_execution_id,
    upsert_session_audit_log,
)
from services.pipeline_service import run_preflight_pipeline


@pytest.mark.unit
def test_audit_logger_generates_ids_and_retains_multiple_runs(
    valid_sales_df, high_corruption_df
) -> None:
    eid1 = generate_execution_id(1, datetime.datetime(2026, 12, 14, 9, 0, 0))
    eid2 = generate_execution_id(2, datetime.datetime(2026, 12, 14, 9, 5, 0))
    assert eid1 == "PF-20261214-001"
    assert eid2 == "PF-20261214-002"

    res1 = run_preflight_pipeline(valid_sales_df, "valid.csv", eid1)
    res2 = run_preflight_pipeline(high_corruption_df, "bad.csv", eid2)

    log = []
    upsert_session_audit_log(log, res1)
    upsert_session_audit_log(log, res2)
    assert len(log) == 2
    assert log[0]["Execution ID"] == eid2
    assert "Guard 1=BLOCKED" in log[0]["Guard Statuses"]

    blocked_only = filter_audit_log(log, "BLOCKED BY GUARD")
    assert len(blocked_only) == 1
    assert blocked_only[0]["Filename"] == "bad.csv"
