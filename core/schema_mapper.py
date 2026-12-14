"""
Smart header mapper module for PreFlight.
Combines exact normalization, maintained synonym matching, heuristic similarity,
and optional LLM suggestions while clearly separating heuristic vs LLM confidence
scores and preventing silent duplicate target mappings.
"""

from __future__ import annotations

import difflib
import re
from typing import Any, Callable, Dict, List, Optional, Tuple

from config.settings import (
    CONFIDENCE_AUTO_APPLY,
    CONFIDENCE_CANDIDATE,
    DEFAULT_INPUT_COST_PER_1M,
    DEFAULT_OUTPUT_COST_PER_1M,
    HEADER_SYNONYMS,
    REQUIRED_COLUMNS,
)
from core.cost_estimator import estimate_execution_costs
from core.data_loader import normalize_header_key
from services.llm_service import suggest_header_mappings_via_llm


def heuristic_header_match(raw_header: str) -> Tuple[Optional[str], float, str]:
    """Deterministic synonym + similarity matching with explicit heuristic score."""
    norm = normalize_header_key(raw_header)
    if not norm:
        return None, 0.0, "Empty header cannot be mapped."

    clean_for_match = re.sub(r"\s*\(dup #\d+\)$", "", norm).strip()

    if clean_for_match in HEADER_SYNONYMS:
        target, score, rationale = HEADER_SYNONYMS[clean_for_match]
        return target, score, rationale

    alpha_key = re.sub(r"[^a-z0-9]+", " ", clean_for_match).strip()
    if alpha_key in HEADER_SYNONYMS:
        target, score, rationale = HEADER_SYNONYMS[alpha_key]
        return target, min(score, 0.96), f"Normalized punctuation match -> '{target}'."

    best_target: Optional[str] = None
    best_score: float = 0.0
    best_ref: str = ""
    candidates: List[Tuple[str, str]] = [(c, c) for c in REQUIRED_COLUMNS] + [
        (syn, meta[0]) for syn, meta in HEADER_SYNONYMS.items()
    ]
    for ref_label, target_col in candidates:
        seq_ratio = difflib.SequenceMatcher(
            None, alpha_key, ref_label.replace("_", " ")
        ).ratio()
        tokens_a = set(alpha_key.split())
        tokens_b = set(ref_label.replace("_", " ").split())
        jaccard = (
            (len(tokens_a & tokens_b) / len(tokens_a | tokens_b))
            if (tokens_a | tokens_b)
            else 0.0
        )
        blended = round(0.72 * seq_ratio + 0.28 * jaccard, 2)
        if blended > best_score:
            best_score = blended
            best_target = target_col
            best_ref = ref_label

    if best_score < 0.45:
        return (
            None,
            round(best_score, 2),
            f"No reliable heuristic match (best similarity {best_score:.2f} < 0.45).",
        )

    capped_score = min(best_score, 0.93)
    return (
        best_target,
        capped_score,
        f"Heuristic string/token similarity to '{best_ref}' (score {capped_score:.2f}).",
    )


