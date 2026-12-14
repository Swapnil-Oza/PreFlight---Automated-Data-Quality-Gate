"""Security tests for Python-level export authorization and CSV export sanitization."""

from __future__ import annotations

import pytest

from core.export_manager import (
    dataframe_to_safe_csv_bytes,
    export_clean_csv_if_authorized,
)
from services.pipeline_service import run_preflight_pipeline


@pytest.mark.security
def test_cannot_bypass_export_authorization_or_emit_unsanitized_csv(
    formula_injection_df, high_corruption_df
) -> None:
    # Attempt to export a Guard-1 blocked dataset directly via export_manager
    r_blocked = run_preflight_pipeline(high_corruption_df, "blocked.csv", "SEC-E1")
    ok, payload, reasons = export_clean_csv_if_authorized(
        clean_df=r_blocked.clean_df,
        schema_valid=r_blocked.schema_valid,
        guard_1_triggered=r_blocked.guard_1_triggered,
        kill_switch_on=True,
        pending_mapping_confs=0,
        pending_row_reviews=0,
        unresolved_rejected_rows=0,
    )
    assert ok is False
    assert payload is None
    assert reasons

    # Verify error report CSV for formula injection dataset neutralizes all dangerous prefixes
    r_inj = run_preflight_pipeline(formula_injection_df, "inj.csv", "SEC-E2")
    err_csv = dataframe_to_safe_csv_bytes(r_inj.error_report_df).decode("utf-8")
    for line in err_csv.splitlines()[1:]:
        # Every CSV field cell must never start unquoted with =, +, -, @
        assert not line.startswith(("=", "+", "-", "@"))

    # Even if an operator approves sanitized numeric-formula text rows (+1+1, -2+3, @SUM),
    # clean CSV export remains neutralized with leading single quote
    decisions = {
        "ROW-0001": {"action": "EXCLUDE"},
        "ROW-0002": {"action": "APPROVE"},
        "ROW-0003": {"action": "APPROVE"},
        "ROW-0004": {"action": "APPROVE"},
    }
    r_approved = run_preflight_pipeline(
        formula_injection_df, "inj.csv", "SEC-E3", review_decisions=decisions
    )
    assert r_approved.export_eligible is True
    clean_csv = dataframe_to_safe_csv_bytes(r_approved.clean_df).decode("utf-8")
    assert "'+1+1" in clean_csv
    assert "'-2+3" in clean_csv
    assert "'@SUM(A1:A10)" in clean_csv
