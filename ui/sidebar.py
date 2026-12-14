"""Sidebar UI component for PreFlight (Kill Switch, optional LLM settings, schema reference)."""

from __future__ import annotations

import os

import streamlit as st

from config.settings import (
    CORRUPTION_THRESHOLD_PCT,
    DEFAULT_INPUT_COST_PER_1M,
    DEFAULT_OUTPUT_COST_PER_1M,
    MAX_AMOUNT,
    MAX_FILE_SIZE_BYTES,
)


def get_secret_or_env_api_key() -> str:
    """Safely read optional API key from st.secrets or environment without crashing."""
    try:
        if hasattr(st, "secrets") and "OPENAI_API_KEY" in st.secrets:
            return str(st.secrets["OPENAI_API_KEY"])
    except Exception:
        pass
    return os.environ.get("OPENAI_API_KEY", "")


def render_sidebar() -> None:
    """Render the sidebar controls and schema/guard reference."""
    with st.sidebar:
        st.markdown("### 🛑 Execution Kill Switch")
        kill_switch = st.toggle(
            "Auto-Clean & Export Enabled",
            value=True,
            key="pf_kill_switch",
            help=(
                "When OFF, PreFlight enters Read-Only Audit Mode: source data is never "
                "modified, automatic approvals stop, and downloads are disabled."
            ),
        )
        if not kill_switch:
            st.warning(
                "**Read-Only Audit Mode Active**: Issues and suggested corrections are shown, "
                "but source data is untouched and all exports are disabled."
            )

        st.divider()
        st.markdown("### 🧠 Optional Smart Header Mapper")
        st.caption(
            "Optional API key (OpenAI-compatible). Only column headers and target schema names "
            "are sent if a key is supplied; customer rows never leave Python."
        )
        default_env_key = get_secret_or_env_api_key()
        st.text_input(
            "LLM API Key (Optional)",
            value="",
            type="password",
            key="pf_sidebar_api_key",
            placeholder="Uses env/secrets if set, else fuzzy matching",
        )
        if default_env_key and not st.session_state.get("pf_sidebar_api_key"):
            st.caption("Detected API key in environment / Streamlit secrets.")

        with st.expander("Estimated LLM Cost Assumptions", expanded=False):
            st.caption(
                "Note: Cost figures are **estimated / simulated** assumptions for observability, "
                "not actual billing charges. Deterministic Python rules and fuzzy matching cost $0.00."
            )
            st.number_input(
                "Input rate ($ / 1M tokens)",
                min_value=0.0,
                value=DEFAULT_INPUT_COST_PER_1M,
                step=0.05,
                key="pf_input_cost_rate",
            )
            st.number_input(
                "Output rate ($ / 1M tokens)",
                min_value=0.0,
                value=DEFAULT_OUTPUT_COST_PER_1M,
                step=0.05,
                key="pf_output_cost_rate",
            )

        st.divider()
        st.markdown("### 📐 Target Schema & Guards")
        st.markdown(
            f"""
            - **order_id**: Required, unique, non-null
            - **order_date**: `YYYY-MM-DD` (unambiguous)
            - **customer_name**: Required, trimmed
            - **category**: `Electronics`, `Clothing`, `Food`, `Office`
            - **amount**: Numeric, `> 0` and `<= {MAX_AMOUNT:,.0f}`
            - **Guard 1**: Stop if `> {CORRUPTION_THRESHOLD_PCT:.0f}%` rows have errors
            - **Guard 2**: Never invent keys/amounts
            - **Guard 3**: Sanitize formula/prompt injection
            - **Max Upload Size**: `{MAX_FILE_SIZE_BYTES // (1024 * 1024)} MB`
            """
        )
