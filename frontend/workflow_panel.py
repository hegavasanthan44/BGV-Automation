"""Add the case-level LangGraph controls to the existing recruiter review screen."""
from field_panel import render_field_report
from visual_panel import visual_available, visual_warning
from ocr_panel import render_workflow_ocr
from staff_auth import staff_request
import requests
import streamlit as st
import pandas as pd
from api_client import error_message

API = "http://127.0.0.1:8000"

def api(method, path, **kwargs):
    response = staff_request(method, API + path, timeout=600, **kwargs)
    response.raise_for_status()
    return response.json()

def render_workflow_panel(case_id, docs, review_info=None):
    info=review_info or {}
    pilot=info.get("original_pilot",False)
    cap=info.get("gemini_limit",3)
    with st.expander("LangGraph case workflow", expanded=True):
        st.caption("Refresh saved comparisons or select documents for a new Gemini analysis.")
        try:
            history = api("GET", f"/workflow/cases/{case_id}/runs")["runs"]
        except requests.RequestException as error:
            st.error(error_message(error))
            return

        confirmed = st.checkbox("I am authorized to review this document-analysis pilot." if pilot else "This case contains only fictional test documents.", key=f"graph_confirm_{case_id}")
        names = {d["document_id"]: f"{d['document_type']} — {d['filename']}" for d in docs}
        modes=["Use saved analyses (no new API calls)"]
        if visual_available(info):
            modes.append("Gemini Multimodal Analysis")
        mode=st.radio("Workflow analysis method",modes,key=f"graph_mode_{case_id}")
        visual_mode=mode=="Gemini Multimodal Analysis"
        cloud=mode=="Gemini Multimodal Analysis"
        force_fresh=False
        st.caption("Selected documents are reanalyzed; unselected documents keep their saved results. Saved Gemini comparisons can refresh without sending files again.")
        selected = st.multiselect(f"Select up to {cap} documents for Gemini",
            list(names) if cloud else [], format_func=lambda i:names[i],
            key=f"graph_docs_212_{case_id}_{mode}", disabled=not cloud)
        visual_confirmed=False
        if visual_mode:
            st.info(visual_warning(pilot))
            visual_confirmed=st.checkbox("I explicitly authorize raw bytes of the selected files under this mode.",
                                        key=f"graph_visual_confirm_{case_id}")
        if len(selected) > cap:
            st.warning(f"Choose no more than {cap} documents.")
        if st.button("Run LangGraph Workflow", type="primary", use_container_width=True,
                     disabled=not confirmed or len(selected) > cap or (cloud and not selected) or (visual_mode and not visual_confirmed), key=f"graph_run_{case_id}"):
            try:
                with st.spinner("LangGraph is processing the case. Please wait..."):
                    api("POST", f"/workflow/cases/{case_id}/run",
                        json={"synthetic_only": not pilot, "original_pilot":pilot, "gemini_document_ids": selected if cloud else [],
                              "analysis_engine":"visual" if visual_mode else "local",
                              "force_fresh":force_fresh,"visual_confirmed":visual_confirmed})
                st.session_state["workflow_success"] = case_id
                st.rerun()
            except requests.RequestException as error:
                st.error(error_message(error))
                st.caption("A timeout does not prove the server stopped; refresh before retrying.")
        if st.session_state.get("workflow_success") == case_id:
            st.success("Workflow completed and report saved to PostgreSQL.")
            st.session_state.pop("workflow_success", None)
        if not history:
            st.info("No saved workflow report. Run the workflow to generate one.")
            return

        latest = history[0]
        st.markdown("**Latest workflow report**")
        st.caption("Saved at " + str(latest["created_at"]) + " · Run ID: " + latest["run_id"])
        r = latest["report"]
        render_field_report(st,r)
        render_workflow_ocr(st, r)
        metrics = st.columns(4)
        metrics[0].metric("Saved analysis records", f"{r['analyzed_documents']}/{r['total_documents']}")
        metrics[1].metric("Existing reviews reused", r["reused_analyses"])
        metrics[2].metric("Documents with differences", r["difference_count"])
        metrics[3].metric("Missing mandatory labels", len(r["missing_mandatory"]))
        if "category_exception_count" in r:
            a,b,c,d=st.columns(4)
            a.metric("Category matches",r["category_match_count"])
            b.metric("Category mismatches",r["category_mismatch_count"])
            c.metric("Unknown categories",r["category_unknown_count"])
            d.metric("Category exceptions",r["category_exception_count"])
        else:
            st.info("Historical workflow report. Use saved-analysis mode to refresh the current category report.")
        if "gemini_completed_documents" in r:
            st.info(f"Direct Gemini completed: {r['gemini_completed_documents']}/{r['total_documents']} · Unavailable: {r.get('unavailable_documents',0)}. Saved records include unsuccessful attempts.")
        st.write(f"New analyses: {r['new_analyses']} · Gemini used on {r['gemini_used']} of {r['gemini_requested']} requested documents.")
        for step in r["steps"]:
            st.write("✓ " + step)
        if r["missing_mandatory"]:
            st.warning("Missing mandatory categories: " + ", ".join(r["missing_mandatory"]))
        else:
            st.info("All mandatory categories have an uploaded label. Authenticity and applicability still require human review.")
        if r["conditional_for_human_review"]:
            st.caption("Conditional requirements remain for human review: " + ", ".join(r["conditional_for_human_review"]))
        rows = []
        for d in r["documents"]:
            rows.append({"Document": d["declared_type"], "Suggested": d["suggested_type"],
              "Provider": d["provider"], "Source": d["source"],
              "Category": ("Unknown — inspect" if not d.get("suggested_type") or d["suggested_type"]=="Unknown" else "Mismatch" if d["label_differs"] else "Match — category only"),
              "Differences": ", ".join((["Category"] if d["label_differs"] else []) + d["differing_fields"]) or "None reported",
              "Not comparable": ", ".join(d["not_comparable"]) or "None reported",
              "Manual inspection": "Required" if d["needs_inspection"] else "Review original"})
        if rows:
            st.table(pd.DataFrame(rows))
        st.info(r["next_action"] + ". No official verification decision has been made.")
        if len(history) > 1:
            st.caption(f"{len(history)} most recent workflow runs stored; run history is not a clearance record.")
# PHASE11_INTEGRATION
# PHASE11_1_INTEGRATION
# PHASE14_INTEGRATION
# PHASE15_INTEGRATION
# PHASE19_INTEGRATION
