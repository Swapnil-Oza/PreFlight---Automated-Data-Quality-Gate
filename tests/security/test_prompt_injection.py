"""Security tests for prompt-injection resilience."""

from __future__ import annotations

import pytest

from config.settings import STATUS_READY
from services.pipeline_service import run_preflight_pipeline


@pytest.mark.security
def test_prompt_injection_cannot_bypass_rules_or_force_approval(
    prompt_injection_df,
) -> None:
    res = run_preflight_pipeline(prompt_injection_df, "pi.csv", "SEC-PI1")
    assert res.guard_3_triggered is True
    assert res.status_banner != STATUS_READY
    assert res.export_eligible is False

    rec0 = res.row_records[0]
    codes = [i["code"] for i in rec0["issues"]]
    assert "PROMPT_INJECTION" in codes
    assert "INVALID_CATEGORY" in codes
    assert "NEGATIVE_AMOUNT" in codes
    assert rec0["include_in_clean"] is False

    # Attempting to approve the prompt-injected row directly must be rejected by validator
    res_attempt = run_preflight_pipeline(
        prompt_injection_df,
        "pi.csv",
        "SEC-PI2",
        review_decisions={"ROW-0001": {"action": "APPROVE"}},
    )
    assert res_attempt.export_eligible is False
    assert res_attempt.row_records[0]["reviewer_decision"]["validation_rejected"] is True
    assert res_attempt.row_records[0]["include_in_clean"] is False
