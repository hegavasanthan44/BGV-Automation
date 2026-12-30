"""Company selection and policy preview; existing local staff session is reused."""
import requests
import pandas as pd
import streamlit as st
from staff_auth import staff_get, staff_post
from api_client import error_message

BASE = "http://127.0.0.1:8000"

def render_company_registration(show_invitation, show_checklist):
    st.header("Create BGV case")
    st.caption("Select a client company to load the assigned verification agency and its documented policy.")
    try:
        response = staff_get(BASE + "/company/policies", timeout=20)
        response.raise_for_status()
        catalog = response.json()
        profiles = catalog["profiles"]
        modes = ["Fictional test case"]
        if catalog.get("original_email_enabled"):
            modes.insert(0, "Authorized original-document case")
        original = st.radio("Case communication", modes, horizontal=True) == "Authorized original-document case"
        if original:
            st.caption("Invitation and outstanding-document reminders go to the registered candidate. Recruiter status updates go to the registered recruiter. Vendor emails go only to the registered vendor after HR package approval. No per-case .env email edits.")
        else:
            st.warning("Fictional cases and dummy documents only. Use owned test inboxes.")
        companies = list(dict.fromkeys(p["company_name"] for p in profiles))
        if not companies:
            st.error("No configured company policies."); return
        company = st.selectbox("Client company *", companies, key="p12_company")
        options = [p for p in profiles if p["company_name"] == company]
        workflow = st.selectbox("BGV type *", [p["workflow_type"] for p in options],
                                key="p12_workflow_" + company)
        policy = next(p for p in options if p["workflow_type"] == workflow)
        st.selectbox("Verification vendor (assigned by company policy)", [policy["vendor_name"]],
                     key="p12_vendor_" + policy["profile_id"], disabled=True)
        st.caption("Policy: "+policy["profile_id"]+" · Source: "+policy["source"])
        if not policy["collection_ready"]:
            st.warning("Collection preview only. Dynamic history, final submission and automation unlock in Phase 13.")
        with st.expander("Company policy and document requirements", expanded=False):
            for item in policy["requirements"]: st.write("• "+item)
            for note in policy["notes"]: st.caption(note)
            st.markdown("**Document collection checklist**")
            show_checklist(policy["document_checklist"])
            st.markdown("**Human verification categories**")
            st.dataframe(pd.DataFrame(policy["verification_checklist"]), hide_index=True, use_container_width=True)
        with st.form("p12_candidate_registration", clear_on_submit=False):
            left, right = st.columns(2)
            with left:
                name = st.text_input("Candidate Full Name *")
                candidate_email = st.text_input("Candidate Email *" if original else "Candidate Email * (owned test inbox)")
            with right:
                recruiter_email = st.text_input("Recruiter Email *" if original else "Recruiter Email * (owned test inbox)")
                vendor_email = st.text_input("Vendor Email *" if original else "Vendor Email * (owned test inbox)")
            authority = st.text_input("Organization contact authorization reference *", max_chars=200,
                help="Record the approved onboarding/vendor engagement or internal authorization reference.") if original else ""
            confirm = st.checkbox("I verified these three distinct contact addresses and am authorized to send case notifications to them. Vendor sharing requires separate HR approval." if original else
                "I confirm this case and uploads are synthetic, all three distinct test inboxes are authorized, and the agent may automatically send workflow emails to them.")
            submitted = st.form_submit_button("Create BGV Case", type="primary", use_container_width=True)
        if submitted:
            st.session_state.pop("new_case_result", None)
            if not confirm or (original and len(authority.strip()) < 5) or not all(str(v).strip() for v in (name,candidate_email,recruiter_email,vendor_email)):
                st.warning("Complete required fields and confirm the selected communication mode.")
            else:
                r = staff_post(BASE + "/company/cases", timeout=30, json={
                    "profile_id": policy["profile_id"], "candidate_name": name.strip(),
                    "candidate_email": candidate_email.strip(), "recruiter_email": recruiter_email.strip(),
                    "vendor_email": vendor_email.strip(), "synthetic_only": confirm and not original,
                    "authorize_test_email": confirm and not original, "authorize_original_email": confirm and original,
                    "original_email_authority":authority.strip()})
                r.raise_for_status()
                st.session_state.new_case_result = r.json()
        result = st.session_state.get("new_case_result")
        if result:
            case = result["case"]
            st.success("BGV case created successfully.")
            automation = result.get("automation",{})
            if automation.get("enrolled"):
                if not automation.get("automation_enabled"):
                    st.warning("Case enrolled. Resume the paused worker once in the sidebar.")
                elif automation.get("email_ready"):
                    st.info("Invitation scheduled; the active worker will queue and send it. Check the case activity for Gmail acceptance.")
                else:
                    st.warning("AI review is enrolled; email is waiting for authorized Gmail configuration.")
                if automation.get("routing_mode") == "original_case":
                    st.caption("Registered-address routing · 24-hour reminder delay · one per unchanged missing set · maximum three reminders. Vendor approval remains separate.")
                else:
                    st.caption("One-minute demo reminder delay · one per unchanged missing set · maximum three reminders.")
            if st.button("Open case workspace",key="open_created_case"):
                st.session_state["open_case_request"]=case["case_id"]
                st.session_state["nav_request"]="BGV Cases"
                st.rerun()
            st.write("Created case:", case.get("company_name", "Legacy PwC workflow"), " — ", case["vendor_name"], " — ", case["bgv_type"])
            st.code(case["case_id"], language=None)
            show_invitation(result)
            if not case.get("collection_ready", True):
                st.warning("This is a collection-preview link. It cannot be finalized or enrolled yet.")
            st.subheader("Saved document checklist")
            show_checklist(case["document_checklist"])
    except requests.RequestException as error:
        st.error(error_message(error))
# PHASE19_INTEGRATION
