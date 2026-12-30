"""Independent localhost vendor portal, no staff login or cross-case list."""
import requests
import hashlib
import json
from classification_display import display_observation
import streamlit as st

st.set_page_config(page_title="BGV Vendor Portal",page_icon="📋",layout="wide")
BASE="http://127.0.0.1:8000/vendor-portal"
st.title("BGV Vendor Portal")
if "token" in st.query_params:
    st.session_state.clear()
    st.session_state["vendor_token"]=st.query_params["token"]
    st.session_state["original_vendor"]=st.query_params.get("mode")=="original"
    st.query_params.clear()
if st.sidebar.button("Exit vendor session"):
    st.session_state.clear();st.query_params.clear();st.rerun()
if "vendor_token" not in st.session_state:
    mode=st.radio("Access type",["Fictional test","Authorized original documents"])
    token=st.text_input("Private vendor access token",type="password",max_chars=60)
    if st.button("Open private case") and token:
        st.session_state["vendor_token"]=token.strip();st.session_state["original_vendor"]=mode=="Authorized original documents";st.rerun()
    st.info("Open the private localhost link from your vendor invitation.")
    st.stop()

original=st.session_state.get("original_vendor",False)
if original:
    st.caption("Authorized vendor review · Human-entered results")
    st.warning("Confidential documents. Access only for the agreed verification purpose.")
    code=st.text_input("Separate recruiter-issued access code",type="password",max_chars=43,key="original_vendor_code")
    if not code:st.stop()
else:
    st.caption("Vendor Verification Portal · Human-entered results · Test environment")
    st.warning("Synthetic test documents only. Never enter real verification results or employee information.")
    code=""
def call(method,path,**kwargs):
    r=requests.request(method,BASE+path,headers={"Authorization":"Bearer "+st.session_state["vendor_token"],"X-BGV-Vendor-Code":code},
                       timeout=45,allow_redirects=False,**kwargs)
    if not r.ok or 300<=r.status_code<400:
        try: detail=r.json().get("detail","Request blocked.")
        except Exception:detail="Request blocked."
        if r.status_code==401:st.session_state.clear()
        st.error(detail);st.stop()
    return r

try:
    st.button("Refresh vendor case")
    p=call("GET","/session").json()
    if bool(p.get("original_vendor_mode"))!=original:
        st.session_state.clear();st.error("Incorrect access mode. Open the invitation link again.");st.stop()
    st.subheader(p["case_id"])
    st.caption("Private access expires: "+str(p["expires_at"]))
    st.metric("Human vendor items passed",f"{sum(i['state']=='Passed' for i in p['items'])}/{len(p['items'])}")
    ok=st.checkbox("I am authorized to inspect these confidential documents for independent verification." if original else "I am simulating the vendor and will use only fictional data.")
    if st.button("Prepare approved ZIP",disabled=not ok):
        st.session_state["vendor_package"]=call("GET","/package").content
    if ok and "vendor_package" in st.session_state:
        st.download_button("Download approved package",st.session_state["vendor_package"],"Vendor_Package.zip" if original else "Vendor_Package_TEST.zip",mime="application/zip")
    if original and ok:
        with st.expander("Approved candidate reference form"):
            st.json(p.get("reference_form",{}))
    if ok and "fictional_candidate_form" in p:
        with st.expander("Approved Candidate Form"):
            st.json(p["fictional_candidate_form"])
    st.subheader("Document and verification checklist")
    for i in p["items"]:
        status=i["state"]
        if status=="Passed":st.success(i["label"]+" — Passed")
        elif status in ("Failed","Needs clarification"):st.error(i["label"]+" — "+status)
        else:st.info(i["label"]+" — Pending")
        with st.expander("Details: "+i["label"]):
            if i["ai_observation"] is not None:
                st.caption("AI extraction observations only — not proof of authenticity.")
                st.write("Provider:",i["provider"]);display_observation(st,i["ai_observation"])
            if p["report"]:
                st.write("Vendor comment:",i["comment"])
            else:
                states=["Pending","Passed","Failed","Needs clarification"]
                with st.form("vendor_item_"+i["id"]):
                    state=st.selectbox("Human vendor result",states,index=states.index(status))
                    note=st.text_area("Vendor Verification Comment",value=i["comment"],max_chars=500)
                    if st.form_submit_button("Save vendor result",disabled=not ok):
                        call("POST","/item",json={"synthetic_only":not original,"original_authorized":original,"item_id":i["id"],"state":state,"comment":note})
                        st.rerun()
    if p["all_passed"]:
        st.success("All checklist items are recorded as Passed. Signed report and recruiter approval are required.")
    # A cached unsigned draft is tied to this session, case and exact saved items.
    # Changes to the result list invalidate it on the next authenticated refresh.
    draft_key=hashlib.sha256(json.dumps([p["case_id"],original,p["items"]],sort_keys=True,
                                    ensure_ascii=False,separators=(",",":")).encode("utf-8")).hexdigest()
    cached=st.session_state.get("vendor_unsigned_report")
    if cached and (cached.get("key")!=draft_key or not p["all_passed"] or p["report"]):
        st.session_state.pop("vendor_unsigned_report",None)
    if p["all_passed"] and not p["report"]:
        st.subheader("Generate BGV report")
        st.caption("Create an unsigned PDF from your saved verification results and remarks. Inspect it, add the actual authorized vendor signature and upload the signed PDF below when requested.")
        if st.button("Generate BGV Report",disabled=not ok,type="primary",key="generate_vendor_report"):
            r=call("GET","/generated-report")
            st.session_state["vendor_unsigned_report"]={"key":draft_key,"data":r.content}
        cached=st.session_state.get("vendor_unsigned_report")
        if ok and cached and cached.get("key")==draft_key:
            st.download_button("Download unsigned BGV report",cached["data"],
                p["case_id"]+("_UNSIGNED_BGV.pdf" if original else "_UNSIGNED_TEST_BGV.pdf"),
                mime="application/pdf",key="download_vendor_report")
            st.info("Sign the downloaded report outside the application, then submit the signed version. The system does not apply a signature.")
    if p["report"]:
        st.success("Signed PDF saved. Waiting for recruiter inspection." if original else "Signed test PDF saved. Waiting for recruiter inspection.")
    elif p["all_passed"] and p["signed_requested"]:
        st.subheader("Upload signed BGV report" if original else "Upload signed BGV test report")
        file=st.file_uploader("Signed BGV Report PDF (maximum 10 MiB)",type=["pdf"])
        attestation=st.checkbox("I attest this PDF is the signed vendor report for this case." if original else "I attest this PDF represents a signed test vendor report.")
        if st.button("Submit signed report" if original else "Submit signed test report",disabled=not(ok and attestation and file)):
            if file.size>10*1024*1024:st.error("File too large.");st.stop()
            call("POST","/signed-report",data={"synthetic_only":str(not original).lower(),"original_authorized":str(original).lower(),"signed_attestation":"true"},
                 files={"file":(file.name,file.getvalue(),"application/pdf")})
            st.rerun()
    elif p["all_passed"]:
        st.info("Waiting for the worker to request the signed report via Gmail." if original else "Waiting for the worker to request the signed test report via Gmail.")
except requests.RequestException:
    st.error("Unable to reach local backend. Check FastAPI on port 8000.")
# PHASE11_INTEGRATION
# PHASE13_INTEGRATION
# PHASE19_INTEGRATION
