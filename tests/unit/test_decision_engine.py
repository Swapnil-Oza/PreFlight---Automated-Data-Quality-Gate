"""Unit tests for core.decision_engine."""

from __future__ import annotations

import pytest

from core.decision_engine import classify_decisions


@pytest.mark.unit
def test_decision_engine_classifies_rule_model_and_human() -> None:
    mappings = [
        {"raw_header": "order_id", "target_col": "order_id", "method": "Fuzzy Matching", "confidence": 1.0, "status": "Auto-Applied", "needs_confirmation": False, "conflict": False},
        {"raw_header": "Amt ($)", "target_col": "amount", "method": "LLM Mapping", "confidence": 0.96, "status": "Auto-Applied", "needs_confirmation": False, "conflict": False},
        {"raw_header": "Dept", "target_col": "category", "method": "Fuzzy Matching", "confidence": 0.86, "status": "Needs Confirmation (<0.90)", "needs_confirmation": True, "conflict": False},
    ]
    rows = [
        {"final_status": "VALID"},
        {"final_status": "NEEDS_REVIEW"},
        {"final_status": "REJECTED"},
    ]
    summary = classify_decisions(mappings, rows, kill_switch_on=True)
    actors = {entry["scope"]: entry["actor"] for entry in summary["matrix"]}
    assert actors["Header: order_id"] == "RULE"
    assert actors["Header: Amt ($)"] == "MODEL"
    assert actors["Header: Dept"] == "HUMAN"
    assert summary["counts"]["RULE"] >= 3
    assert summary["counts"]["MODEL"] == 1
    assert summary["counts"]["HUMAN"] >= 2
