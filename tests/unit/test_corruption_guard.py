"""Unit tests for guards.corruption_guard."""

from __future__ import annotations

import pytest

from guards.corruption_guard import evaluate_corruption_guard


@pytest.mark.unit
def test_zero_percent_corruption_passes() -> None:
    res = evaluate_corruption_guard(distinct_error_rows=0, total_rows=10)
    assert res["status"] == "PASSED"
    assert res["triggered"] is False
    assert res["error_pct"] == 0.0


@pytest.mark.unit
def test_exactly_20_percent_corruption_passes() -> None:
    res = evaluate_corruption_guard(distinct_error_rows=2, total_rows=10)
    assert res["status"] == "PASSED"
    assert res["triggered"] is False
    assert res["error_pct"] == 20.0


@pytest.mark.unit
def test_above_20_percent_corruption_blocks() -> None:
    res = evaluate_corruption_guard(distinct_error_rows=3, total_rows=10)
    assert res["status"] == "BLOCKED"
    assert res["triggered"] is True
    assert res["error_pct"] == 30.0


@pytest.mark.unit
def test_empty_dataset_blocked_safely() -> None:
    res = evaluate_corruption_guard(distinct_error_rows=0, total_rows=0)
    assert res["status"] == "BLOCKED"
    assert res["triggered"] is True
