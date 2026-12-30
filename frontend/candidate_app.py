from company_form import history_count, render_structured
from datetime import date
import streamlit as st
import pandas as pd
import requests

from api_client import (
    candidate_portal, save_candidate_form, upload_candidate_document,
    delete_candidate_document, submit_candidate, error_message
)

st.set_page_config(page_title="Candidate BGV Portal", page_icon="🛡️", layout="wide")
st.markdown("""
<style>
.block-container {padding-top: 2.5rem; max-width: 1100px;}
[data-testid="stForm"] {border: 1px solid #94A3B8; border-radius: 12px; padding: 20px; background: #FFFFFF;}
[data-testid="stWidgetLabel"] p {font-weight: 600;}
[data-testid="stTextInput"] div[data-baseweb="input"],
[data-testid="stTextArea"] div[data-baseweb="textarea"],
[data-baseweb="select"] > div {border: 1px solid #94A3B8; border-radius: 8px;}
</style>
""", unsafe_allow_html=True)

st.title("Background Verification")
st.caption("Candidate Submission Portal · Test environment")


# The link is exchanged for a Streamlit session value, then removed from the URL.
# API calls carry the token in an Authorization header, not a URL parameter.
incoming_token = st.query_params.get("token")
if incoming_token is not None:
    if incoming_token != st.session_state.get("access_token"):
        for key in list(st.session_state.keys()):
            if key.startswith("candidate_"):
                del st.session_state[key]
    st.session_state.access_token = incoming_token
    st.query_params.clear()

token = st.session_state.get("access_token")
if not token:
    st.info("Open the private candidate access link provided by your recruiter.")
    st.stop()

if st.button("Close candidate session"):
    st.session_state.clear()
    st.query_params.clear()
    st.rerun()

try:
    portal = candidate_portal(token)
except requests.RequestException as error:
    st.error(error_message(error))
    if isinstance(error, requests.HTTPError) and error.response is not None and error.response.status_code == 401:
        st.session_state.pop("access_token", None)
        for key in list(st.session_state.keys()):
            if key.startswith("candidate_"):
                del st.session_state[key]
    st.stop()

original_available=portal.get("gemini_original_available",False)
visual_available=portal.get("gemini_visual_available",False)
original_pilot=portal.get("original_document_pilot",False)
automatic_available=portal.get("gemini_automatic_available",False)
if automatic_available:
    st.info(portal["gemini_processing_notice"])
elif visual_available:
    st.info("Original PDFs and images may be uploaded for document review. With your optional separate consents, authorized staff can send selected files to the approved paid Google Gemini service. Files may contain names, identity numbers, dates, photographs, signatures and other personal information. Extracted observations are saved in your case for staff review. You may decline and use local analysis instead.")
elif original_available:
    st.info("Authorized document-analysis pilot. With separate consent, selected extracted text may be sent to the approved paid Gemini service. Whole-file cloud processing is not enabled. Local review is available if you decline.")
elif original_pilot:
    st.info("Original-document pilot. Cloud processing is disabled; document analysis stays local.")
else:
    st.warning("Test environment: use synthetic information and sample documents only.")
checklist = portal["document_checklist"]
mandatory = checklist.get("mandatory", [])
optional = checklist.get("optional", [])
conditional = checklist.get("conditional", [])
documents = portal["documents"]
missing = portal["missing_mandatory"]
saved = portal["form_saved"]
submitted = portal["submitted"]

st.subheader("Welcome")
st.text(portal["candidate_name"])
st.write("Company:", portal.get("company_name", "Legacy PwC workflow"))
st.write("Verification vendor:", portal.get("vendor_name", "Not specified"))
st.write("BGV type:", portal["bgv_type"])
if portal.get("requirements"):
    with st.expander("Company requirements", expanded=True):
        for item in portal["requirements"]: st.write("• "+item)
        for note in portal.get("notes", []): st.caption(note)
if not portal.get("collection_ready", True):
    st.warning("Historical collection preview. This draft stays locked; ask the recruiter to create a new case using the current company policy.")
st.caption("Case reference")
st.code(portal["case_id"], language=None)

total = len(mandatory) + 1
done = len(mandatory) - len(missing) + int(saved)
st.progress(done / total, text=f"{done} of {total} required collection steps complete")

if "candidate_notice" in st.session_state:
    st.success(st.session_state.pop("candidate_notice"))
if "candidate_upload_warning" in st.session_state:
    st.warning(st.session_state.pop("candidate_upload_warning"))
if submitted:
    st.success("Your submission is received. The enrolled background agent will run document review automatically when active.")
    st.info("This is not a verification result. Contact your recruiter for corrections.")

