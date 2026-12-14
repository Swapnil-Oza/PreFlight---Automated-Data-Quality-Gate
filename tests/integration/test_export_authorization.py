"""Integration tests for central Python export authorization."""

from __future__ import annotations

import pytest

from core.export_manager import (
    export_clean_csv_if_authorized,
    export_error_report_csv_if_authorized,
)
from services.pipeline_service import run_preflight_pipeline


@pytest.mark.integration
def test_export_authorization_matrix(
    valid_sales_df,
    high_corruption_df,
    invalid_categories_df,
    sample_datasets,
) -> None:
    # 1. Clean passes
    r_ok = run_preflight_pipeline(valid_sales_df, "ok.csv", "EXP-1")
    ok, c_bytes, _ = export_clean_csv_if_authorized(
        r_ok.clean_df, r_ok.schema_valid, r_ok.guard_1_triggered, r_ok.kill_switch_on, 0, 0, 0
    )
    assert ok is True and c_bytes is not None

    # 2. Guard 1 blocks
    r_g1 = run_preflight_pipeline(high_corruption_df, "g1.csv", "EXP-2")
    assert r_g1.export_eligible is False
    ok_g1, bytes_g1, _ = export_clean_csv_if_authorized(
        r_g1.clean_df, r_g1.schema_valid, r_g1.guard_1_triggered, r_g1.kill_switch_on, 0, 0, 0
    )
    assert ok_g1 is False and bytes_g1 is None

    # 3. Missing schema blocks
    from core.data_loader import ingest_file_bytes

    p5 = sample_datasets["preset_5"]
    df5, _, _, _ = ingest_file_bytes(p5["csv_text"].encode("utf-8"), p5["filename"])
    r_s = run_preflight_pipeline(df5, p5["filename"], "EXP-3")
    assert r_s.export_eligible is False

    # 4. Pending human review blocks both clean and error report export
    r_hr = run_preflight_pipeline(invalid_categories_df, "hr.csv", "EXP-4")
    assert r_hr.export_eligible is False
    err_ok, err_bytes, _ = export_error_report_csv_if_authorized(
        r_hr.error_report_df, r_hr.export_eligible, r_hr.export_block_reasons
    )
    assert err_ok is False and err_bytes is None

    # 5. Kill Switch OFF blocks
    r_ks = run_preflight_pipeline(valid_sales_df, "ks.csv", "EXP-5", kill_switch_on=False)
    assert r_ks.export_eligible is False
