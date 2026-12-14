"""Integration tests for the Sidebar Kill Switch (Auto-Clean & Export Enabled)."""

from __future__ import annotations

import pandas as pd
import pytest

from config.settings import STATUS_BLOCKED, STATUS_READY
from services.pipeline_service import run_preflight_pipeline


@pytest.mark.integration
def test_kill_switch_on_vs_off_behavior() -> None:
    df = pd.DataFrame(
        [
            {
                "order_id": "ORD-KS1",
                "order_date": "12/25/2026",
                "customer_name": "  Alice   Smith  ",
                "category": "Electronics",
                "amount": "120.00",
            }
        ]
    )

    # Kill Switch ON: safe auto-corrections applied and export authorized
    res_on = run_preflight_pipeline(df, "ks.csv", "KS-ON", kill_switch_on=True)
    assert res_on.status_banner == STATUS_READY
    assert res_on.export_eligible is True
    assert res_on.clean_df.iloc[0]["customer_name"] == "Alice Smith"
    assert res_on.clean_df.iloc[0]["order_date"] == "2026-12-25"

    # Kill Switch OFF: read-only audit mode still inspects & suggests fixes, but never modifies or exports
    res_off = run_preflight_pipeline(df, "ks.csv", "KS-OFF", kill_switch_on=False)
    assert res_off.status_banner == STATUS_BLOCKED
    assert res_off.export_eligible is False
    assert res_off.clean_df.shape[0] == 0
    assert res_off.row_records[0]["working_values"]["customer_name"] == "  Alice   Smith  "
    assert res_off.row_records[0]["proposed_values"]["customer_name"] == "Alice Smith"
    assert len(res_off.row_records[0]["corrections"]) >= 2