section = st.radio(
    "Navigation",
    ["BGV Form", "Documents", "Review & Submit"],
    horizontal=True,
    key="candidate_navigation",
    label_visibility="collapsed"
)

if section == "BGV Form":
    st.subheader("Digital BGV Form")
    st.caption("This prototype form is not the official BGV form or Letter of Authorization.")
    existing = portal.get("form_data") or {}
    if submitted:
        st.success("Your form has been saved and finalized.")
    else:
        schema=portal.get("form_schema")
        count=history_count(schema,existing)
        with st.form("candidate_bgv_form"):
            st.markdown("**Personal information**")
            left, right = st.columns(2)
            with left:
                name = st.text_input("Full name *", value=existing.get("full_name", portal["candidate_name"]), key="candidate_name")
                phone = st.text_input("Contact number *", value=existing.get("phone", ""), key="candidate_phone")
            with right:
                birth = st.date_input("Date of birth *",
                    value=date.fromisoformat(existing["date_of_birth"]) if existing.get("date_of_birth") else None,
                    min_value=date(1900, 1, 1), max_value=date.today(), key="candidate_birth")
                uan = st.text_input("UAN (if applicable; test value only)",
                                    value=existing.get("uan", ""), key="candidate_uan")
            address = st.text_area("Current address *", value=existing.get("current_address", ""), key="candidate_address")
            previous = st.text_area("Previous addresses (if applicable)", value=existing.get("previous_addresses", ""), key="candidate_previous")
            full = portal["bgv_type"] == "Full"
            company_data = None
            if schema:
                company_data=render_structured(schema,existing,count)
                education=employment=reference=""
            else:
                st.markdown("**Education and employment**")
                full = portal["bgv_type"] == "Full"
                education = st.text_area("Education details" + (" *" if full else " (if applicable)"),
                                         value=existing.get("education_details", ""), key="candidate_education",
                                         placeholder="Degree, institution, graduation year")
                employment = st.text_area("Employment details" + (" *" if full else " (if applicable)"),
                                          value=existing.get("employment_details", ""), key="candidate_employment",
                                          placeholder="Company, role, dates; enter Not applicable if a fresher")
                reference = st.text_area("Reference details (if requested)",
                                         value=existing.get("reference_details", ""), key="candidate_reference")
            consent = st.checkbox(
                "I confirm the information in my BGV submission is accurate." if automatic_available else "I authorize my submission for this local document-analysis pilot." if original_pilot else "I confirm I am submitting synthetic test information for background verification.",
                value=existing.get("consent", False), key="candidate_consent"
            )
            cloud_consent=False
            visual_consent=False
            if original_available and not automatic_available:
                cloud_consent=st.checkbox("I authorize sending selected extracted document text, which may contain my personal information, to the approved paid Gemini service for field extraction. This is optional and does not authorize vendor sharing.",value=existing.get("gemini_original_consent",False),key="candidate_original_gemini_consent")
            if visual_available and not automatic_available:
                visual_consent=st.checkbox(
                    "I separately authorize the approved paid Google Gemini service to analyze selected original PDF or image files, including all pages and visible personal information, for extraction and comparison. I understand the files themselves (not just extracted text) may be transmitted and that extracted observations are saved for staff review. This is optional and does not authorize vendor sharing.",
                    value=existing.get("gemini_visual_consent") is True,
                    key="candidate_visual_gemini_consent")
                st.caption("Whole-file analysis requires both cloud consent options above. You can leave both unchecked for local review. Contact the recruiter to withdraw after submission.")
            save = st.form_submit_button("Save BGV Form", type="primary")
        if save:
            if not all([name.strip(), phone.strip(), address.strip(), birth, consent]):
                st.warning("Complete the required fields and the BGV submission confirmation.")
            elif visual_consent and not cloud_consent:
                st.warning("Select both optional cloud consent choices for whole-file analysis, or leave whole-file consent unchecked.")
            elif full and not (education.strip() and employment.strip()):
                st.warning("Full BGV requires education and employment details; enter Not applicable where appropriate.")
            else:
                try:
                    save_candidate_form(token, {
                        "full_name": name.strip(), "date_of_birth": birth.isoformat(),
                        "phone": phone.strip(), "current_address": address.strip(),
                        "previous_addresses": previous.strip(), "education_details": education.strip(),
                        "employment_details": employment.strip(), "uan": uan.strip(),
                        "reference_details": reference.strip(), "consent": consent, "gemini_original_consent": cloud_consent, "gemini_visual_consent": visual_consent, **({"company_data":company_data} if schema else {})
                    })
                    st.session_state.candidate_notice = "BGV form saved."
                    st.rerun()
                except requests.RequestException as error:
                    st.error(error_message(error))

