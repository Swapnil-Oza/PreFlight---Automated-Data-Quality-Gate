"""
PreFlight – Automated Before-Code-Runs Data Quality Gate
========================================================
Streamlit Community Cloud entrypoint. Coordinates UI initialization,
session state, sidebar controls, and the four application tabs while delegating
all business, validation, cleaning, security, and export logic to dedicated
services, core modules, and guards.

Run locally:
    streamlit run app.py
"""

from __future__ import annotations

import streamlit as st

from config.settings import STATUS_BLOCKED
from services.sample_data_service import get_demo_dataset
from ui.components import (
    execute_and_store_run,
    init_session_state,
    load_data_into_session,
    render_header,
    render_status_banner,
)
from ui.sidebar import render_sidebar
from ui.styles import inject_custom_css
from ui.tabs.clean_output import render_clean_output_tab
from ui.tabs.human_review import render_human_review_tab
from ui.tabs.observe_cost import render_observe_cost_tab
from ui.tabs.run_triage import render_run_triage_tab


def main() -> None:
    """Initialize and render the PreFlight Streamlit application."""
    st.set_page_config(
        page_title="PreFlight – Automated Data Quality Gate",
        page_icon="🛡️",
        layout="wide",
    )
    init_session_state()
    inject_custom_css()
    render_sidebar()
    render_header()

    # Load Dataset 1 on initial session visit
    if st.session_state.get("pf_loaded_sig") is None:
        p1 = get_demo_dataset("preset_1")
        load_data_into_session(
            p1["csv_text"].encode("utf-8"),
            p1["filename"],
            trigger_label="Demonstration Preset",
            preset_key=p1["key"],
            preset_name=p1["name"],
        )

    res = st.session_state.get("pf_last_result")
    if res is not None and res.kill_switch_on != bool(
        st.session_state.get("pf_kill_switch", True)
    ):
        res = execute_and_store_run(new_exec_id=False)

    if st.session_state.get("pf_load_error"):
        st.markdown(
            f"<div class='pf-banner pf-banner-blocked'>{STATUS_BLOCKED} — {st.session_state['pf_load_error']}</div>",
            unsafe_allow_html=True,
        )
    elif res is not None:
        render_status_banner(res)

    tab1, tab2, tab3, tab4 = st.tabs(
        [
            "1. Run & Triage",
            "2. Human Review Queue",
            "3. Clean Output & Diff",
            "4. Observe & Cost Log",
        ]
    )

    with tab1:
        render_run_triage_tab()
    with tab2:
        render_human_review_tab()
    with tab3:
        render_clean_output_tab()
    with tab4:
        render_observe_cost_tab()


if __name__ == "__main__":
    main()
