import streamlit as st
from vendor_panel import render_vendor_panel
from email_panel import render_email_panel
import pandas as pd
from agent_panel import render_agent_panel
from monitoring_panel import render_monitoring_panel
import requests
from api_client import (
    check_backend, create_case, get_all_cases, get_case, regenerate_link, error_message
)

st.set_page_config(page_title="PWC BGV Automation", page_icon="🛡️", layout="wide")

# PHASE9_STAFF_GATE
from staff_auth import require_staff
require_staff(("admin", "recruiter"))
st.markdown("""
<style>
.block-container {padding-top: 2.5rem; max-width: 1400px;}
[data-testid="stSidebar"] {border-right: 1px solid #CBD5E1;}
[data-testid="stMetric"] {
    border: 1px solid #CBD5E1; border-left: 5px solid #2563EB;
    padding: 18px; border-radius: 12px; background: #FFFFFF;
}
[data-testid="stForm"] {border: 1px solid #94A3B8; border-radius: 12px; padding: 20px; background: #FFFFFF;}
[data-testid="stWidgetLabel"] p {font-weight: 600;}
[data-testid="stTextInput"] div[data-baseweb="input"],
[data-baseweb="select"] > div {border: 1px solid #94A3B8; border-radius: 8px;}
</style>
""", unsafe_allow_html=True)


def show_invitation(invitation):
    st.success("Candidate access link generated.")
    st.caption("Copy the link now. It opens the localhost candidate portal and expires in 7 days.")
    st.code(invitation["candidate_link"], language=None)
    st.write("Expires (UTC):", invitation["expires_at"])
    st.warning("Keep this link private. Anyone holding it can access this candidate's prototype portal.")


def show_checklist(checklist):
    for category in ("mandatory", "optional", "conditional"):
        items = checklist.get(category, [])
        if items:
            st.markdown("**" + category.title() + "**")
            for item in items:
                st.write("• " + item)


with st.sidebar:
    st.title("🛡️ PWC BGV")
    page = st.radio("Navigation", ["Dashboard", "Create BGV Case", "View BGV Cases","Email Communication","Vendor Handoff","Autonomous Agent","Monitoring & Reports", "Vendor Closure", "Document Corrections"])
    st.divider()
    try:
        health = check_backend()
        if health.get("database") == "Connected":
            st.success("Backend & Database Connected")
        else:
            st.warning("Backend available")
    except requests.RequestException:
        st.error("Backend disconnected")
    st.caption("Version 2.0 · Local prototype")

st.title("PWC BGV Automation Agent")
st.caption("Recruiter Management Portal")
st.divider()

