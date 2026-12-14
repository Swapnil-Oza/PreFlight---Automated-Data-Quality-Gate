"""Tab 2: Human Review Queue UI rendering."""

from __future__ import annotations

import datetime
from typing import Set

import pandas as pd
import streamlit as st

from config.settings import ALLOWED_CATEGORIES, CORRUPTION_THRESHOLD_PCT, REQUIRED_COLUMNS
from core.review_manager import get_pending_review_records, record_reviewer_action
from core.schema import safe_str
from core.validator import validate_edited_record
from services.pipeline_service import PreFlightResult
from ui.components import execute_and_store_run


def _collect_other_active_order_ids(res: PreFlightResult, exclude_uid: str) -> Set[str]:
    return {
        safe_str(o["working_values"].get("order_id")).strip()
        for o in res.row_records
        if o["row_uid"] != exclude_uid
        and not o["auto_dedup"]
        and o["final_status"] != "EXCLUDED_BY_HUMAN"
        and safe_str(o["working_values"].get("order_id")).strip()
    }


def render_human_review_tab() -> None:
    """Render Tab 2 (Header mapping confirmations, flagged records, reviewer history)."""
    res: PreFlightResult | None = st.session_state.get("pf_last_result")
    if res is None:
        st.info("Load a valid dataset in Tab 1 to review flagged items.")
        return

    st.subheader("Pending Header Mapping Confirmations")
    pending_maps = [m for m in res.mappings if m["needs_confirmation"] or m["conflict"]]
    if pending_maps:
        st.warning(
            f"{len(pending_maps)} column mapping(s) have low confidence (<0.90) or target conflicts. "
            "Confirm or reassign mappings below before export can be authorized."
        )

    with st.expander(
        "Confirm or Override Column Header Mappings",
        expanded=bool(pending_maps or not res.schema_valid),
    ):
        target_choices = ["— Unmapped —"] + REQUIRED_COLUMNS
        for m in res.mappings:
            mc1, mc2, mc3 = st.columns([1.2, 1.2, 0.8])
            mc1.markdown(
                f"**`{m['raw_header']}`**  \n"
                f"<span style='font-size:0.82rem;color:#475569'>{m['rationale']}</span>",
                unsafe_allow_html=True,
            )
            cur_target = (
                m["target_col"]
                if m["target_col"] in REQUIRED_COLUMNS
                else "— Unmapped —"
            )
            chosen = mc2.selectbox(
                f"Target for {m['raw_header']}",
                options=target_choices,
                index=target_choices.index(cur_target),
                key=f"map_sel_{res.execution_id}_{m['raw_header']}",
                label_visibility="collapsed",
            )
            if mc3.button(
                "Confirm Mapping",
                key=f"map_btn_{res.execution_id}_{m['raw_header']}",
                width="stretch",
            ):
                overrides = dict(st.session_state.get("pf_manual_overrides", {}))
                overrides[m["raw_header"]] = None if chosen == "— Unmapped —" else chosen
                st.session_state["pf_manual_overrides"] = overrides
                execute_and_store_run(new_exec_id=False)
                st.rerun()

    st.divider()
    st.subheader("Record-Level Human Review Queue")

    if res.guard_1_triggered:
        st.error(
            f"Guard 1 (Corruption Stop) blocked this dataset because {res.error_pct:.1f}% of rows "
            f"have errors (exceeds {CORRUPTION_THRESHOLD_PCT:.0f}%). Clean export cannot be unlocked."
        )

    flagged_records = get_pending_review_records(res.row_records)
    if not flagged_records:
        st.success("No records require human review in this dataset.")
    else:
        if not res.kill_switch_on:
            st.warning(
                "Kill Switch is OFF (Read-Only Audit Mode). Reviewer edits/approvals are disabled."
            )

        for rec in flagged_records:
            uid = rec["row_uid"]
            orig = rec["orig_values"]
            prop = rec["proposed_values"]
            work = rec["working_values"]
            issue_text = " | ".join(
                f"[{i['code']}] {i['desc']}" for i in rec["issues"]
            )
            rec_action = (
                "Exclude or fix invalid/ambiguous values before approving."
                if rec["issues"]
                else "Reviewed"
            )

            box_label = (
                f"{uid} (Row #{rec['orig_row_num']}) — "
                f"Order ID: {orig.get('order_id') or '<missing>'} | "
                f"Customer: {safe_str(orig.get('customer_name')) or '<missing>'} | "
                f"Status: {rec['final_status']}"
            )
            with st.expander(
                box_label,
                expanded=rec["final_status"] in ("NEEDS_REVIEW", "REJECTED"),
            ):
                info_c1, info_c2 = st.columns(2)
                with info_c1:
                    st.markdown("**Original Uploaded Values**")
                    st.json({k: safe_str(v) for k, v in orig.items()})
                with info_c2:
                    st.markdown("**Proposed / Sanitized Working Values**")
                    st.json({k: safe_str(v) for k, v in work.items()})

                st.markdown(f"**Detected Issue(s):** {issue_text or 'None'}")
                st.markdown(f"**Recommended Action:** {rec_action}")
                st.markdown(f"**Current Review Status:** `{rec['final_status']}`")

                fb = st.session_state.get("pf_ui_feedback", {}).get(uid)
                if fb:
                    st.error(fb)
                elif (
                    rec.get("reviewer_decision")
                    and rec["reviewer_decision"].get("validation_rejected")
                ):
                    st.error(
                        "Approval blocked by deterministic validator: "
                        + "; ".join(rec["reviewer_decision"].get("rejection_reasons", []))
                    )

                btn_c1, btn_c2 = st.columns(2)
                disabled_controls = not res.kill_switch_on

                if btn_c1.button(
                    "✅ Approve Current Values",
                    key=f"approve_{res.execution_id}_{uid}",
                    disabled=disabled_controls,
                    width="stretch",
                ):
                    other_oids = _collect_other_active_order_ids(res, uid)
                    ok, _, errs = validate_edited_record(prop, other_oids)
                    if not ok:
                        st.session_state["pf_ui_feedback"][uid] = (
                            "Cannot approve as-is — mandatory rules still fail: "
                            + "; ".join(errs)
                        )
                    else:
                        st.session_state["pf_ui_feedback"].pop(uid, None)
                        dec = {
                            "action": "APPROVE",
                            "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                            "note": "Approved proposed/sanitized values",
                        }
                        st.session_state["pf_review_decisions"][uid] = dec
                        record_reviewer_action(
                            st.session_state["pf_decision_history"],
                            res.execution_id,
                            uid,
                            safe_str(prop.get("order_id")),
                            "APPROVE",
                            dec["note"],
                        )
                        execute_and_store_run(new_exec_id=False)
                    st.rerun()

                if btn_c2.button(
                    "🚫 Exclude Record",
                    key=f"exclude_{res.execution_id}_{uid}",
                    disabled=disabled_controls,
                    width="stretch",
                ):
                    st.session_state["pf_ui_feedback"].pop(uid, None)
                    dec = {
                        "action": "EXCLUDE",
                        "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        "note": "Excluded by human reviewer (logged in error report)",
                    }
                    st.session_state["pf_review_decisions"][uid] = dec
                    record_reviewer_action(
                        st.session_state["pf_decision_history"],
                        res.execution_id,
                        uid,
                        safe_str(orig.get("order_id")),
                        "EXCLUDE",
                        dec["note"],
                    )
                    execute_and_store_run(new_exec_id=False)
                    st.rerun()

                with st.form(key=f"edit_form_{res.execution_id}_{uid}"):
                    st.markdown("**Edit & Approve**")
                    ec1, ec2, ec3, ec4, ec5 = st.columns(5)
                    ed_oid = ec1.text_input("order_id", value=safe_str(work.get("order_id")))
                    ed_date = ec2.text_input(
                        "order_date (YYYY-MM-DD)", value=safe_str(work.get("order_date"))
                    )
                    ed_name = ec3.text_input(
                        "customer_name", value=safe_str(work.get("customer_name"))
                    )
                    cur_cat = safe_str(work.get("category"))
                    cat_opts = (
                        ALLOWED_CATEGORIES
                        if cur_cat in ALLOWED_CATEGORIES
                        else [cur_cat] + ALLOWED_CATEGORIES
                    )
                    ed_cat = ec4.selectbox(
                        "category",
                        options=cat_opts,
                        index=cat_opts.index(cur_cat) if cur_cat in cat_opts else 0,
                    )
                    ed_amt = ec5.text_input("amount", value=safe_str(work.get("amount")))

                    submitted = st.form_submit_button(
                        "✏️ Save Edit & Approve", disabled=disabled_controls
                    )
                    if submitted:
                        edited_payload = {
                            "order_id": ed_oid,
                            "order_date": ed_date,
                            "customer_name": ed_name,
                            "category": ed_cat,
                            "amount": ed_amt,
                        }
                        other_oids = _collect_other_active_order_ids(res, uid)
                        ok, norm_vals, errs = validate_edited_record(
                            edited_payload, other_oids
                        )
                        if not ok:
                            st.session_state["pf_ui_feedback"][uid] = (
                                "Edit rejected by validation rules: " + "; ".join(errs)
                            )
                        else:
                            st.session_state["pf_ui_feedback"].pop(uid, None)
                            dec = {
                                "action": "EDIT_APPROVE",
                                "edited_values": norm_vals,
                                "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                                "note": f"Edited & approved by reviewer ({norm_vals['order_id']})",
                            }
                            st.session_state["pf_review_decisions"][uid] = dec
                            record_reviewer_action(
                                st.session_state["pf_decision_history"],
                                res.execution_id,
                                uid,
                                norm_vals["order_id"],
                                "EDIT_APPROVE",
                                dec["note"],
                            )
                            execute_and_store_run(new_exec_id=False)
                        st.rerun()

    st.divider()
    st.subheader("Reviewer Decision History (Session)")
    hist = st.session_state.get("pf_decision_history", [])
    if hist:
        st.dataframe(pd.DataFrame(hist), width="stretch", hide_index=True)
    else:
        st.caption("No human reviewer decisions recorded yet in this session.")
