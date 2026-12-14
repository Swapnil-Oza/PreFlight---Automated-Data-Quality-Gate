"""Custom enterprise dashboard styling for PreFlight."""

from __future__ import annotations

import streamlit as st


def inject_custom_css() -> None:
    """Inject clean light-theme enterprise dashboard CSS."""
    st.markdown(
        """
        <style>
        .stApp {
            background-color: #f7f9fc;
            color: #0f172a;
        }
        .pf-header-box {
            background: linear-gradient(135deg, #0f2744 0%, #1d3f6e 100%);
            color: #ffffff;
            padding: 1.25rem 1.5rem;
            border-radius: 10px;
            margin-bottom: 1rem;
            border-left: 6px solid #3b82f6;
        }
        .pf-title {
            font-size: 1.85rem;
            font-weight: 700;
            margin: 0;
            letter-spacing: -0.02em;
        }
        .pf-subtitle {
            font-size: 0.98rem;
            color: #cbd5e1;
            margin-top: 0.25rem;
        }
        .pf-banner {
            padding: 0.9rem 1.2rem;
            border-radius: 8px;
            font-weight: 600;
            margin-bottom: 1rem;
            border: 1px solid transparent;
        }
        .pf-banner-ready {
            background-color: #ecfdf5;
            color: #065f46;
            border-color: #a7f3d0;
        }
        .pf-banner-review {
            background-color: #fffbeb;
            color: #92400e;
            border-color: #fde68a;
        }
        .pf-banner-blocked {
            background-color: #fef2f2;
            color: #991b1b;
            border-color: #fecaca;
        }
        .pf-layer-card {
            background-color: #ffffff;
            border: 1px solid #e2e8f0;
            border-top: 3px solid #1d4ed8;
            border-radius: 8px;
            padding: 0.75rem 0.9rem;
            height: 100%;
        }
        .pf-layer-title {
            font-weight: 700;
            color: #0f2744;
            font-size: 0.95rem;
            margin-bottom: 0.25rem;
        }
        .pf-layer-badge {
            display: inline-block;
            font-size: 0.72rem;
            font-weight: 700;
            padding: 0.12rem 0.45rem;
            border-radius: 4px;
            background: #e0e7ff;
            color: #1e3a8a;
            margin-bottom: 0.35rem;
        }
        .pf-layer-desc {
            font-size: 0.83rem;
            color: #334155;
            margin-bottom: 0.35rem;
        }
        .pf-layer-metric {
            font-size: 0.76rem;
            color: #64748b;
            font-family: monospace;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
