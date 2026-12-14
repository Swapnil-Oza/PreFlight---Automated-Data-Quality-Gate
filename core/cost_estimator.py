"""
Cost estimator module for PreFlight.
Tracks deterministic Python rule execution cost ($0.00), fuzzy matching cost ($0.00),
and clearly labeled simulated/estimated optional LLM API costs.
"""

from __future__ import annotations

from typing import Any, Dict

from config.settings import (
    DEFAULT_INPUT_COST_PER_1M,
    DEFAULT_OUTPUT_COST_PER_1M,
    FUZZY_MATCHING_COST,
    RULE_EXECUTION_COST,
)


def estimate_execution_costs(
    used_llm: bool,
    prompt_tokens: int = 0,
    completion_tokens: int = 0,
    input_cost_per_1m: float = DEFAULT_INPUT_COST_PER_1M,
    output_cost_per_1m: float = DEFAULT_OUTPUT_COST_PER_1M,
    total_rows: int = 0,
) -> Dict[str, Any]:
    """
    Calculate deterministic vs estimated/simulated LLM execution costs.

    All LLM costs are explicitly marked as simulated estimates based on
    configurable token-rate assumptions, never actual billing charges.
    """
    if used_llm and (prompt_tokens > 0 or completion_tokens > 0):
        est_llm_cost = round(
            (max(0, prompt_tokens) / 1_000_000.0) * max(0.0, input_cost_per_1m)
            + (max(0, completion_tokens) / 1_000_000.0) * max(0.0, output_cost_per_1m),
            6,
        )
    else:
        est_llm_cost = 0.0

    total_est_cost = round(RULE_EXECUTION_COST + FUZZY_MATCHING_COST + est_llm_cost, 6)

    return {
        "rule_execution_cost": RULE_EXECUTION_COST,
        "fuzzy_matching_cost": FUZZY_MATCHING_COST,
        "estimated_llm_cost": est_llm_cost,
        "total_estimated_cost": total_est_cost,
        "is_simulated_estimate": True,
        "assumptions": {
            "used_llm": used_llm,
            "prompt_tokens": prompt_tokens if used_llm else 0,
            "completion_tokens": completion_tokens if used_llm else 0,
            "input_cost_per_1m": input_cost_per_1m,
            "output_cost_per_1m": output_cost_per_1m,
            "rows_validated_deterministically": total_rows,
        },
    }
