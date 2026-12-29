"""Recruiter workspace with four destinations; sensitive actions remain case-scoped."""
import streamlit as st
import requests
from api_client import check_backend, error_message, get_case, regenerate_link
from staff_auth import require_staff, staff_get, staff_post
from case_workspace import render_case_workspace, render_dashboard
from company_panel import render_company_registration
from monitoring_panel import render_monitoring_panel

st.set_page_config(page_title="BGV Operations", page_icon="🛡️", layout="wide")
require_staff(("admin","recruiter"))
st.markdown("""
<style>
.block-container {padding-top:2.3rem;max-width:1460px;padding-left:2.4rem;padding-right:2.4rem}
[data-testid="stSidebar"] {border-right:1px solid #d8e1eb}
[data-testid="stSidebar"] [data-testid="stRadio"] [role="radiogroup"] {gap:5px}
[data-testid="stSidebar"] [data-testid="stRadio"] label {padding:8px 10px;border-radius:8px}
[data-testid="stSidebar"] [data-testid="stRadio"] label:has(input:checked) {background:#dbeafe;color:#133c69}
[data-testid="stMetric"] {border:1px solid #dce5ef;border-radius:13px;padding:17px 19px;background:#fff;box-shadow:0 2px 6px #162c4610}
[data-testid="stMetricValue"] {font-size:1.9rem;font-weight:700;color:#18394f}
[data-testid="stForm"] {border:1px solid #dce5ef;border-radius:14px;padding:22px;background:#fff}
[data-testid="stWidgetLabel"] p {font-weight:600;color:#25465d}
[data-testid="stDataFrame"] {border-radius:10px}
h1,h2,h3 {letter-spacing:-.035em;color:#17324a}
.stButton button[kind="primary"] {border-radius:8px;font-weight:650}
</style>
""",unsafe_allow_html=True)

API="http://127.0.0.1:8000"

def show_invitation(invitation):
    with st.expander("Private candidate access link",expanded=True):
        st.caption("Localhost link · expires in 7 days · keep private.")
        st.code(invitation["candidate_link"],language=None)
        st.write("Expires:",invitation["expires_at"])

def show_checklist(checklist):
    for name in ("mandatory","optional","conditional"):
        if checklist.get(name):
            st.markdown("**"+name.title()+"**")
            for item in checklist[name]:st.write("• "+item)

def agent_status():
    r=staff_get(API+"/agent/status",timeout=20)
    r.raise_for_status()
    return r.json()

def change_agent(enabled):
    r=staff_post(API+"/agent/control",json={"enabled":enabled,"confirm":enabled},timeout=20)
    r.raise_for_status()
    st.rerun()

@st.fragment(run_every="10s")
def render_agent_status():
    try:
        health=check_backend()
        state=agent_status()
        if health.get("database")=="Connected":st.caption("●  Database connected")
        if state["enabled"] and state["worker_recent"]:
            st.success("Automation active")
        elif not state["enabled"]:
            st.warning("Automation paused")
        else:
            st.warning("Worker not recently seen")
        st.caption("Heartbeat: "+str(state.get("heartbeat") or "None"))
        a,b=st.columns(2)
        a.metric("Jobs done",state["counts"].get("Succeeded",0))
        b.metric("Attention",state["counts"].get("Needs review",0)+state["counts"].get("Failed",0))
        st.caption("Gmail: "+("Ready" if state["gmail_enabled"] and state["gmail_token_found"] else "Not configured"))
        with st.expander("Automation controls"):
            if state["enabled"]:
                if st.button("Pause worker",key="global_pause"):change_agent(False)
            else:
                if st.button("Resume authorized test automation",key="global_resume",type="primary"):
                    change_agent(True)
            st.caption("Resuming processes previously authorized test cases. Pausing does not cancel in-flight calls.")
    except requests.RequestException:
        st.error("Backend / worker status unavailable")

if st.session_state.get("nav_request"):
    st.session_state["main_navigation"]=st.session_state.pop("nav_request")
with st.sidebar:
    st.title("BGV Operations")
    st.caption("Recruiter workspace")
    page=st.radio("Navigation",["Dashboard","Create BGV Case","BGV Cases","Monitoring & Reports"],
                  key="main_navigation",label_visibility="collapsed")
    st.divider()
    st.subheader("Agent status")
    st.button("Refresh workspace",key="global_refresh",use_container_width=True)
    render_agent_status()
    st.caption("Local test environment")

st.caption("BACKGROUND VERIFICATION / RECRUITMENT")
try:
    if page=="Dashboard":
        render_dashboard()
    elif page=="Create BGV Case":
        render_company_registration(show_invitation,show_checklist)
    elif page=="BGV Cases":
        render_case_workspace()
    else:
        render_monitoring_panel()
        with st.expander("Advanced / legacy automation controls"):
            if st.checkbox("Open legacy controls",key="legacy_agent_controls"):
                from agent_panel import render_agent_panel
                render_agent_panel()
except requests.RequestException as exc:
    st.error(error_message(exc))
st.divider()
st.caption("Authorized staff · Local test environment")
# PHASE10_INTEGRATION
# PHASE11_INTEGRATION
# PHASE12_INTEGRATION
# PHASE19_INTEGRATION
