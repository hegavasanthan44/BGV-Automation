"""Original-document handoff within the existing recruiter case workspace."""
import streamlit as st
import requests
from staff_auth import staff_get,staff_post
from api_client import error_message
from classification_display import display_observation

BASE="http://127.0.0.1:8000"

def render(cid,section):
    path="/original-vendor/cases/"+cid
    def get(suffix=""):
        r=staff_get(BASE+path+suffix,timeout=40);r.raise_for_status();return r
    def post(suffix,payload=None):
        r=staff_post(BASE+path+suffix,json=payload or {},timeout=60);r.raise_for_status();st.rerun()
    try:
        p=get().json()
        st.caption("Authorized original-document vendor handoff · Independent human verification")
        st.write("**Assigned vendor:**",p["vendor"])
        st.write("**Registered vendor email:**",p["registered_recipient"])
        cols=st.columns(3)
        cols[0].metric("Package",p["stage"])
        cols[1].metric("Vendor items passed",f"{sum(i['state']=='Passed' for i in p['items'])}/{len(p['items'])}")
        cols[2].metric("Invitation",p["invite_status"] or "Not sent")
        if p["closed"]:
            st.success("Background verification record completed by "+str(p["closed_by"]))
        elif p["revoked"]:
            st.warning("Vendor access revoked. Prior downloads cannot be recalled.")
        elif p["grant"] and not p["current"]:
            st.error("Approved snapshot is stale. Vendor access is blocked.")
        elif p["grant"] and p["expired"]:
            st.warning("Vendor link expired. No new email or vendor access.")
        elif p["grant"]:
            st.info("Sharing approved. Vendor invitation and results are tracked automatically.")
        if p["blocker"]:st.warning(p["blocker"])
        if not p["configured_recipient"] and not p["closed"]:
            st.warning("Registered vendor email is blocked. Verify the saved case contacts, original-vendor configuration and any optional administrator recipient restrictions. No file can be shared.")
        if section!="reports" and not p["grant"]:
            if p["can_prepare"] and not p["current"]:
                st.info("The agent prepares a current package automatically. You can also prepare it locally now.")
                if st.button("Prepare vendor package",key="ov_prepare_"+cid):post("/prepare")
            if p["current"] and p["can_prepare"] and p["manifest"]:
                manifest=p["manifest"]
                st.subheader("Review and authorize package")
                st.dataframe([{k:d[k] for k in ("document_type","filename","size_bytes","sha256")} for d in manifest["documents"]],hide_index=True,use_container_width=True)
                st.write("Independent verification checks:",manifest["checks"])
                st.write("Saved AI observations:",manifest["observations"])
                if manifest.get("hr_review"):
                    with st.expander("Current HR comparison notes (outcomes only)"):
                        st.dataframe([{k:n[k] for k in ("document_id","field","outcome")} for n in manifest["hr_review"]],hide_index=True,use_container_width=True)
                with st.expander("Candidate reference fields included in this package"):
                    st.json(manifest["reference_form"])
                st.caption("Approval freezes this exact document inventory and review. Check discrepancies and conditional requirements before sharing. Only the configured registered vendor email receives a private localhost link, not attachments or the access code.")
                with st.form("ov_approve_"+cid+"_"+p["fingerprint"]):
                    authority=st.text_input("Organization's sharing authorization reference",max_chars=200,placeholder="Approved vendor engagement or internal authorization record")
                    note=st.text_area("HR review note",max_chars=500,placeholder="Record reviewed differences, readability, applicable requirements and relevant decisions.")
                    reviewed=st.checkbox("I inspected the current files, AI observations and applicable requirements.")
                    authorized=st.checkbox("I authorize this exact original-document package for this verified vendor and recipient under our approved processing arrangement.")
                    if st.form_submit_button("Authorize vendor sharing",type="primary",disabled=not p["configured_recipient"]):
                        if not (reviewed and authorized and len(authority.strip())>=5 and len(note.strip())>=5):
                            st.error("Complete the authorization reference, review note and both confirmations.")
                        else:post("/approve",{"fingerprint":p["fingerprint"],"recipient":p["configured_recipient"],
                            "authority_reference":authority,"review_note":note,"exact_package_reviewed":True,"authorized_sharing":True})
        if p["grant"]:
            st.write("**Authorized recipient:**",p["approved_to"]," · Approved by:",p["approved_by"])
            st.write("**Signed report request:**",p["signed_status"] or "Not sent")
            if not (p["closed"] or p["revoked"]):
                if not p["automation_ready"]:st.warning("Check worker enrollment, automation, Gmail OAuth and registered recipient configuration.")
                if section!="reports" and p["current"] and p["configured_recipient"] and not p["expired"]:
                    st.write("Vendor link expiry:",p["expires_at"])
                    if st.button("Reveal separate vendor access code",key="ov_code_"+cid):
                        st.code(get("/access-code").json()["code"])
                        st.caption("Provide this separately to the verified vendor. Never include it with the emailed link.")
                if section!="reports":
                    with st.expander("Revoke vendor access"):
                        revoke=st.checkbox("Stop further access and automatic original vendor email.",key="ov_revoke_confirm_"+cid)
                        if st.button("Revoke access",disabled=not revoke,key="ov_revoke_"+cid):post("/revoke",{"confirm_revoke":True})
            if section!="reports":
                st.subheader("Vendor verification results")
                for i in p["items"]:
                    with st.expander(i["label"]+" — "+i["state"]):
                        if i.get("ai_observation") is not None:display_observation(st,i["ai_observation"])
                        st.write("Human vendor result:",i["state"])
                        st.write(i["comment"] or "No comment recorded.")
            if section!="vendor":
                if not p["report"]:st.info("Awaiting the vendor's signed report.")
                else:
                    r=p["report"]
                    st.subheader("Signed report")
                    st.write(r["filename"]);st.caption("SHA-256: "+r["sha256"])
                    cache="ov_report_"+cid+"_"+r["id"]
                    if st.button("Load signed report for inspection",key="ov_load_"+cid):
                        st.session_state[cache]=get("/report").content
                    if cache in st.session_state:
                        st.download_button("Download signed report",st.session_state[cache],r["filename"],mime="application/pdf")
                    if not (p["closed"] or p["revoked"]) and p["all_passed"] and p["current"] and p["signed_status"]=="Sent":
                        inspected=st.checkbox("I inspected this exact signed report, its signature and all vendor responses and authorize case closure.",key="ov_close_ok_"+r["sha256"])
                        if st.button("Complete background verification",disabled=not inspected or cache not in st.session_state,type="primary",key="ov_close_"+cid):
                            post("/close",{"inspected_exact_report":True,"report_id":r["id"],"sha256":r["sha256"]})
        st.caption("Sent means Gmail accepted the email, not confirmed delivery. Uncertain sends are not replayed. This is a localhost portal, accessible only on the authorized workstation.")
    except requests.RequestException as e:
        st.error(error_message(e))
