"""Integration tests covering all five built-in demonstration datasets."""

from __future__ import annotations

import pytest

from config.settings import STATUS_BLOCKED, STATUS_READY, STATUS_REVIEW
from core.data_loader import ingest_file_bytes
from services.pipeline_service import run_preflight_pipeline


@pytest.mark.integration
@pytest.mark.parametrize(
    "preset_key,expected_status,expected_export_eligible",
    [
        ("preset_1", STATUS_READY, True),
        ("preset_2", STATUS_BLOCKED, False),
        ("preset_3", STATUS_REVIEW, False),
        ("preset_4", STATUS_REVIEW, False),
        ("preset_5", STATUS_BLOCKED, False),
    ],
)
def test_five_sample_datasets_produce_expected_outcomes(
    sample_datasets,
    preset_key: str,
    expected_status: str,
    expected_export_eligible: bool,
) -> None:
    pdata = sample_datasets[preset_key]
    df, _, dup_h, err = ingest_file_bytes(
        pdata["csv_text"].encode("utf-8"), pdata["filename"]
    )
    assert err is None and df is not None

    res = run_preflight_pipeline(
        raw_df=df,
        filename=pdata["filename"],
        execution_id=f"SAMPLE-{preset_key}",
        preset_key=preset_key,
        preset_name=pdata["name"],
        duplicate_raw_headers=dup_h,
    )
    assert res.status_banner == expected_status
    assert res.export_eligible is expected_export_eligible

    if preset_key == "preset_1":
        assert list(res.clean_df["order_date"])[0] == "2026-12-05"
        assert res.clean_df.iloc[0]["customer_name"] == "Alice Johnson"
    elif preset_key == "preset_2":
        assert res.guard_1_triggered is True
        assert res.error_pct == 40.0
    elif preset_key == "preset_3":
        assert res.guard_2_triggered is True
        assert res.flagged_human_count == 2
    elif preset_key == "preset_4":
        assert res.guard_3_triggered is True
        assert res.flagged_human_count == 5
    elif preset_key == "preset_5":
        assert res.schema_valid is False
        assert "order_id" in res.missing_required_cols
