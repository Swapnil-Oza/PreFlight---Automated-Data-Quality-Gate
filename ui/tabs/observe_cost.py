"""Tab 4: Observe & Cost Log UI rendering."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from config.settings import STATUS_BLOCKED, STATUS_READY, STATUS_REVIEW
from core.audit_logger import filter_audit_log
from services.pipeline_service import PreFlightResult


def render_observe_cost_tab() -> None:
    """Render Tab 4 (Current run metrics, session-wide metrics, filtered execution history)."""
    st.info(
        "**Observability Scope:** Audit history is stored in Streamlit session state for your "
        "active browser session and is not permanent enterprise storage. All LLM cost figures "
        "are estimated/simulated from configurable assumptions; deterministic Python validation "
        "and fuzzy matching cost $0.00 in model/API fees."
    )

    res: PreFlightResult | None = st.session_state.get("pf_last_result")
    st.subheader("Current Run Metrics")
    if res is not None:
        cr1, cr2, cr3, cr4, cr5 = st.columns(5)
        cr1.metric("Current Exec ID", res.execution_id)
        cr2.metric("Current Rows", res.total_rows)
        cr3.metric("Current Rejected/Excl.", res.rejected_count)
        cr4.metric("Est. LLM Cost", f"${res.estimated_llm_cost:.6f}")
        cr5.metric("Rule Engine Cost", f"${res.rule_execution_cost:.2f}")
    else:
        st.caption("No active run loaded.")

    st.divider()
    st.subheader("Session-Wide Summary Metrics")
    audit_log = st.session_state.get("pf_audit_log", [])
    total_execs = len(audit_log)
    total_rows_proc = sum(int(e["Total Rows"]) for e in audit_log)
    total_rows_rej = sum(int(e["Rejected/Excluded Rows"]) for e in audit_log)
    total_llm_cost = sum(float(e["Est. LLM Cost ($)"]) for e in audit_log)

    sw1, sw2, sw3, sw4 = st.columns(4)
    sw1.metric("Total Executions", total_execs)
    sw2.metric("Total Rows Processed", total_rows_proc)
    sw3.metric("Total Rows Rejected", total_rows_rej)
    sw4.metric("Total Est. LLM Cost", f"${total_llm_cost:.6f}")

    st.divider()
    st.subheader("Execution History")
    filter_status = st.selectbox(
        "Filter by Final Execution Status",
        options=["ALL", STATUS_READY, STATUS_REVIEW, STATUS_BLOCKED],
        key="pf_audit_status_filter",
    )
    filtered_log = filter_audit_log(audit_log, filter_status)
    if filtered_log:
        st.dataframe(pd.DataFrame(filtered_log), width="stretch", hide_index=True)
    else:
        st.caption("No executions match the selected filter.")
