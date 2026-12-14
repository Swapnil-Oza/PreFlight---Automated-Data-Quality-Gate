"""Security tests for spreadsheet and CSV formula injection defenses."""

from __future__ import annotations

import pandas as pd
import pytest

from guards.injection_guard import scan_text_for_injection
from services.pipeline_service import run_preflight_pipeline


@pytest.mark.security
def test_formula_injection_across_multiple_columns_is_caught_and_sanitized(
    formula_injection_df,
) -> None:
    res = run_preflight_pipeline(formula_injection_df, "inj.csv", "SEC-F1")
    assert res.guard_3_triggered is True
    assert res.export_eligible is False

    # Also test formula payloads placed in order_id, category, and non-numeric amount
    multi_col = pd.DataFrame(
        [
            {
                "order_id": "=CMD|' /C calc'!A0",
                "order_date": "2026-12-01",
                "customer_name": "Alice",
                "category": "+SUM(1,2)",
                "amount": "@HYPERLINK()",
            }
        ]
    )
    res_multi = run_preflight_pipeline(multi_col, "multi_inj.csv", "SEC-F2")
    assert res_multi.guard_3_triggered is True
    codes = [i["code"] for i in res_multi.row_records[0]["issues"]]
    assert any("FORMULA_INJECTION" in c for c in codes)
    # Original value preserved for audit while working value is neutralized
    assert res_multi.row_records[0]["orig_values"]["order_id"] == "=CMD|' /C calc'!A0"
    assert res_multi.row_records[0]["proposed_values"]["order_id"].startswith("'")


@pytest.mark.security
def test_negative_numeric_amounts_do_not_trigger_false_formula_corruption() -> None:
    trig, flags, san, _ = scan_text_for_injection("-499.99", is_amount_field=True)
    assert trig is False
    assert flags == []
    assert san == "-499.99"
