"""Integration tests for the Human-in-the-Loop review workflow."""

from __future__ import annotations

import pytest

from config.settings import STATUS_READY, STATUS_REVIEW
from core.review_manager import get_pending_review_records
from services.pipeline_service import run_preflight_pipeline


@pytest.mark.integration
def test_human_review_resolves_conflicting_duplicates_and_edits(
    duplicate_order_ids_df,
    valid_review_decisions,
    invalid_review_decisions,
) -> None:
    # 1. Pending state initially
    res_pending = run_preflight_pipeline(
        duplicate_order_ids_df, "dup.csv", "HR-001"
    )
    assert res_pending.status_banner == STATUS_REVIEW
    assert res_pending.export_eligible is False
    assert len(get_pending_review_records(res_pending.row_records)) == 2

    # 2. Invalid edit is rejected and keeps export blocked
    res_bad_edit = run_preflight_pipeline(
        duplicate_order_ids_df,
        "dup.csv",
        "HR-002",
        review_decisions=invalid_review_decisions,
    )
    assert res_bad_edit.export_eligible is False
    assert res_bad_edit.row_records[0]["reviewer_decision"]["validation_rejected"] is True

    # 3. Valid Approve + Exclude resolves conflict and unlocks clean export
    res_resolved = run_preflight_pipeline(
        duplicate_order_ids_df,
        "dup.csv",
        "HR-003",
        review_decisions=valid_review_decisions,
    )
    assert res_resolved.status_banner == STATUS_READY
    assert res_resolved.export_eligible is True
    assert res_resolved.clean_df.shape[0] == 11
    assert "EXCLUDED_BY_HUMAN" in res_resolved.error_report_df["final_record_status"].values
