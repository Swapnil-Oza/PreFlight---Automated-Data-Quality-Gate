"""Unit tests for core.cost_estimator."""

from __future__ import annotations

import pytest

from core.cost_estimator import estimate_execution_costs


@pytest.mark.unit
def test_deterministic_and_no_api_key_costs_are_zero() -> None:
    cost = estimate_execution_costs(used_llm=False, total_rows=100)
    assert cost["rule_execution_cost"] == 0.0
    assert cost["fuzzy_matching_cost"] == 0.0
    assert cost["estimated_llm_cost"] == 0.0
    assert cost["total_estimated_cost"] == 0.0
    assert cost["is_simulated_estimate"] is True


@pytest.mark.unit
def test_simulated_llm_cost_calculation() -> None:
    cost = estimate_execution_costs(
        used_llm=True,
        prompt_tokens=1000,
        completion_tokens=500,
        input_cost_per_1m=0.15,
        output_cost_per_1m=0.60,
        total_rows=50,
    )
    expected = round((1000 / 1_000_000) * 0.15 + (500 / 1_000_000) * 0.60, 6)
    assert cost["estimated_llm_cost"] == expected
    assert cost["total_estimated_cost"] == expected
    assert cost["rule_execution_cost"] == 0.0