def compute_header_mappings(
    raw_headers: List[str],
    manual_overrides: Optional[Dict[str, Optional[str]]] = None,
    api_key: Optional[str] = None,
    input_cost_per_1m: float = DEFAULT_INPUT_COST_PER_1M,
    output_cost_per_1m: float = DEFAULT_OUTPUT_COST_PER_1M,
    llm_mapper_fn: Optional[
        Callable[
            [List[str], str],
            Tuple[Optional[Dict[str, Dict[str, Any]]], Optional[str], Dict[str, int]],
        ]
    ] = None,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """
    Build column mapping proposals, enforce confidence thresholds, and block conflicting targets.
    """
    manual_overrides = manual_overrides or {}
    llm_suggestions: Optional[Dict[str, Dict[str, Any]]] = None
    llm_error: Optional[str] = None
    used_llm = False
    usage: Dict[str, int] = {"prompt_tokens": 0, "completion_tokens": 0}

    needs_semantic = any(
        normalize_header_key(h) not in REQUIRED_COLUMNS and h not in manual_overrides
        for h in raw_headers
    )
    if api_key and api_key.strip() and needs_semantic:
        mapper = llm_mapper_fn or suggest_header_mappings_via_llm
        llm_suggestions, llm_error, usage = mapper(raw_headers, api_key.strip())
        if llm_suggestions is not None:
            used_llm = True

    cost_info = estimate_execution_costs(
        used_llm=used_llm,
        prompt_tokens=usage.get("prompt_tokens", 0),
        completion_tokens=usage.get("completion_tokens", 0),
        input_cost_per_1m=input_cost_per_1m,
        output_cost_per_1m=output_cost_per_1m,
    )

    proposals: List[Dict[str, Any]] = []
    for raw_h in raw_headers:
        if raw_h in manual_overrides:
            chosen = manual_overrides[raw_h]
            target_val = chosen if chosen in REQUIRED_COLUMNS else None
            proposals.append(
                {
                    "raw_header": raw_h,
                    "normalized_header": normalize_header_key(raw_h),
                    "target_col": target_val,
                    "method": "Manual Mapping",
                    "score_source": "Human Confirmed",
                    "confidence": 1.00,
                    "rationale": (
                        f"Human mapped '{raw_h}' -> '{target_val}'."
                        if target_val
                        else f"Human marked '{raw_h}' as ignored / unmapped."
                    ),
                    "status": "Confirmed (Manual)" if target_val else "Unmapped (Ignored)",
                    "needs_confirmation": False,
                    "conflict": False,
                }
            )
            continue

        norm_h = normalize_header_key(raw_h)
        if norm_h in REQUIRED_COLUMNS:
            proposals.append(
                {
                    "raw_header": raw_h,
                    "normalized_header": norm_h,
                    "target_col": norm_h,
                    "method": "Fuzzy Matching",
                    "score_source": "Heuristic Similarity (Exact)",
                    "confidence": 1.00,
                    "rationale": f"Exact match after whitespace/case normalization ('{raw_h}' -> '{norm_h}').",
                    "status": "Auto-Applied",
                    "needs_confirmation": False,
                    "conflict": False,
                }
            )
            continue

        llm_hit = llm_suggestions.get(raw_h) if llm_suggestions else None
        if isinstance(llm_hit, dict) and (
            llm_hit.get("target") in REQUIRED_COLUMNS or llm_hit.get("target") is None
        ):
            target_col = llm_hit.get("target")
            try:
                conf = max(0.0, min(1.0, float(llm_hit.get("confidence", 0.0))))
            except (TypeError, ValueError):
                conf = 0.0
            rationale = str(llm_hit.get("rationale", "Suggested by optional LLM header mapper."))
            method = "LLM Mapping"
            score_source = "LLM Self-Reported Confidence"
        else:
            target_col, conf, rationale = heuristic_header_match(raw_h)
            method = "Fuzzy Matching"
            score_source = "Heuristic Similarity"

        if target_col is None:
            status = "Unmapped (Needs Confirmation)"
            needs_conf = False
        elif conf >= CONFIDENCE_AUTO_APPLY:
            status = "Auto-Applied"
            needs_conf = False
        elif conf >= CONFIDENCE_CANDIDATE:
            status = "Candidate (Review Recommended)"
            needs_conf = False
        else:
            status = "Needs Confirmation (<0.90)"
            needs_conf = True

        proposals.append(
            {
                "raw_header": raw_h,
                "normalized_header": norm_h,
                "target_col": target_col,
                "method": method,
                "score_source": score_source,
                "confidence": round(conf, 2),
                "rationale": rationale,
                "status": status,
                "needs_confirmation": needs_conf,
                "conflict": False,
            }
        )

    target_counts: Dict[str, List[int]] = {}
    for idx, p in enumerate(proposals):
        t = p["target_col"]
        if t:
            target_counts.setdefault(t, []).append(idx)

    conflicts: List[str] = []
    for target_col, indices in target_counts.items():
        if len(indices) > 1:
            conflicts.append(target_col)
            for idx in indices:
                proposals[idx]["conflict"] = True
                proposals[idx]["needs_confirmation"] = True
                proposals[idx]["status"] = f"Conflict -> '{target_col}' (Human Confirmation Required)"

    methods_used = sorted({p["method"] for p in proposals})
    meta = {
        "used_llm": used_llm,
        "llm_error": llm_error,
        "estimated_llm_cost": cost_info["estimated_llm_cost"],
        "cost_breakdown": cost_info,
        "mapping_method_summary": " + ".join(methods_used) if methods_used else "Fuzzy Matching",
        "conflicts": conflicts,
        "pending_confirmation_count": sum(1 for p in proposals if p["needs_confirmation"]),
    }
    return proposals, meta