elif section == "Documents":
    from bgv_pdf_panel import render as render_sample_pdfs
    render_sample_pdfs(st, portal)

    st.subheader("Document Checklist")
    if portal.get("form_schema")=="adobe-v1" and not saved:
        st.info("Save the structured form first to generate employment evidence slots.");
    received = {d["document_type"] for d in documents}
    rows = [
        {"Document": document, "Requirement": group, "Status": "Received" if document in received else "Pending"}
        for group, items in (("Mandatory", mandatory), ("Optional", optional), ("Conditional", conditional))
        for document in items
    ]
    if rows:
        st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
    st.caption("Upload checks compare the filename and extracted text. A category match is not a verification result. Uncertain documents need staff review.")
    if conditional:
        st.info("Conditional requirements will be reviewed by the recruiter. Upload any that apply.")
    if not submitted:
        st.subheader("Upload Document")
        all_types = list(dict.fromkeys(mandatory + optional + conditional))
        if all_types:
            document_type = st.selectbox("Document type", all_types, key="candidate_document_type")
            upload_counter = st.session_state.get("candidate_upload_counter", 0)
            uploaded = st.file_uploader("Choose PDF, DOCX, JPG, JPEG or PNG (up to 10 MB)",
                                        type=["pdf", "docx", "jpg", "jpeg", "png"],
                                        key=f"candidate_file_{upload_counter}")
            if st.button("Upload Document", type="primary", disabled=uploaded is None):
                try:
                    if uploaded.size > 10 * 1024 * 1024:
                        st.error("Maximum file size is 10 MB.")
                    else:
                        with st.spinner("Reading document text and checking category…"):
                            result = upload_candidate_document(token, document_type, uploaded)
                        check = result.get("upload_check",{})
                        if check.get("outcome") in ("Review required","Filename warning"):
                            st.session_state.candidate_upload_warning = check["message"]
                        else:
                            st.session_state.candidate_notice = check.get("message","Document uploaded.")
                        st.session_state.candidate_upload_counter = upload_counter + 1
                        st.rerun()
                except requests.RequestException as error:
                    st.error(error_message(error))
    if documents:
        st.subheader("Uploaded Files")
        st.dataframe(pd.DataFrame(documents)[["document_type", "filename", "upload_check", "detected_category"]],
                     hide_index=True, use_container_width=True)
        if not submitted:
            docs_by_id = {doc["document_id"]: doc for doc in documents}
            selected = st.selectbox(
                "Select a file to remove", list(docs_by_id),
                format_func=lambda x: docs_by_id[x]["document_type"] + " — " + docs_by_id[x]["filename"],
                key="candidate_delete_selection"
            )
            if st.button("Remove Selected File"):
                try:
                    delete_candidate_document(token, selected)
                    st.session_state.candidate_notice = "Document removed."
                    st.rerun()
                except requests.RequestException as error:
                    st.error(error_message(error))

elif section == "Review & Submit":
    st.subheader("Review and Submit")
    st.write("Digital BGV form:", "Saved" if saved else "Pending")
    if portal.get("form_schema") and saved:
        st.caption("Structured company form is saved. Final submission revalidates it and checks all mandatory upload labels.")
    st.write("Mandatory categories received:", f"{len(mandatory) - len(missing)} / {len(mandatory)}")
    if missing:
        st.warning("Missing mandatory documents:")
        for item in missing:
            st.write("• " + item)
    if not submitted:
        st.info("Final submission locks the form and uploaded files. Conditional document requirements remain subject to human review.")
        confirmed = st.checkbox("I have reviewed my submission for this authorized document-analysis pilot." if original_pilot else "I have reviewed my submission and confirm it contains only test data.", key="candidate_confirm")
        if st.button("Submit BGV Application", type="primary", disabled=not (saved and not missing and confirmed and portal.get("collection_ready", True))):
            try:
                response = submit_candidate(token, portal.get("gemini_processing_notice_version") if automatic_available else None)
                st.session_state.candidate_notice = response["message"]
                st.rerun()
            except requests.RequestException as error:
                st.error(error_message(error))
    else:
        st.success("Submitted. Awaiting automatic Gemini review." if automatic_available else "Submitted. Awaiting AI review.")
        st.write("Submitted (UTC):", portal["submitted_at"])

st.divider()
st.caption("Test environment · Document collection is not verification")
# PHASE12_INTEGRATION
# PHASE13_INTEGRATION
# PHASE19_INTEGRATION
# PHASE19_2_INTEGRATION
