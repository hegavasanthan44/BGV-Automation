"""Staff-only correction authorization, request history and explicit classification states."""
import requests
import streamlit as st
from staff_auth import staff_get,staff_post
from api_client import get_all_cases,error_message
BASE="http://127.0.0.1:8000"

def render_correction_panel():
    st.header("Document Corrections")
    st.caption("Fictional test only · Targeted replacement · Fresh review and approval")
    st.warning("Use only owned test inboxes and fictional documents. Human authorization is required before notification.")
    try:
        cases=get_all_cases()["cases"]
        if not cases:st.info("Create a case first.");return
        names={c["case_id"]:c for c in cases}
        cid=st.selectbox("Select case",list(names),format_func=lambda x:f"{names[x]['candidate_name']} | {names[x]['bgv_type']} | {x}",key="p11_case")
        st.button("Refresh correction state")
        path=BASE+"/corrections/cases/"+cid
        res=staff_get(path,timeout=30);res.raise_for_status();p=res.json()
        if not p["enabled"]:
            st.info("Enable Phase 10 for this fictional case before requesting a correction.");return
        st.write("Case status:",p["case_status"])
        st.write("Test To:",p["test_to"]," · CC:",p["test_cc"])
        if p["active"]:
            st.warning("Correction pending. Old vendor access is revoked and review/package mutations are paused.")
        elif p["closed"]:st.success("Completed case is immutable.")
        elif not p["current"]:st.info("Waiting for a fresh reviewed handoff package from the existing worker.")
        elif not p["can_request"]:st.info("Correction unavailable: check automation, current approval and signed-report stage.")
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
            st.dataframe([{k:v for k,v in d.items() if k!="document_id"} for d in p["documents"]],
                         hide_index=True,use_container_width=True)
        if p["can_request"] and p["documents"]:
            documents={d["document_id"]:d for d in p["documents"]}
            with st.form("correction_form_"+cid):
                doc=st.selectbox("Document requiring replacement",list(documents),
                    format_func=lambda x:documents[x]["type"]+" — "+documents[x]["filename"])
                reason=st.text_area("Fictional correction reason shown to candidate",max_chars=500)
                ok=st.checkbox("I reviewed the exact current document and authorize a fictional replacement. Revoke the old vendor package and require fresh approval.")
                submit=st.form_submit_button("Authorize correction",type="primary")
            if submit:
                if not ok or not reason.strip():
                    st.error("Confirm approval and enter the specific reason.")
                else:
                    r=staff_post(path+"/request",json={"synthetic_only":True,"human_reviewed":True,
                        "document_id":doc,"fingerprint":p["fingerprint"],"reason":reason},timeout=30)
                    r.raise_for_status();st.rerun()
        st.subheader("Correction history")
        if p["history"]:
            st.dataframe(p["history"],hide_index=True,use_container_width=True)
            st.caption("Original bytes, review and old vendor snapshot retained in PostgreSQL. No old vendor link is reactivated.")
        else:st.info("No correction requests for this case.")
        st.caption("Sent means Gmail accepted the email, not delivery. No automatic replay of uncertain or reserved emails.")
    except requests.RequestException as e:
        st.error(error_message(e))
# PHASE11_1_INTEGRATION
