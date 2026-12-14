"""Tab 3: Clean Output & Diff UI rendering."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from core.export_manager import dataframe_to_safe_csv_bytes
from services.pipeline_service import PreFlightResult


def render_clean_output_tab() -> None:
    """Render Tab 3 (Final counts, downloads gated by export_eligible, previews, diffs)."""
    res: PreFlightResult | None = st.session_state.get("pf_last_result")
    if res is None:
        st.info("Load a valid dataset in Tab 1 to inspect outputs and diffs.")
        return

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Clean Output Rows", res.clean_df.shape[0])
    c2.metric("Error Report Rows", res.error_report_df.shape[0])
    c3.metric("Auto-Corrected Rows", res.auto_fixed_count)
    c4.metric("Export Authorized", "YES" if res.export_eligible else "NO (BLOCKED)")

    if not res.export_eligible:
        st.warning(
            "Downloads are disabled until export eligibility passes: "
            + "; ".join(res.export_block_reasons)
        )

    dl1, dl2 = st.columns(2)
    clean_csv_bytes = dataframe_to_safe_csv_bytes(res.clean_df)
    err_csv_bytes = dataframe_to_safe_csv_bytes(res.error_report_df)

    dl1.download_button(
        label="⬇️ Download Clean CSV (preflight_clean_output.csv)",
        data=clean_csv_bytes,
        file_name="preflight_clean_output.csv",
        mime="text/csv",
        disabled=not res.export_eligible,
        width="stretch",
        type="primary",
    )
    dl2.download_button(
        label="⬇️ Download Error Report CSV (preflight_error_report.csv)",
        data=err_csv_bytes,
        file_name="preflight_error_report.csv",
        mime="text/csv",
        disabled=not res.export_eligible,
        width="stretch",
    )

    st.divider()
    p1, p2 = st.columns(2, gap="large")
    with p1:
        st.subheader("Clean Output Preview")
        st.dataframe(res.clean_df, width="stretch", hide_index=True, height=280)
    with p2:
        st.subheader("Rejected / Error Report Preview")
        st.dataframe(res.error_report_df, width="stretch", hide_index=True, height=280)

    st.divider()
    st.subheader("Before-and-After Comparison & Applied Corrections")
    if res.diff_rows:
        st.dataframe(pd.DataFrame(res.diff_rows), width="stretch", hide_index=True)
    else:
        st.caption("All records matched the target schema with no modifications required.")
