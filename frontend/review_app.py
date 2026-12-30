"""Phase 3 reviewer UI. Replace frontend/review_app.py only."""
from ocr_panel import render_document_ocr
from hr_comparison_panel import render_hr_comparison
from staff_auth import staff_request
from html import escape
import requests
import streamlit as st
from api_client import get_all_cases, error_message
from workflow_panel import render_workflow_panel
from visual_panel import render_visual, visual_available, visual_warning

st.set_page_config(page_title="BGV Document Review", page_icon="📄", layout="wide")

# PHASE9_STAFF_GATE
from staff_auth import require_staff
require_staff(("admin", "recruiter", "reviewer"))

st.markdown("""
<style>
.stApp { background: #F1F5F9; color: #172B4D; }
.block-container { max-width: 1560px; padding-top: 2.25rem; padding-bottom: 2rem; }
[data-testid="stHeader"] { background: #F1F5F9; }
h1,h2,h3,h4,[data-testid="stWidgetLabel"] p {
    color: #172B4D !important;
}
[data-testid="stWidgetLabel"] p { font-weight: 600; }
[data-baseweb="select"] > div {
    background: #FFFFFF !important; color: #172B4D !important;
    border: 1px solid #94A3B8 !important; border-radius: 8px !important;
}
[data-baseweb="select"] span, [data-baseweb="select"] input,
[role="option"], [data-testid="stRadio"] label p,
[data-testid="stCheckbox"] label p { color: #172B4D !important; }
[role="listbox"],[role="option"] { background: #FFFFFF !important; }
[role="option"]:hover,[role="option"][aria-selected="true"] { background: #DBEAFE !important; }
[data-testid="stButton"] button {
    border-radius: 8px; min-height: 43px; font-weight: 600;
}
[data-testid="stButton"] button[kind="primary"] { background:#2563EB; color:#FFFFFF; }
[data-testid="stButton"] button[kind="secondary"] {
    background:#FFFFFF; color:#172B4D; border:1px solid #94A3B8;
}
[data-testid="stButton"] button:disabled { opacity: .55; }
.bgv-header { background:#172B4D; color:#FFFFFF; border-radius:14px;
    padding:24px 28px; margin-bottom:10px; }
.bgv-header h1 { color:#FFFFFF !important; font-size:30px; line-height:1.2;
    margin:0 0 6px; padding:0; }
.bgv-header p { color:#D5E3F6; margin:0; font-size:15px; }
.bgv-kpi { background:#FFFFFF; border:1px solid #CBD5E1;
    border-left:5px solid #2563EB; border-radius:12px; padding:16px 20px;
    min-height:110px; margin-bottom:6px; }
.bgv-kpi .kpi-title { color:#475569; font-size:14px; font-weight:600; }
.bgv-kpi .kpi-number { color:#172B4D; font-weight:750; font-size:34px; line-height:1.4; }
.bgv-kpi .kpi-note { color:#475569; font-size:12px; }
.bgv-card { background:#FFFFFF; border:1px solid #CBD5E1;
    border-radius:12px; padding:18px; color:#172B4D;
    margin:4px 0 12px; }
.bgv-card .section-title { color:#172B4D; font-weight:700; font-size:17px; margin:0 0 10px; }
.bgv-scroll { overflow-x:auto; max-height: 560px; overflow-y:auto; }
.bgv-table { border-collapse:collapse; width:100%; color:#172B4D;
    font-size:13px; table-layout:auto; }
.bgv-table th { text-align:left; background:#EAF0F8; font-size:12px;
    color:#334155; padding:10px 9px; border-bottom:1px solid #CBD5E1;
    position:sticky; top:0; z-index:1; }
.bgv-table td { background:#FFFFFF; padding:10px 9px; border-bottom:1px solid #E2E8F0;
    vertical-align:top; overflow-wrap:anywhere; }
.bgv-table tr:last-child td { border-bottom:0; }
.bgv-table tr.selected td { background:#EFF6FF; }
.bgv-table .doc-name { font-weight:650; }
.bgv-table .filename { color:#64748B; font-size:11px; margin-top:3px; }
.bgv-badge { display:inline-block; border-radius:20px; padding:4px 8px;
    font-weight:650; font-size:11px; white-space:normal; line-height:1.4; }
.bgv-badge.green { color:#166534; background:#DCFCE7; }
.bgv-badge.amber { color:#92400E; background:#FEF3C7; }
.bgv-badge.gray { color:#475569; background:#E2E8F0; }
.bgv-badge.blue { color:#1D4ED8; background:#DBEAFE; }
.bgv-detail { display:grid; grid-template-columns:1fr 1fr; gap:14px;
    margin:12px 0; }
.bgv-detail div { background:#F8FAFC; border:1px solid #E2E8F0; padding:10px 12px;
    border-radius:8px; min-width:0; overflow-wrap:anywhere; }
.bgv-detail small { display:block; color:#64748B; font-size:11px; margin-bottom:5px; }
.bgv-detail strong { color:#172B4D; font-size:13px; }
.bgv-card .muted { color:#64748B; font-size:12px; line-height:1.45; }
.bgv-progress { height:9px; background:#E2E8F0; border-radius:12px;
    overflow:hidden; margin:12px 0 5px; }
.bgv-progress span { height:100%; display:block; background:#2563EB; border-radius:12px; }
@media(max-width:700px) {
    .bgv-header {padding:18px 20px;}
    .bgv-header h1 {font-size:24px;}
    .bgv-detail {grid-template-columns:1fr;}
}
</style>
""", unsafe_allow_html=True)

