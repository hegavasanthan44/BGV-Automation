"""Streamlit server-side staff session; token is never displayed or stored in URL/cookie."""
from urllib.parse import urlsplit
import requests
import streamlit as st

BASE="http://127.0.0.1:8000"
TOKEN_KEY="_staff_session_token"
def staff_request(method,url,**kwargs):
    parts=urlsplit(url)
    if (parts.scheme,parts.netloc)!=("http","127.0.0.1:8000") or parts.fragment:
        raise ValueError("Staff API calls must stay on the configured local backend.")
    headers=dict(kwargs.pop("headers",{}) or {})
    # Candidate calls must keep their explicit Phase 2 bearer token.
    if not parts.path.startswith("/candidate/") and parts.path not in ("/auth/login","/health","/"):
        token=st.session_state.get(TOKEN_KEY)
        if token:headers["Authorization"]="Bearer "+token
    kwargs["allow_redirects"]=False
    result=requests.request(method,url,headers=headers,**kwargs)
    if 300<=result.status_code<400:
        raise requests.HTTPError("Unexpected API redirect",response=result)
    return result

def staff_get(url,**kwargs):return staff_request("GET",url,**kwargs)
def staff_post(url,**kwargs):return staff_request("POST",url,**kwargs)
def staff_put(url,**kwargs):return staff_request("PUT",url,**kwargs)
def staff_delete(url,**kwargs):return staff_request("DELETE",url,**kwargs)
def staff_patch(url,**kwargs):return staff_request("PATCH",url,**kwargs)

def _clear():
    # Clear private links, generated archive bytes and all prior-user widget/cache values.
    st.session_state.clear()
    st.query_params.clear()

def require_staff(allowed_roles):
    token=st.session_state.get(TOKEN_KEY)
    if not token:
        st.title("BGV Staff Login")
        st.caption("Test environment · Authorized staff only")
        with st.form("staff_login",clear_on_submit=True):
            username=st.text_input("Username",max_chars=64)
            password=st.text_input("Password",type="password",max_chars=128)
            submitted=st.form_submit_button("Sign in",type="primary")
        if submitted:
            try:
                r=staff_post(BASE+"/auth/login",json={"username":username,"password":password},timeout=30)
                if r.status_code==429:
                    st.error("Too many login attempts. Wait before trying again.")
                elif r.status_code!=200:
                    st.error("Sign-in failed. Check credentials or local backend availability.")
                else:
                    data=r.json()
                    _clear()
                    st.session_state[TOKEN_KEY]=data["access_token"]
                    st.rerun()
            except requests.RequestException:
                st.error("Cannot reach the local authentication backend.")
        st.stop()
    try:
        r=staff_get(BASE+"/auth/me",timeout=15)
        if r.status_code==401:
            _clear();st.rerun()
        if r.status_code!=200:
            st.error("Session verification unavailable. No staff data displayed.");st.stop()
        user=r.json()
    except requests.RequestException:
        st.error("Cannot verify staff session. Check FastAPI.");st.stop()
    with st.sidebar:
        st.write("Signed in:",user["username"])
        st.caption("Role: "+user["role"])
        if st.button("Sign out",key="_staff_logout"):
            try:
                response=staff_post(BASE+"/auth/logout",timeout=15)
                if response.status_code not in (200,401):
                    st.error("Server logout failed. Session is still held; retry.");st.stop()
            except requests.RequestException:
                st.error("Cannot reach backend to revoke session. Retry after it is available.");st.stop()
            _clear();st.rerun()
    if user["role"] not in allowed_roles:
        st.error("Your role is not authorized for this portal.")
        st.info("Reviewer accounts use the review portal at http://127.0.0.1:8503.")
        st.stop()
    if user["role"]=="recruiter" and "reviewer" in allowed_roles:
        st.caption("Recruiter access: review observations are readable; changes require a reviewer/admin.")
    if user["role"]=="admin":
        with st.sidebar.expander("Security activity"):
            if st.button("Load recent audit events",key="_audit_load"):
                try:
                    res=staff_get(BASE+"/auth/audit",timeout=20);res.raise_for_status()
                    st.session_state["_audit_rows"]=res.json()["events"]
                except requests.RequestException:
                    st.error("Unable to load security activity.")
            if "_audit_rows" in st.session_state:
                st.dataframe(st.session_state["_audit_rows"],hide_index=True,use_container_width=True)
    return user
# PHASE19_INTEGRATION
