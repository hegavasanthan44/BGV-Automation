"""Recruiter-only Phase 10 interface; existing staff session is reused."""
import requests
from classification_display import display_observation
import streamlit as st
from staff_auth import staff_get,staff_post
from api_client import get_all_cases,error_message
BASE="http://127.0.0.1:8000"

def api(path,payload=None):
    r=staff_get(BASE+path,timeout=30) if payload is None else staff_post(BASE+path,json=payload,timeout=60)
    r.raise_for_status()
    return r.json()

def action(path,payload):
    api(path,payload)
    st.rerun()

def render_closure_panel(case_id=None,section="all"):
    if section not in ("all","vendor","reports"):
        raise ValueError("Unknown closure section")
    st.header({"all":"Vendor Closure","vendor":"Vendor handoff and results","reports":"Signed report and closure"}[section])
    try:
        cases=get_all_cases()["cases"]
        if not cases:
            st.info("Register a test case first.");return
        names={c["case_id"]:c for c in cases if c.get("collection_ready", True)}
        if not names:
            st.info("No case ready for vendor closure. Company preview cases require Phase 13.");return
        if case_id is not None and case_id not in names:
            st.info("Case unavailable for this action.");return
        cid = case_id if case_id is not None else st.selectbox("Case",list(names),format_func=lambda c:f"{names[c]['candidate_name']} | {names[c]['bgv_type']} | {c}",key="p10_case")
        path="/closure/cases/"+cid
        st.button("Refresh latest state",key="p10_refresh")
        p=api(path)
        if p.get("original_vendor_mode"):
            from original_vendor_panel import render
            render(cid,section)
            return
        st.caption("Vendor verification, report collection and recruiter closure · Test environment")
        st.warning("Only synthetic cases and owned test inboxes. Never enter actual employee/vendor information or use a real Matrix address.")
        conf=p["config"]
        if p.get("routing",{}).get("mode")=="role_test":
            st.caption("Role-based test routing: vendor To, recruiter CC. Candidate messages go separately to the candidate test inbox.")
        elif p.get("routing",{}).get("mode")=="role_test_blocked":
            st.error("Role routing blocked. Check the owned test allowlist; no fallback recipient.")
        if not p["enabled"]:
            if section=="reports":
                st.info("Vendor handoff has not been enabled. Use the Vendor tab to prepare the case.")
                return
            st.write("Case handoff:",p["handoff_stage"] or "Not prepared")
            st.write("Test To:",conf["test_to"] or "Not configured")
            st.write("Test CC:",conf["test_cc"] or "Not configured")
            st.caption("For role routing, enroll the untouched case FIRST; then enable Vendor Closure. Legacy test cases retain their old routing.")
            ok=st.checkbox("This is a fictional case; both displayed inboxes belong to me.",key="p10_enable_"+cid)
            if st.button("Enable Vendor Closure",disabled=not ok or not conf["test_to"] or not conf["test_cc"],key="p10_enable_btn"):
                action(path+"/enable",{"synthetic_only":True,"owns_both_inboxes":True,"test_to":conf["test_to"],"test_cc":conf["test_cc"]})
            return
        cols=st.columns(3)
        cols[0].metric("Vendor results passed",f"{sum(i['state']=='Passed' for i in p['items'])}/{len(p['items'])}")
        cols[1].metric("Vendor invitation",p["invite_status"] or "Not sent")
        cols[2].metric("Signed report request",p["request_status"] or "Not sent")
        st.write("Approved test To:",p["approved_to"]," · CC:",p["approved_cc"])
        if p["closed_at"]:
            st.success("Background Verification Completed — test record")
            st.write("Closed by:",p["closed_by"]," · ",p["closed_at"])
        elif p.get("correction_pending"):
            st.warning("Correction pending. Old vendor access revoked; open Document Corrections for history.")
        elif p["revoked"]:
            st.error("Sharing revoked. Evidence retained; use a new fictional case.")
        elif p["grant"] and not p["fresh"]:
            st.error("Snapshot changed. Vendor access and closure blocked.")
        elif p["all_passed"]:
            st.success("All vendor checklist items are recorded as Passed. Recruiter closure is pending.")
        elif any(i["state"] in ("Failed","Needs clarification") for i in p["items"]):
            st.error("Vendor clarification required. No automatic clearance or signed-report upload.")
        else:
            st.info("Awaiting approved sharing or vendor results.")
        if p["expired"] and not p["closed_at"]:
            st.warning("Private vendor link expired. No new send or vendor access. Revoke and use a new fictional case if work remains.")
        if not p["automation_ready"] and not p["closed_at"] and not p["revoked"]:
            st.warning("Automatic sending unavailable. Enable the enrolled case, global automation, Gmail and matching inboxes.")
        if section!="reports" and not p["grant"] and not p["revoked"]:
            manifest=p["manifest"]
            if manifest and p["handoff_stage"] in ("Prepared","Approved") and p.get("package_current"):
                st.subheader("Approve the current document package")
                st.dataframe(manifest["documents"],hide_index=True,use_container_width=True)
                obs=manifest["observations"]
                if "category_exception_count" in obs:
                    a,b,c,d=st.columns(4)
                    a.metric("Category matches",obs["category_match_count"])
                    b.metric("Category mismatches",obs["category_mismatch_count"])
                    c.metric("Unknown categories",obs["category_unknown_count"])
                    d.metric("Category exceptions",obs["category_exception_count"])
                    if obs["category_exception_count"]:
                        st.warning("Category exceptions require human inspection or correction before sharing.")
                    st.caption("Confirmed differences count category and comparable field discrepancies; Unknown is separate. Mandatory labels are not verification.")
                else:
                    st.info("Historical report: category counters not available. For an unapproved case, rerun LangGraph locally to refresh using Phase 11.1.")
                st.write("Observations:",obs)
                if "fictional_candidate_form" in manifest:
                    with st.expander("Candidate form included in approved package"):
                        st.json(manifest["fictional_candidate_form"])
                st.write("Verification categories:",manifest["checks"])
                ok=st.checkbox("I reviewed the latest AI observations, conditional applicability and exact test package. Approve sharing to the two owned test inboxes.",key="p10_approval_"+cid+"_"+p["fingerprint"])
                if st.button("Approve vendor sharing",type="primary",disabled=not ok,key="p10_approve"):
                    action(path+"/approve",{"synthetic_only":True,"human_reviewed":True,"fingerprint":p["fingerprint"]})
            else:st.info("Submit documents and let the existing worker prepare the handoff.")
        if section!="reports" and p["items"]:
            st.subheader("AI observations and human vendor checklist")
            for i in p["items"]:
                with st.expander(f"{i['label']} — {i['state']}"):
                    st.write("Type:",i["kind"])
                    if i["ai_observation"] is not None:
                        st.write("AI provider:",i["provider"])
                        display_observation(st,i["ai_observation"])
                    st.write("Vendor result:",i["state"])
                    st.write("Vendor comment:",i["comment"] or "Not entered")
        if section!="vendor" and p["report"]:
            st.subheader("Signed BGV Report (test record)")
            r=p["report"]
            st.write(r["filename"]);st.caption("SHA-256: "+r["sha256"])
            cache_key="p10_pdf_"+cid+"_"+r["id"]
            if st.button("Load report for inspection",key="p10_load"):
                res=staff_get(BASE+path+"/report",timeout=30);res.raise_for_status()
                st.session_state[cache_key]=res.content
            if cache_key in st.session_state:
                st.download_button("Download PDF and inspect signature",st.session_state[cache_key],r["filename"],mime="application/pdf",key="p10_download")
            if not p["closed_at"] and not p["revoked"] and p["fresh"] and p["all_passed"] and p["signed_requested"]:
                ok=st.checkbox("I independently inspected this exact fictional PDF and its purported signature, checked all vendor comments and approve final test closure.",
                    key="p10_close_"+r["sha256"])
                if st.button("Complete Background Verification",type="primary",disabled=not ok or cache_key not in st.session_state,key="p10_close"):
                    action(path+"/close",{"synthetic_only":True,"inspected_signed_pdf":True,"report_id":r["id"],"sha256":r["sha256"]})
        if section=="reports" and not p["report"]:
            st.info("The signed report has not been received. Vendor checks and reporting remain separate.")
        if section!="reports" and not p["closed_at"] and not p["revoked"]:
            with st.expander("Revoke vendor access"):
                ok=st.checkbox("Revoke access and stop Phase 10 communication permanently for this fictional case.",key="p10_revok_"+cid)
                if st.button("Revoke",disabled=not ok,key="p10_revoke"):
                    action(path+"/revoke",{"synthetic_only":True})
        if section=="all":
            st.subheader("Email activity")
            st.dataframe(p["emails"],hide_index=True,use_container_width=True)
            st.caption("Sent means Gmail accepted the message, not delivery. Reserved or uncertain sends are never automatically retried.")
    except requests.RequestException as e:
        st.error(error_message(e))
# PHASE11_INTEGRATION
# PHASE11_1_INTEGRATION
# PHASE12_INTEGRATION
# PHASE13_INTEGRATION
# PHASE18_INTEGRATION
# PHASE19_INTEGRATION