URL = "http://127.0.0.1:8000"

def safe(value):
    return escape(str(value if value is not None and value != "" else "—"), quote=True)

def badge(text, color):
    return f'<span class="bgv-badge {color}">{safe(text)}</span>'

def has_difference(result):
    if not result:
        return False
    return (result.get("type_observation") == "Different label"
            or any(row.get("observation") == "Value differs"
                   for row in result.get("comparisons", [])))

def queue_status(result):
    if not result:
        return "Pending", "gray"
    if has_difference(result):
        return "Difference found", "amber"
    if result.get("analysis_status") == "completed" and result.get("provider") == "Gemini multimodal":
        if any(r.get("observation")=="Not comparable" for r in result.get("comparisons",[])) or result.get("suggested_type")=="Unknown":
            return "Gemini reviewed — inspect", "amber"
        return "Gemini reviewed", "blue"
    if result.get("analysis_status")=="unavailable":
        return "Analysis unavailable", "amber"
    if result.get("text_length", 0) == 0 or result.get("suggested_type") == "Unknown":
        return "Manual inspection", "amber"
    return "Analyzed", "blue"

def compare_status(value):
    if value == "Same text value":
        return "Same value", "green"
    if value == "Value differs":
        return "Differs", "amber"
    return "Not comparable", "gray"

def kpi(label, value, note, color="#2563EB"):
    st.markdown(f'<div class="bgv-kpi" style="border-left-color:{color}"><div class="kpi-title">{safe(label)}</div><div class="kpi-number">{safe(value)}</div><div class="kpi-note">{safe(note)}</div></div>', unsafe_allow_html=True)

def api(method, path, **kwargs):
    response = staff_request(method, URL + path, timeout=600, **kwargs)
    response.raise_for_status()
    return response.json()

st.markdown('<div class="bgv-header"><h1>BGV Document Review</h1><p>Recruiter Workspace · Document Extraction and Comparison · Test environment</p></div>', unsafe_allow_html=True)
st.caption("Document analysis only. Gemini visual analysis of supplied fictional samples or authorized original documents. Human inspection required.")

if st.session_state.pop("review_saved_notice", False):
    st.success("Analysis saved successfully. The document list has been refreshed.")

