"""
Shared UI components and Streamlit session-state coordination helpers.
"""

from __future__ import annotations

import hashlib
from typing import Any, Dict, List, Optional

import streamlit as st

from config.settings import (
    DEFAULT_INPUT_COST_PER_1M,
    DEFAULT_OUTPUT_COST_PER_1M,
    STATUS_BLOCKED,
    STATUS_READY,
    STATUS_REVIEW,
)
from core.audit_logger import generate_execution_id, upsert_session_audit_log
from core.data_loader import ingest_file_bytes
from services.pipeline_service import PreFlightResult, run_preflight_pipeline
from ui.sidebar import get_secret_or_env_api_key


def init_session_state() -> None:
    """Initialize all Streamlit session state keys safely."""
    defaults: Dict[str, Any] = {
        "pf_source_mode": "preset",
        "pf_selected_preset": "preset_1",
        "pf_loaded_sig": None,
        "pf_raw_df": None,
        "pf_dup_headers": [],
        "pf_source_meta": {},
        "pf_load_error": None,
        "pf_manual_overrides": {},
        "pf_review_decisions": {},
        "pf_decision_history": [],
        "pf_current_exec_id": None,
        "pf_exec_counter": 0,
        "pf_audit_log": [],
        "pf_last_result": None,
        "pf_ui_feedback": {},
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


def execute_and_store_run(new_exec_id: bool = False) -> Optional[PreFlightResult]:
    """Invoke pipeline_service on current session raw_df and persist result in audit log."""
    raw_df = st.session_state.get("pf_raw_df")
    meta = st.session_state.get("pf_source_meta", {})
    if raw_df is None or not meta:
        return None

    if new_exec_id or not st.session_state.get("pf_current_exec_id"):
        st.session_state["pf_exec_counter"] += 1
        st.session_state["pf_current_exec_id"] = generate_execution_id(
            st.session_state["pf_exec_counter"]
        )

    api_key = st.session_state.get("pf_sidebar_api_key", "") or get_secret_or_env_api_key()
    in_rate = float(st.session_state.get("pf_input_cost_rate", DEFAULT_INPUT_COST_PER_1M))
    out_rate = float(st.session_state.get("pf_output_cost_rate", DEFAULT_OUTPUT_COST_PER_1M))
    kill_switch = bool(st.session_state.get("pf_kill_switch", True))

    res = run_preflight_pipeline(
        raw_df=raw_df,
        filename=meta["filename"],
        execution_id=st.session_state["pf_current_exec_id"],
        trigger_label=meta["trigger_label"],
        preset_key=meta.get("preset_key"),
        preset_name=meta.get("preset_name"),
        duplicate_raw_headers=st.session_state.get("pf_dup_headers", []),
        manual_overrides=st.session_state.get("pf_manual_overrides", {}),
        review_decisions=st.session_state.get("pf_review_decisions", {}),
        kill_switch_on=kill_switch,
        api_key=api_key,
        input_cost_per_1m=in_rate,
        output_cost_per_1m=out_rate,
    )
    st.session_state["pf_last_result"] = res
    upsert_session_audit_log(st.session_state["pf_audit_log"], res)
    return res


def load_data_into_session(
    file_bytes: bytes,
    filename: str,
    trigger_label: str,
    preset_key: Optional[str] = None,
    preset_name: Optional[str] = None,
) -> None:
    """Ingest bytes into session state, reset run-specific decisions, and execute pipeline."""
    sig = hashlib.md5(file_bytes + filename.encode("utf-8")).hexdigest()
    if st.session_state.get("pf_loaded_sig") == sig:
        return

    df, _, dup_headers, err = ingest_file_bytes(file_bytes, filename)
    st.session_state["pf_loaded_sig"] = sig
    st.session_state["pf_manual_overrides"] = {}
    st.session_state["pf_review_decisions"] = {}
    st.session_state["pf_ui_feedback"] = {}

    if err or df is None:
        st.session_state["pf_raw_df"] = None
        st.session_state["pf_dup_headers"] = dup_headers
        st.session_state["pf_load_error"] = err or "Unable to load dataset."
        st.session_state["pf_last_result"] = None
        st.session_state["pf_source_meta"] = {
            "filename": filename,
            "preset_key": preset_key,
            "preset_name": preset_name,
            "trigger_label": trigger_label,
        }
        return

    st.session_state["pf_load_error"] = None
    st.session_state["pf_raw_df"] = df
    st.session_state["pf_dup_headers"] = dup_headers
    st.session_state["pf_source_meta"] = {
        "filename": filename,
        "preset_key": preset_key,
        "preset_name": preset_name,
        "trigger_label": trigger_label,
        "size_bytes": len(file_bytes),
    }
    execute_and_store_run(new_exec_id=True)


def render_header() -> None:
    """Render the PreFlight application banner header."""
    st.markdown(
        """
        <div class="pf-header-box">
            <div class="pf-title">PreFlight — Automated Data Quality Gate</div>
            <div class="pf-subtitle">Validate. Triage. Secure. Approve. &nbsp;|&nbsp; Automated Before-Code-Runs Data Cleaner</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_status_banner(res: PreFlightResult) -> None:
    """Render the three-state status banner."""
    if res.status_banner == STATUS_READY:
        css_cls = "pf-banner-ready"
        headline = (
            f"{STATUS_READY} — All schema, quality, and security gates passed "
            f"({res.valid_clean_count} records approved)."
        )
    elif res.status_banner == STATUS_REVIEW:
        css_cls = "pf-banner-review"
        headline = f"{STATUS_REVIEW} — Export held pending human confirmation or record triage."
    else:
        css_cls = "pf-banner-blocked"
        headline = f"{STATUS_BLOCKED} — Downstream export disabled by PreFlight safety controls."

    detail_html = ""
    if res.export_block_reasons:
        detail_html = (
            "<br><span style='font-weight:400; font-size:0.88rem;'>"
            + " • ".join(res.export_block_reasons)
            + "</span>"
        )

    st.markdown(
        f"<div class='pf-banner {css_cls}'>{headline}{detail_html}</div>",
        unsafe_allow_html=True,
    )


def render_six_layer_cards(six_layers: List[Dict[str, Any]]) -> None:
    """Render the six-layer architecture cards."""
    layer_cols = st.columns(6)
    for idx, layer_info in enumerate(six_layers):
        with layer_cols[idx]:
            st.markdown(
                f"""
                <div class="pf-layer-card">
                    <div class="pf-layer-title">{layer_info['layer']}</div>
                    <div class="pf-layer-badge">{layer_info['status']}</div>
                    <div class="pf-layer-desc">{layer_info['summary']}</div>
                    <div class="pf-layer-metric">{layer_info['metrics']}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
