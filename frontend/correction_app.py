"""Separate private candidate correction session. No regular candidate form edits."""
import requests
import streamlit as st
st.set_page_config(page_title="Candidate Document Correction",page_icon="📄",layout="centered")
BASE="http://127.0.0.1:8000/correction-portal"
st.title("Candidate Correction Portal")
st.caption("Fictional test only · One requested document · Private session (document or form field)")
st.warning("Never upload real personal or employment documents.")
if "token" in st.query_params:
    raw=st.query_params["token"]
    st.session_state.clear();st.session_state["correction_token"]=raw;st.query_params.clear()
if st.sidebar.button("Exit correction session"):
    st.session_state.clear();st.query_params.clear();st.rerun()
if st.session_state.get("correction_completed"):
    st.success("Correction received. The test agent will rerun the review. This private link is closed.")
    st.stop()
if "correction_token" not in st.session_state:
    token=st.text_input("Private correction token",type="password",max_chars=80)
    if st.button("Open correction request") and token:
        st.session_state["correction_token"]=token.strip();st.rerun()
    st.info("Open the private link from the fictional correction email.")
    st.stop()
def call(method,path,**kwargs):
    r=requests.request(method,BASE+path,headers={"Authorization":"Bearer "+st.session_state["correction_token"]},
                       allow_redirects=False,timeout=45,**kwargs)
    if not 200<=r.status_code<300:
        try:detail=r.json().get("detail","Request blocked.")
        except Exception:detail="Request blocked."
        if r.status_code==401:st.session_state.clear()
        st.error(detail);st.stop()
    return r
try:
    p=call("GET","/session").json()
    st.write("Case:",p["case_id"])
    st.subheader(p["document_type"])
    if p.get("kind")!="form":st.write("Original file:",p["original_filename"])
    st.write("Reason:",p["reason"])
    st.caption("Expires: "+p["expires_at"])
    if p.get("kind")=="form":
        st.write("Authorized field:",p["field_label"])
        st.write("Saved form value:",p["saved_value"])
        value=st.text_input("Correct fictional value",value=p["saved_value"],max_chars=1000)
        ok=st.checkbox("I confirm this fictional correction is accurate and changes only the authorized field.")
        if st.button("Submit form correction",disabled=not(ok and value.strip() and value.strip()!=p["saved_value"]),type="primary"):
            call("POST","/replacement",data={"synthetic_only":"true","form_value":value})
            st.session_state.clear();st.session_state["correction_completed"]=True;st.rerun()
        st.stop()
    file=st.file_uploader("Upload the correct fictional file",type=["pdf","docx","jpg","jpeg","png"])
    ok=st.checkbox("This is a fictional replacement document for the requested category.")
    if st.button("Submit replacement",disabled=not(ok and file),type="primary"):
        if file.size>10*1024*1024:st.error("Maximum 10 MiB.");st.stop()
        call("POST","/replacement",data={"synthetic_only":"true"},
             files={"file":(file.name,file.getvalue(),file.type or "application/octet-stream")})
        st.session_state.clear();st.session_state["correction_completed"]=True;st.rerun()
except requests.RequestException:
    st.error("Cannot reach the localhost backend on port 8000.")
# PHASE17_INTEGRATION
