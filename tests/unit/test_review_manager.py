"""Unit tests for core.review_manager."""

from __future__ import annotations

import pandas as pd
import pytest

from core.cleaner import clean_and_prepare_rows
from core.review_manager import (
    apply_review_decisions,
    get_pending_review_records,
    record_reviewer_action,
)


@pytest.mark.unit
def test_review_queue_approval_exclusion_and_invalid_edit_rejection() -> None:
    raw_df = pd.DataFrame(
        [
            {
                "order_id": "ORD-1",
                "order_date": "2026-12-01",
                "customer_name": "Alice",
                "category": "Hardware",
                "amount": "50.00",
            },
            {
                "order_id": "ORD-2",
                "order_date": "03/04/2026",
                "customer_name": "Bob",
                "category": "Office",
                "amount": "80.00",
            },
        ]
    )
    target_to_raw = {c: c for c in raw_df.columns}
    records, _ = clean_and_prepare_rows(raw_df, target_to_raw, kill_switch_on=True)
    pending = get_pending_review_records(records)
    assert len(pending) == 2

    # Invalid approval (still invalid category) must be rejected; ROW-0002 excluded
    decisions = {
        "ROW-0001": {"action": "APPROVE", "note": "Attempt invalid approve"},
        "ROW-0002": {"action": "EXCLUDE", "note": "Drop ambiguous date"},
    }
    apply_review_decisions(records, decisions, kill_switch_on=True)
    assert records[0]["reviewer_decision"]["validation_rejected"] is True
    assert records[0]["final_status"] == "NEEDS_REVIEW"
    assert records[0]["include_in_clean"] is False
    assert records[1]["final_status"] == "EXCLUDED_BY_HUMAN"
    assert records[1]["include_in_clean"] is False

    # Valid edit & approve succeeds
    decisions["ROW-0001"] = {
        "action": "EDIT_APPROVE",
        "edited_values": {
            "order_id": "ORD-1",
            "order_date": "2026-12-01",
            "customer_name": "Alice",
            "category": "Electronics",
            "amount": "50.00",
        },
    }
    apply_review_decisions(records, decisions, kill_switch_on=True)
    assert records[0]["final_status"] == "EDITED_AND_APPROVED"
    assert records[0]["include_in_clean"] is True


@pytest.mark.unit
def test_record_reviewer_action_preserves_history() -> None:
    history = []
    record_reviewer_action(history, "PF-001", "ROW-0001", "ORD-1", "EXCLUDE", "Dropped")
    assert len(history) == 1
    assert history[0]["Execution ID"] == "PF-001"
    assert history[0]["Action"] == "EXCLUDE"
