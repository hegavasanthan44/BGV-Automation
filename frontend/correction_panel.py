"""Staff-only correction authorization, request history and explicit classification states."""
from form_revision_panel import render_form_revision
from discrepancy_panel import render_discrepancies,render_correction_authorization,render_correction_history
import requests
import streamlit as st
from staff_auth import staff_get,staff_post
from api_client import get_all_cases,error_message
BASE="http://127.0.0.1:8000"

def render_correction_panel(case_id=None):
    st.header("Document Corrections")
    st.caption("Targeted correction · Fresh review and approval · Test environment")
    st.warning("Use owned test inboxes and synthetic documents only. Recruiter authorization is required.")
    try:
        cases=get_all_cases()["cases"]
        if not cases:st.info("Create a case first.");return
        names={c["case_id"]:c for c in cases}
        if case_id is not None and case_id not in names:
            st.info("Case unavailable for this action.");return
        cid = case_id if case_id is not None else st.selectbox("Select case",list(names),format_func=lambda x:f"{names[x]['candidate_name']} | {names[x]['bgv_type']} | {x}",key="p11_case")
        st.button("Refresh correction state")
        path=BASE+"/corrections/cases/"+cid
        res=staff_get(path,timeout=30);res.raise_for_status();p=res.json()
        if not p["enabled"]:
            render_discrepancies(st,p,cid)
            st.info("Enable Vendor Closure to authorize correction requests.");return
        st.write("Case status:",p["case_status"])
        st.write("Test To:",p["test_to"]," · CC:",p["test_cc"])
        if p["active"]:
            st.warning("Correction pending. Old vendor access is revoked and review/package mutations are paused.")
        elif p["closed"]:st.success("Completed case is immutable.")
        elif not p["current"]:st.info("Waiting for a fresh reviewed handoff package from the existing worker.")
        elif not p["can_request"]:st.info("Correction unavailable: check automation, current approval and signed-report stage.")
        render_discrepancies(st,p,cid)
        st.subheader("Current document categories")
        st.caption("Match is only a category observation, not verification. Unknown requires inspection.")
        if p["documents"]:
            labels=[d["category"] for d in p["documents"]]
            matches=sum(x.startswith("Match") for x in labels)
            mismatches=sum(x.startswith("Mismatch") for x in labels)
            unknown=sum(x.startswith("Unknown") for x in labels)
            a,b,c,d=st.columns(4)
            a.metric("Category matches",matches)
            b.metric("Category mismatches",mismatches)
            c.metric("Unknown categories",unknown)
            d.metric("Category exceptions",mismatches+unknown)
            st.dataframe([{k:v for k,v in d.items() if k not in ("document_id","discrepancy")} for d in p["documents"]],
                         hide_index=True,use_container_width=True)
        if p["can_request"] and p["documents"]:
            render_correction_authorization(st,p,cid,path,staff_post)
        render_form_revision(st,p,cid,path,staff_post)
        p={**p,"history":[r for r in p["history"] if not r.get("form_revision")]}
        st.subheader("Document correction history")
        if p["history"]:
            st.dataframe([{k:v for k,v in r.items() if k not in ("comparison","form_revision")} for r in p["history"]],hide_index=True,use_container_width=True)
            render_correction_history(st,p,cid)
            st.caption("Original bytes, review and old vendor snapshot retained in PostgreSQL. No old vendor link is reactivated.")
        else:st.info("No correction requests for this case.")
        st.caption("Sent means Gmail accepted the email, not delivery. No automatic replay of uncertain or reserved emails.")
    except requests.RequestException as e:
        st.error(error_message(e))
# PHASE11_1_INTEGRATION
# PHASE16_INTEGRATION
# PHASE17_INTEGRATION
# PHASE19_INTEGRATION
