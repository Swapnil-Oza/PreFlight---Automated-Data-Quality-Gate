"""Integration tests for end-to-end PreFlight pipeline execution."""

from __future__ import annotations

from pathlib import Path

import pytest

from config.settings import STATUS_BLOCKED, STATUS_READY, STATUS_REVIEW
from core.data_loader import load_file_from_path
from core.export_manager import export_clean_csv_if_authorized
from services.pipeline_service import run_preflight_from_bytes, run_preflight_pipeline


@pytest.mark.integration
def test_complete_upload_to_export_success_path(temp_xlsx_file: Path) -> None:
    df, _, dup_h, err = load_file_from_path(str(temp_xlsx_file))
    assert err is None and df is not None

    res = run_preflight_pipeline(
        raw_df=df,
        filename=temp_xlsx_file.name,
        execution_id="INT-001",
        duplicate_raw_headers=dup_h,
    )
    assert res.schema_valid is True
    assert res.status_banner == STATUS_READY
    assert res.export_eligible is True
    assert res.clean_df.shape[0] == 2
    assert len(res.six_layers) == 6
    assert any("Order #" in ev for ev in res.execution_trace)

    ok, csv_bytes, _ = export_clean_csv_if_authorized(
        clean_df=res.clean_df,
        schema_valid=res.schema_valid,
        guard_1_triggered=res.guard_1_triggered,
        kill_switch_on=res.kill_switch_on,
        pending_mapping_confs=res.mapping_meta["pending_confirmation_count"],
        pending_row_reviews=res.flagged_human_count,
        unresolved_rejected_rows=0,
    )
    assert ok is True
    assert csv_bytes is not None
    assert b"ORD-X1" in csv_bytes


@pytest.mark.integration
def test_pipeline_unsuccessful_paths_and_malformed_bytes(
    high_corruption_df, invalid_categories_df
) -> None:
    bad_upload = run_preflight_from_bytes(b"", "empty.csv", "INT-002")
    assert bad_upload["ok"] is False
    assert bad_upload["result"] is None

    res_corrupt = run_preflight_pipeline(high_corruption_df, "corrupt.csv", "INT-003")
    assert res_corrupt.status_banner == STATUS_BLOCKED
    assert res_corrupt.export_eligible is False

    res_review = run_preflight_pipeline(invalid_categories_df, "review.csv", "INT-004")
    assert res_review.status_banner == STATUS_REVIEW
    assert res_review.export_eligible is False
