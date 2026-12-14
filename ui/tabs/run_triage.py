"""Tab 1: Run & Triage UI rendering."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from services.pipeline_service import PreFlightResult
from services.sample_data_service import get_demo_datasets
from ui.components import (
    execute_and_store_run,
    load_data_into_session,
    render_six_layer_cards,
)


def render_run_triage_tab() -> None:
    """Render Tab 1 (Data upload/presets, preview, triage metrics, mapping, guards, six layers)."""
    demo_datasets = get_demo_datasets()
    src_col1, src_col2 = st.columns([1.15, 1.0], gap="large")

    with src_col1:
        st.subheader("Data Input: Upload or Demonstration Preset")
        source_mode = st.radio(
            "Input Source",
            options=["Demonstration Preset", "Upload CSV / XLSX File"],
            horizontal=True,
            key="pf_input_mode_radio",
        )

        if source_mode == "Demonstration Preset":
            preset_keys = list(demo_datasets.keys())
            selected_key = st.selectbox(
                "Choose Demonstration Dataset",
                options=preset_keys,
                format_func=lambda k: demo_datasets[k]["name"],
                key="pf_preset_selectbox",
            )
            pinfo = demo_datasets[selected_key]
            st.info(
                f"**Purpose:** {pinfo['purpose']}\n\n**Expected Outcome:** {pinfo['expected']}"
            )
            load_data_into_session(
                pinfo["csv_text"].encode("utf-8"),
                pinfo["filename"],
                trigger_label="Demonstration Preset",
                preset_key=pinfo["key"],
                preset_name=pinfo["name"],
            )
        else:
            uploaded = st.file_uploader(
                "Upload Transaction File (.csv or .xlsx)",
                type=["csv", "xlsx"],
                key="pf_file_uploader",
            )
            if uploaded is not None:
                load_data_into_session(
                    uploaded.getvalue(),
                    uploaded.name,
                    trigger_label="Uploaded File",
                    preset_key=None,
                    preset_name=None,
                )
            else:
                st.caption("Upload a CSV or XLSX file above to ingest and validate it.")

        if st.button("▶ Run Validation Gate", type="primary", width="stretch"):
            if st.session_state.get("pf_raw_df") is not None:
                execute_and_store_run(new_exec_id=True)
                st.rerun()

    with src_col2:
        st.subheader("Ingested File Summary & Raw Preview")
        meta = st.session_state.get("pf_source_meta", {})
        raw_df = st.session_state.get("pf_raw_df")
        if meta:
            m1, m2, m3 = st.columns(3)
            m1.metric("Selected File", meta.get("filename", "—"))
            m2.metric("Detected Rows", raw_df.shape[0] if raw_df is not None else 0)
            m3.metric("Detected Columns", raw_df.shape[1] if raw_df is not None else 0)
        if raw_df is not None:
            st.dataframe(raw_df.head(50), width="stretch", height=250)
        elif st.session_state.get("pf_load_error"):
            st.error(st.session_state["pf_load_error"])

    res: PreFlightResult | None = st.session_state.get("pf_last_result")
    if res is None:
        return

    st.divider()
    st.subheader("Triage Metrics")
    k1, k2, k3, k4, k5, k6 = st.columns(6)
    k1.metric("Total Rows", res.total_rows)
    k2.metric("Auto-Fixed", res.auto_fixed_count)
    k3.metric("Flagged for Human", res.flagged_human_count)
    k4.metric("Blocked / Rejected", res.rejected_count)
    k5.metric("Error %", f"{res.error_pct:.1f}%")
    k6.metric("Execution Status", res.status_banner)

    st.divider()
    map_col, guard_col = st.columns([1.25, 1.0], gap="large")

    with map_col:
        st.subheader("Decide Layer: Schema & Header Mapper")
        st.caption(
            f"Active mapping method: **{res.mapping_meta.get('mapping_method_summary')}** "
            "(Heuristic similarity scores are distinct from optional LLM confidence scores.)"
        )
        map_df = pd.DataFrame(
            [
                {
                    "Original Header": m["raw_header"],
                    "Suggested Target": m["target_col"] or "— Unmapped —",
                    "Mapping Method": m["method"],
                    "Score Source": m["score_source"],
                    "Confidence": f"{m['confidence']:.2f}",
                    "Mapping Status": m["status"],
                }
                for m in res.mappings
            ]
        )
        st.dataframe(map_df, width="stretch", hide_index=True)

    with guard_col:
        st.subheader("Guard Layer: Safety Checks")
        guard_df = pd.DataFrame(res.guard_statuses)
        st.dataframe(guard_df, width="stretch", hide_index=True)

    st.divider()
    st.subheader("Six-Layer Execution Architecture")
    render_six_layer_cards(res.six_layers)

    with st.expander("Decision Matrix (Rule vs. Model vs. Human)", expanded=False):
        counts = res.decision_summary.get("counts", {})
        dc1, dc2, dc3 = st.columns(3)
        dc1.metric("RULE Decisions", counts.get("RULE", 0))
        dc2.metric("MODEL Decisions", counts.get("MODEL", 0))
        dc3.metric("HUMAN Decisions", counts.get("HUMAN", 0))
        matrix = res.decision_summary.get("matrix", [])
        if matrix:
            st.dataframe(pd.DataFrame(matrix), width="stretch", hide_index=True)

    with st.expander("Chronological Execution Trace (Dynamically Generated)", expanded=True):
        for step_num, event in enumerate(res.execution_trace, start=1):
            st.markdown(f"{step_num}. {event}")