try:
    cases = get_all_cases()["cases"]
    eligible = [c for c in cases if c.get("overall_status") == "Awaiting AI Review"]
    if not eligible:
        st.info("No submitted cases awaiting review.")
        st.stop()
    case_map = {c["case_id"]: c for c in eligible}

    selection, refresh = st.columns([5, 1])
    cid = selection.selectbox(
        "Select submitted candidate", list(case_map),
        format_func=lambda key: f"{case_map[key]['candidate_name']} | {case_map[key]['bgv_type']} BGV | {key}",
        key="review_case"
    )
    with refresh:
        st.caption("Reload case data")
        if st.button("Refresh", use_container_width=True):
            st.rerun()

    review_info=api("GET", f"/review/cases/{cid}")
    docs=review_info["documents"]
    pilot=review_info.get("original_pilot",False)
    original_enabled=review_info.get("gemini_original_enabled",False)
    if not docs:
        st.info("No documents available for this case.")
        st.stop()
    render_workflow_panel(cid, docs, review_info)
    
    total = len(docs)
    analyzed = sum(
        bool((d["result"] or {}).get("analysis_status")=="completed"
             or ((d["result"] or {}).get("analysis_status") not in ("unavailable","completed")
                 and ((d["result"] or {}).get("text_length") or 0)>0))
        for d in docs)
    pending = total - analyzed
    differences = sum(has_difference(d["result"]) for d in docs)
    metric_cols = st.columns(4)
    with metric_cols[0]:
        kpi("Total documents", total, "Received from candidate")
    with metric_cols[1]:
        kpi("Analyzed", analyzed, "Completed document analyses", "#16A34A")
    with metric_cols[2]:
        kpi("Pending / unavailable", pending, "No completed analysis", "#64748B")
    with metric_cols[3]:
        kpi("With differences", differences, "Require human inspection", "#CA8A04")

    percentage = round(analyzed / total * 100)
    st.markdown(f'<div class="bgv-card"><strong>Analysis progress: {analyzed} of {total}</strong> <span style="float:right;font-weight:650;color:#1D4ED8">{percentage}%</span><div class="bgv-progress"><span style="width:{percentage}%"></span></div><div class="muted">Analysis progress does not indicate verification clearance.</div></div>', unsafe_allow_html=True)

    targets = {d["document_id"]: d for d in docs}
    queue_col, detail_col = st.columns([1.2, 1], gap="large")
    with queue_col:
        st.subheader("Document checklist")
        selected = st.selectbox(
            "Document to inspect", list(targets),
            format_func=lambda key: f"{targets[key]['document_type']} — {targets[key]['filename']}",
            key=f"review_document_{cid}"
        )
        rows = []
        for doc in docs:
            result = doc["result"]
            label, style = queue_status(result)
            extracted = (result or {}).get("suggested_type", "—")
            cls = ' class="selected"' if doc["document_id"] == selected else ""
            rows.append(f'<tr{cls}><td><div class="doc-name">{safe(doc["document_type"])}</div><div class="filename">{safe(doc["filename"])}</div></td><td>{safe(extracted)}</td><td>{badge(label, style)}</td></tr>')
        st.markdown('<div class="bgv-card"><div class="bgv-scroll"><table class="bgv-table"><thead><tr><th>Uploaded document</th><th>Suggested category</th><th>Analysis status</th></tr></thead><tbody>' + "".join(rows) + '</tbody></table></div></div>', unsafe_allow_html=True)

        st.subheader("Analysis controls")
        consent = st.checkbox("I am authorized to review this document-analysis pilot." if pilot else "I confirm this case contains only fictional test data and dummy documents.", key=f"review_synthetic_{cid}")
        mode = "Gemini Multimodal Analysis"
        st.caption("Automatic results are displayed when the worker finishes. Manual reanalysis is optional.")
        if pilot and not review_info.get("visual_original_enabled", False):
            st.info("Original-file Gemini analysis is not yet available. The following requirements must be met:")
            requirements=review_info.get("visual_requirements", {})
            labels={"case_authorized":"Case authorized for original documents",
                    "paid_deployment_confirmed":"Approved paid Gemini deployment",
                    "original_api_key_configured":"Original-document API key configured",
                    "gemini_model_configured":"Gemini model configured",
                    "gemini_enabled":"Gemini enabled",
                    "local_only_disabled":"Local-only mode disabled",
                    "whole_file_processing_enabled":"Whole-file processing enabled",
                    "candidate_text_consent":"Candidate text processing consent",
                    "candidate_whole_file_consent":"Candidate whole-file processing consent",
                    "automatic_original_configured":"Organization-authorized automatic Gemini processing",
                    "automatic_notice_recorded":"Automatic processing notice recorded at final submission"}
            for key,label in labels.items():
                st.caption(("Met: " if requirements.get(key) else "Required: ") + label)
            st.caption("For the automatic mode, the candidate only needs to submit using the current portal notice. For older finalized cases without notice or prior consent, obtain a new authorized submission; do not modify old consent records.")
        visual_mode=visual_available(review_info)
        visual_confirmed=False
        if visual_mode:
            st.info(visual_warning(pilot))
            visual_confirmed=st.checkbox(
                "I explicitly authorize sending this selected file's raw bytes under the displayed mode.",
                key=f"visual_confirm_{cid}_{selected}")
        elif not visual_available(review_info):
            st.caption("Visual mode unavailable: check Gemini key/model, automation flag, local-only mode or separate whole-file authorization.")
        run = st.button("Reanalyze selected with Gemini", type="primary", use_container_width=True,
                        disabled=not (consent and visual_mode and visual_confirmed))
        run_all = False
        st.caption("Manual reanalysis sends the selected original file again. To update comparisons from existing Gemini results without another request, use the workflow's saved-analysis mode.")

    with detail_col:
        st.subheader("Document observations")
        doc = targets[selected]
        result = doc["result"]

        if result:
            render_visual(st, result)
            render_document_ocr(st, result)
            render_hr_comparison(st, cid, selected, prefix="review")
            label, style = queue_status(result)
            values = [
                ("Declared category", result.get("declared_type")),
                ("Suggested category", result.get("suggested_type")),
                ("Extraction method", result.get("extraction_method")),
                ("Analysis provider", result.get("provider")),
                ("Label observation", result.get("type_observation")),
            ]
            details = "".join(f'<div><small>{safe(k)}</small><strong>{safe(v)}</strong></div>' for k, v in values)
            st.markdown(f'<div class="bgv-card"><div class="section-title">{safe(doc["document_type"])} {badge(label, style)}</div><div class="muted">{safe(doc["filename"])}</div><div class="bgv-detail">{details}</div><div class="muted">Human review required — not an official verification decision.</div></div>', unsafe_allow_html=True)
            if not result.get("field_comparison_version"):
                st.markdown("**Information comparison**")
                comparison_rows = []
                for row in result.get("comparisons", []):
                    status, style = compare_status(row.get("observation"))
                    field = str(row.get("field", "")).replace("_", " ").title()
                    comparison_rows.append(f'<tr><td>{safe(field)}</td><td>{safe(row.get("form_value"))}</td><td>{safe(row.get("document_value"))}</td><td>{badge(status, style)}</td></tr>')
                if comparison_rows:
                    st.markdown('<div class="bgv-card"><div class="bgv-scroll"><table class="bgv-table"><thead><tr><th>Field</th><th>BGV form</th><th>Document</th><th>Observation</th></tr></thead><tbody>'+"".join(comparison_rows)+'</tbody></table></div></div>', unsafe_allow_html=True)
                else:
                    st.info("No comparable fields were extracted.")
            for note in result.get("notes", []):
                st.info(note)
            if has_difference(result):
                st.warning("A label or field differs. Inspect the original document before deciding what it means.")
            else:
                st.caption("No differing compared value was reported. Missing or ambiguous fields and document authenticity still require review.")
        else:
            st.info("This document has not been analyzed. Wait for automatic processing or request an eligible manual analysis.")
        st.caption("Text agreement is not identity verification. This tool does not clear or reject candidates.")

    if run or run_all:
        ids = list(targets) if run_all else [selected]
        progress = st.progress(0)
        progress_text = st.empty()
        for i, doc_id in enumerate(ids):
            progress_text.text(f"Analyzing {i + 1} of {len(ids)}: {targets[doc_id]['document_type']}")
            api("POST", f"/review/cases/{cid}/documents/{doc_id}",
                json={"synthetic_only": not pilot, "original_pilot":pilot, "use_gemini": bool(run and not run_all and mode.startswith("Gemini")),
                      "analysis_engine": "local" if run_all or not mode.startswith("Gemini") else "visual" if visual_mode else "legacy",
                      "visual_confirmed": bool(visual_confirmed and not run_all)})
            progress.progress((i + 1) / len(ids))
        st.session_state["review_saved_notice"] = True
        st.rerun()

except requests.RequestException as exc:
    st.error(error_message(exc))
# PHASE14_INTEGRATION
# PHASE19_INTEGRATION
