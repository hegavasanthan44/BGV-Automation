"""Local agent monitoring; regular Streamlit refresh does not start jobs."""
from staff_auth import staff_request
import pandas as pd
import requests
import streamlit as st
from api_client import get_all_cases, get_case, error_message

API = "http://127.0.0.1:8000"
def api(method, path, **kwargs):
    r = staff_request(method, API + path, timeout=30, **kwargs)
    r.raise_for_status()
    return r.json()

def render_agent_panel():
    st.header("Autonomous BGV Agent")
    st.caption("Background processing · Persistent task queue · Human approval")
    st.warning("Local fictional test cases only. The agent cannot approve vendor exports, contact Matrix, or make verification decisions.")
    try:
        state = api("GET", "/agent/status")
        a,b,c,d = st.columns(4)
        a.metric("Automation", "Enabled" if state["enabled"] else "Paused")
        b.metric("Worker", "Recently seen" if state["worker_recent"] else "Not seen")
        c.metric("Succeeded jobs", state["counts"].get("Succeeded",0))
        d.metric("Needs review", state["counts"].get("Needs review",0))
        st.caption("Last worker heartbeat: "+str(state["heartbeat"] or "None")+
                   ". Long-running work can temporarily delay heartbeat.")
        st.button("Refresh agent monitor")
        if state["enabled"]:
            if st.button("Pause automation"):
                api("POST","/agent/control",json={"enabled":False})
                st.rerun()
        else:
            start = st.checkbox("Start automation for enrolled test cases only.")
            if st.button("Start automation", type="primary", disabled=not start):
                api("POST","/agent/control",json={"enabled":True,"confirm":True})
                st.rerun()
        st.caption("Pause stops new work; it cannot cancel an in-flight provider call.")
        st.subheader("Enroll a test case")
        cases = get_all_cases()["cases"]
        enrolled = {e["case_id"]:e for e in state["enrollments"]}
        by_id = {c["case_id"]:c for c in cases}
        choices = [cid for cid in by_id if cid not in enrolled and by_id[cid].get("collection_ready", True)]
        if choices:
            cid = st.selectbox("Case to enroll",choices,format_func=lambda x:f"{by_id[x]['candidate_name']} | {by_id[x]['bgv_type']} | {x}")
            case = get_case(cid)
            submitted = case.get("candidate_submission",{}).get("submitted")
            synthetic = st.checkbox("I confirm the entire case and all current/future uploads are fictional.",key="agent_synthetic_"+cid)
            auto_email = st.checkbox("Automatically send test invitation/reminder/review emails",key="agent_email_"+cid)
            inbox = rotate = role_routing = False
            role_inboxes=None
            if auto_email:
                role_routing=st.checkbox("Route emails by candidate, recruiter and vendor (three owned test inboxes)",key="p18_mode_"+cid)
                if role_routing:
                    role_inboxes={role:case.get(role+"_email","") for role in ("candidate","recruiter","vendor")}
                    st.dataframe([{"Role":k.title(),"Owned test inbox":v} for k,v in role_inboxes.items()],hide_index=True,use_container_width=True)
                    st.caption("All three must be distinct. With dynamic test routing enabled, explicitly authorize these exact registered addresses; otherwise the test allowlist applies. Only untouched synthetic cases before Vendor Closure are eligible.")
                else:
                    st.write("Configured owned test inbox:",state["recipient"] or "Not configured")
                st.caption("Gmail enabled: "+str(state["gmail_enabled"])+" · OAuth token found: "+str(state["gmail_token_found"]))
                inbox = st.checkbox("I control all displayed test inboxes or have explicit permission from their owners, and authorize role-specific test messages." if role_routing else "This inbox belongs to me; authorize these test messages without further clicks.",key="agent_inbox_"+cid+str(role_routing))
                if not submitted:
                    rotate = st.checkbox("This is a new untouched case. Replace its original private link for automatic invitation.",key="agent_rotate_"+cid)
                    st.caption("The old link stops working. Use the new invitation from your own test inbox. No automatic link extension.")
            gemini = st.checkbox("Allow up to three synthetic-marker document analyses via Gemini on workflow execution",key="agent_gemini_"+cid)
            st.caption("Gemini also requires AGENT_ALLOW_GEMINI=true. Otherwise analysis is local.")
            rem = st.number_input("Minimum reminder delay after invitation (minutes)",min_value=1,max_value=10080,value=1440,step=1,key="agent_delay_"+cid)
            st.caption("One reminder per unchanged missing set. The delay also applies between reminders.")
            if st.button("Enroll Case for Automation", type="primary", disabled=not synthetic or (auto_email and (not inbox or (not submitted and not rotate)))):
                api("POST",f"/agent/cases/{cid}/enroll",json={"synthetic_only":synthetic,"auto_email":auto_email,
                      "confirm_test_inbox":inbox,"role_routing":role_routing,"role_inboxes":role_inboxes,"auto_gemini":gemini,"confirm_replace_link":rotate,"reminder_minutes":int(rem)})
                st.success("Case enrolled. The worker discovers eligible tasks automatically.")
                st.rerun()
        else:
            st.info("Register a new test case to enroll.")
        st.subheader("Enrolled cases")
        if enrolled:
            st.dataframe(pd.DataFrame(state["enrollments"]),hide_index=True,use_container_width=True)
            cid2 = st.selectbox("Case automation control",list(enrolled),format_func=lambda x:f"{by_id.get(x,{}).get('candidate_name','Case')} | {x}")
            active = enrolled[cid2]["enabled"]
            if active:
                if st.button("Pause selected case"):
                    api("POST",f"/agent/cases/{cid2}/toggle",json={"enabled":False})
                    st.rerun()
            else:
                re = st.checkbox("Confirm this case remains fictional.",key="agent_resume_"+cid2)
                if st.button("Resume selected case",disabled=not re):
                    api("POST",f"/agent/cases/{cid2}/toggle",json={"enabled":True,"confirm":True})
                    st.rerun()
        st.subheader("Agent execution history")
        filt = st.selectbox("Filter jobs",["All enrolled cases"]+list(enrolled),format_func=lambda x:x)
        params = {} if filt=="All enrolled cases" else {"case_id":filt}
        jobs = api("GET","/agent/jobs",params=params)["jobs"]
        if jobs:
            st.dataframe(pd.DataFrame(jobs)[["case_id","action","state","attempts","detail","updated_at"]],
                         hide_index=True,use_container_width=True)
        else:
            st.info("No jobs yet. Enroll a case, start the worker and enable automation.")
        st.caption("Succeeded email means Gmail acceptance, not delivery. Needs review requires manual investigation; uncertain sends are never automatically retried.")
    except requests.RequestException as exc:
        st.error(error_message(exc))
# PHASE12_INTEGRATION
# PHASE18_INTEGRATION
# PHASE19_INTEGRATION
# PHASE19_1_DYNAMIC_TEST_ROUTING