try:
    if page == "Email Communication":
        render_email_panel()
        
    elif page == "Vendor Handoff":
        render_vendor_panel()
    
    elif page == "Autonomous Agent":
        render_agent_panel()

    elif page == "Monitoring & Reports":
        render_monitoring_panel()

    elif page == "Dashboard":
        st.header("Recruiter Dashboard")
        cases = get_all_cases()["cases"]
        cols = st.columns(4)
        cols[0].metric("Total BGV Cases", len(cases))
        cols[1].metric("Documents Pending", sum(c["overall_status"] == "Documents Pending" for c in cases))
        cols[2].metric("Vendor Verification", sum(c["vendor_status"] == "In Progress" for c in cases))
        cols[3].metric("Completed Cases", sum(c["overall_status"] == "Completed" for c in cases))
        st.metric("Awaiting AI Review", sum(c["overall_status"] == "Awaiting AI Review" for c in cases))
        if cases:
            df = pd.DataFrame(cases)
            left, right = st.columns(2)
            with left:
                st.subheader("BGV Type Distribution")
                st.bar_chart(df["bgv_type"].value_counts())
            with right:
                st.subheader("Case Status Distribution")
                st.bar_chart(df["overall_status"].value_counts())
            st.subheader("Recent BGV Cases")
            st.dataframe(df[["case_id", "candidate_name", "bgv_type", "overall_status"]].head(10),
                         use_container_width=True, hide_index=True)
        else:
            st.info("No BGV cases yet.")

    elif page == "Create BGV Case":
        st.header("Register New Candidate")
        with st.form("candidate_registration"):
            left, right = st.columns(2)
            with left:
                name = st.text_input("Candidate Full Name *")
                email = st.text_input("Candidate Email *")
                recruiter = st.text_input("Recruiter Email *")
            with right:
                vendor_name = st.text_input("Vendor Name *", value="Matrix")
                vendor_email = st.text_input("Vendor Email *")
                bgv_type = st.selectbox("BGV Type *", ["Intermittent", "Full"])
            submitted = st.form_submit_button("Create BGV Case", type="primary", use_container_width=True)

        if submitted:
            st.session_state.pop("new_case_result", None)
            if not all(value.strip() for value in (name, email, recruiter, vendor_name, vendor_email)):
                st.warning("Please complete all required fields.")
            else:
                with st.spinner("Creating BGV case..."):
                    st.session_state.new_case_result = create_case({
                        "candidate_name": name.strip(), "candidate_email": email.strip(),
                        "recruiter_email": recruiter.strip(), "vendor_name": vendor_name.strip(),
                        "vendor_email": vendor_email.strip(), "bgv_type": bgv_type
                    })
        result = st.session_state.get("new_case_result")
        if result:
            case = result["case"]
            st.success("BGV case created successfully.")
            st.code(case["case_id"], language=None)
            st.write("BGV type:", case["bgv_type"])
            show_invitation(result)
            st.subheader("Verification Checklist")
            st.dataframe(pd.DataFrame(case["verification_checklist"]), hide_index=True,
                         use_container_width=True)
            st.subheader("Document Checklist")
            show_checklist(case["document_checklist"])

    elif page == "Document Corrections":
        from correction_panel import render_correction_panel
        render_correction_panel()

    elif page == "Vendor Closure":
        from closure_panel import render_closure_panel
        render_closure_panel()

    elif page == "View BGV Cases":
        st.header("Registered BGV Cases")
        cases = get_all_cases()["cases"]
        if not cases:
            st.info("No registered candidates.")
        else:
            df = pd.DataFrame(cases)
            left, right = st.columns(2)
            search = left.text_input("Search by name, email or Case ID")
            type_filter = right.selectbox("Filter BGV Type", ["All", "Intermittent", "Full"])
            if search:
                mask = pd.Series(False, index=df.index)
                for column in ("candidate_name", "candidate_email", "case_id"):
                    mask |= df[column].str.contains(search, case=False, regex=False, na=False)
                df = df[mask]
            if type_filter != "All":
                df = df[df["bgv_type"] == type_filter]
            st.write(f"Showing {len(df)} of {len(cases)} cases")
            st.dataframe(df[["case_id", "candidate_name", "candidate_email", "bgv_type",
                             "overall_status", "created_at"]], hide_index=True, use_container_width=True)
            if not df.empty:
                names = dict(zip(df.case_id, df.candidate_name))
                selected = st.selectbox("Select a candidate", list(names), format_func=lambda i: f"{names[i]} | {i}")
                case = get_case(selected)
                st.subheader("Case Details")
                left, right = st.columns(2)
                for column, labels in ((left, ("candidate_name", "candidate_email", "bgv_type")),
                                       (right, ("vendor_name", "document_status", "overall_status"))):
                    for key in labels:
                        column.write(key.replace("_", " ").title() + ":")
                        column.text(str(case[key]))
                st.subheader("Verification Checklist")
                st.dataframe(pd.DataFrame(case["verification_checklist"]), hide_index=True,
                             use_container_width=True)
                st.subheader("Document Checklist")
                show_checklist(case["document_checklist"])
                summary = case["candidate_submission"]
                st.subheader("Candidate Submission")
                left, right = st.columns(2)
                left.metric("Form", "Saved" if summary["form_saved"] else "Pending")
                right.metric("Files Received", len(summary["documents"]))
                st.write("Final submission:", "Received" if summary["submitted"] else "Pending")
                if summary["submitted_at"]:
                    st.write("Submitted (UTC):", summary["submitted_at"])
                if summary["missing_mandatory"]:
                    st.warning("Missing mandatory documents: " + ", ".join(summary["missing_mandatory"]))
                else:
                    st.success("All mandatory document categories have received a file.")
                if summary["documents"]:
                    st.dataframe(pd.DataFrame(summary["documents"])[["document_type", "filename",
                                 "size_bytes", "uploaded_at"]], hide_index=True, use_container_width=True)
                if summary["conditional_for_review"]:
                    st.info("Conditional documents still require applicability review.")
                st.caption("Generate a link for an existing case or rotate an expired/lost link.")
                if summary["link_expires_at"]:
                    st.write("Current link expiry (UTC):", summary["link_expires_at"])
                if st.button("Generate / Replace Candidate Link", type="primary"):
                    st.session_state.pop("rotated_link", None)
                    st.session_state.rotated_link = {
                        "case_id": selected, **regenerate_link(selected)
                    }
                    # Never continue showing a previous link for this same case.
                    previous = st.session_state.get("new_case_result")
                    if previous and previous["case"]["case_id"] == selected:
                        st.session_state.pop("new_case_result", None)
                rotated = st.session_state.get("rotated_link")
                if rotated and rotated["case_id"] == selected:
                    show_invitation(rotated)
                    st.info("The previous candidate link is no longer valid.")

except requests.RequestException as error:
    st.error(error_message(error))

st.divider()
st.caption("Development prototype · Synthetic data only")
# PHASE10_INTEGRATION
# PHASE11_INTEGRATION
