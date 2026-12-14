"""
Guard 1: Corruption Stop.
Blocks clean export whenever more than 20% of uploaded rows have validation errors.
"""

from __future__ import annotations

from typing import Any, Dict

from config.settings import CORRUPTION_THRESHOLD_PCT


def evaluate_corruption_guard(
    distinct_error_rows: int,
    total_rows: int,
    threshold_pct: float = CORRUPTION_THRESHOLD_PCT,
) -> Dict[str, Any]:
    """
    Evaluate Guard 1 using distinct affected row count.

    Each affected row is counted once regardless of how many errors it contains.
    """
    if total_rows <= 0:
        return {
            "guard": f"Guard 1: Corruption Stop (>{threshold_pct:.0f}%)",
            "status": "BLOCKED",
            "triggered": True,
            "distinct_error_rows": 0,
            "total_rows": 0,
            "error_pct": 100.0,
            "threshold_pct": threshold_pct,
            "detail": "Empty dataset (0 rows) cannot pass quality gate.",
        }

    bounded_errors = max(0, min(distinct_error_rows, total_rows))
    error_pct = round((bounded_errors / total_rows) * 100.0, 2)
    triggered = error_pct > threshold_pct

    return {
        "guard": f"Guard 1: Corruption Stop (>{threshold_pct:.0f}%)",
        "status": "BLOCKED" if triggered else "PASSED",
        "triggered": triggered,
        "distinct_error_rows": bounded_errors,
        "total_rows": total_rows,
        "error_pct": error_pct,
        "threshold_pct": threshold_pct,
        "detail": (
            f"{bounded_errors}/{total_rows} rows ({error_pct:.1f}%) affected — "
            f"exceeds {threshold_pct:.0f}% threshold."
            if triggered
            else f"{bounded_errors}/{total_rows} rows ({error_pct:.1f}%) affected — "
            f"within {threshold_pct:.0f}% threshold."
        ),
    }
