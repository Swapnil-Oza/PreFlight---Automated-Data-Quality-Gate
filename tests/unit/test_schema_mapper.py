"""Unit tests for core.schema_mapper."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import pytest

from core.schema_mapper import compute_header_mappings, heuristic_header_match


@pytest.mark.unit
def test_synonym_order_hash_and_amt_map_correctly() -> None:
    t1, c1, _ = heuristic_header_match("Order #")
    t2, c2, _ = heuristic_header_match("Amt ($)")
    assert t1 == "order_id" and c1 >= 0.95
    assert t2 == "amount" and c2 >= 0.95


@pytest.mark.unit
def test_high_confidence_mappings_are_auto_applied() -> None:
    headers = ["Transaction ID", "Date of Purchase", "Client Name", "Product Type", "Amt ($)"]
    proposals, meta = compute_header_mappings(headers)
    mapped = {p["raw_header"]: p for p in proposals}
    assert mapped["Transaction ID"]["target_col"] == "order_id"
    assert mapped["Transaction ID"]["status"] == "Auto-Applied"
    assert meta["pending_confirmation_count"] == 0
    assert not meta["used_llm"]


@pytest.mark.unit
def test_low_confidence_mappings_require_confirmation() -> None:
    headers = ["order_id", "order_date", "customer_name", "Dept", "amount"]
    proposals, meta = compute_header_mappings(headers)
    dept = next(p for p in proposals if p["raw_header"] == "Dept")
    assert dept["confidence"] < 0.90
    assert dept["needs_confirmation"] is True
    assert meta["pending_confirmation_count"] == 1


@pytest.mark.unit
def test_duplicate_target_mappings_are_rejected_as_conflicts() -> None:
    headers = ["Order #", "Transaction ID", "order_date", "customer_name", "category", "amount"]
    proposals, meta = compute_header_mappings(headers)
    assert "order_id" in meta["conflicts"]
    conflicts = [p for p in proposals if p["conflict"]]
    assert len(conflicts) == 2
    assert all(p["needs_confirmation"] for p in conflicts)


@pytest.mark.unit
def test_missing_api_key_triggers_fuzzy_fallback() -> None:
    proposals, meta = compute_header_mappings(["Order #", "Amt ($)"], api_key=None)
    assert meta["used_llm"] is False
    assert meta["estimated_llm_cost"] == 0.0
    assert all(p["method"] == "Fuzzy Matching" for p in proposals)


@pytest.mark.unit
def test_failed_llm_request_falls_back_to_fuzzy() -> None:
    def failing_llm(_headers: List[str], _key: str) -> Tuple[Optional[Dict[str, Dict[str, Any]]], Optional[str], Dict[str, int]]:
        return None, "Simulated timeout", {"prompt_tokens": 0, "completion_tokens": 0}

    proposals, meta = compute_header_mappings(
        ["Order #", "Amt ($)"],
        api_key="dummy-key",
        llm_mapper_fn=failing_llm,
    )
    assert meta["used_llm"] is False
    assert meta["llm_error"] == "Simulated timeout"
    mapped = {p["raw_header"]: p["target_col"] for p in proposals}
    assert mapped["Order #"] == "order_id"
    assert mapped["Amt ($)"] == "amount"


@pytest.mark.unit
def test_successful_llm_mapping_distinguishes_score_source() -> None:
    def mock_llm(_headers: List[str], _key: str) -> Tuple[Optional[Dict[str, Dict[str, Any]]], Optional[str], Dict[str, int]]:
        return (
            {
                "Custom_Amt_Field": {
                    "target": "amount",
                    "confidence": 0.96,
                    "rationale": "LLM matched amount header",
                }
            },
            None,
            {"prompt_tokens": 200, "completion_tokens": 80},
        )

    proposals, meta = compute_header_mappings(
        ["order_id", "order_date", "customer_name", "category", "Custom_Amt_Field"],
        api_key="test-key",
        llm_mapper_fn=mock_llm,
    )
    assert meta["used_llm"] is True
    assert meta["estimated_llm_cost"] > 0.0
    custom = next(p for p in proposals if p["raw_header"] == "Custom_Amt_Field")
    assert custom["method"] == "LLM Mapping"
    assert custom["score_source"] == "LLM Self-Reported Confidence"


@pytest.mark.unit
def test_llm_service_handles_success_http_error_and_connection_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import io
    import json
    import urllib.error
    import urllib.request

    from services.llm_service import suggest_header_mappings_via_llm

    class _FakeResp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    payload = json.dumps(
        {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "mappings": {
                                    "Amt": {
                                        "target": "amount",
                                        "confidence": 0.96,
                                        "rationale": "matched",
                                    }
                                }
                            }
                        )
                    }
                }
            ],
            "usage": {"prompt_tokens": 120, "completion_tokens": 40},
        }
    ).encode("utf-8")

    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=10: _FakeResp(payload))
    res, err, usage = suggest_header_mappings_via_llm(["Amt"], api_key="sk-secret")
    assert err is None
    assert res["Amt"]["target"] == "amount"
    assert usage["prompt_tokens"] == 120

    def raise_http(req, timeout=10):
        raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {}, None)

    monkeypatch.setattr(urllib.request, "urlopen", raise_http)
    res_http, err_http, _ = suggest_header_mappings_via_llm(["Amt"], api_key="sk-secret")
    assert res_http is None
    assert "401" in err_http
    assert "sk-secret" not in err_http

    def raise_url(req, timeout=10):
        raise urllib.error.URLError("timeout")

    monkeypatch.setattr(urllib.request, "urlopen", raise_url)
    res_url, err_url, _ = suggest_header_mappings_via_llm(["Amt"], api_key="sk-secret")
    assert res_url is None
    assert "connection error" in err_url.lower()

