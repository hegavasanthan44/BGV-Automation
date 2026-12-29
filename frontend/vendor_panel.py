"""Recruiter-side local vendor handoff workspace."""
from staff_auth import staff_request
import pandas as pd
import requests
import streamlit as st
from api_client import get_all_cases, get_case, error_message

API = "http://127.0.0.1:8000"
STATES = ["Pending", "Requested", "Response received", "Needs clarification"]

def call(method, path, binary=False, **kwargs):
    r = staff_request(method, API + path, timeout=90, **kwargs)
    r.raise_for_status()
    return r.content if binary else r.json()

def render_vendor_panel(case_id=None):
    st.header("Vendor Handoff")
    st.caption("Recruiter workspace · Matrix / configured vendor · Manual email process")
    st.warning("Fictional test data only. This module never sends vendor email or contacts Matrix. No official template or verification decision.")
    try:
        cases = get_all_cases()["cases"]
        if not cases:
            st.info("Create a fictional case first.")
            return
        by_id = {c["case_id"]: c for c in cases}
        if case_id is not None and case_id not in by_id:
            st.info("Case unavailable for this action.");return
        cid = case_id if case_id is not None else st.selectbox("BGV case", list(by_id),
            format_func=lambda x: f'{by_id[x]["candidate_name"]} | {by_id[x]["bgv_type"]} | {x}', key="vendor_case")
        case = get_case(cid)
        base = f"/vendor/cases/{cid}"
        payload = call("GET", base)
        handoff = payload["handoff"]
        a,b,c = st.columns(3)
        a.metric("Vendor", str(case["vendor_name"]))
        b.metric("BGV type", case["bgv_type"])
        c.metric("Handoff stage", handoff["stage"] if handoff else "Not prepared")
        st.button("Refresh vendor workspace", key="vendor_refresh")
        synthetic = st.checkbox("I confirm this case, documents and report are fictional test data.", key="vendor_synthetic_"+cid)
        consent = {"synthetic_only": synthetic}
        if not case.get("candidate_submission", {}).get("submitted"):
            st.info("Finalize the candidate submission and run LangGraph before preparing a vendor handoff.")
            return
        if not handoff or handoff["stage"] in ("Prepared", "Approved"):
            if st.button("Prepare / refresh vendor handoff", type="primary", disabled=not synthetic):
                call("POST", base+"/prepare", json=consent)
                st.session_state.pop("vendor_package", None)
                st.rerun()
        if not handoff:
            st.info("Prepare the handoff to generate a draft and document inventory from the latest LangGraph report.")
            return
        manifest = handoff["manifest"]
        digest = handoff["fingerprint"]
        obs = manifest["observations"]
        x,y,z = st.columns(3)
        x.metric("Documents analyzed", f'{obs["analyzed_documents"]}/{obs["total_documents"]}')
        y.metric("Documents with differences", obs["difference_count"])
        z.metric("Manual inspection", obs["inspection_count"])
        st.caption("These are document observations, not official verification results.")
        st.subheader("Package inventory")
        st.dataframe(pd.DataFrame(manifest["documents"])[["document_type","filename","size_bytes"]],
                     hide_index=True, use_container_width=True)
        if obs.get("conditional_for_human_review"):
            st.info("Conditional labels to review: "+", ".join(obs["conditional_for_human_review"]))
        st.subheader("Editable vendor email draft")
        st.caption("Copy and edit outside this prototype if needed. For testing, use only your own test inbox; do not contact a real vendor.")
        st.text_area("Subject", handoff["draft"]["subject"], key="vendor_subject_"+digest)
        st.text_area("Email body", handoff["draft"]["body"], height=310, key="vendor_body_"+digest)
        if handoff["stage"] in ("Prepared","Approved"):
            st.subheader("Human approval")
            reviewed = st.checkbox("I inspected the latest report, conditional requirements and package contents; approve fictional test export only.", key="vendor_reviewed_"+digest)
            confirm = {**consent, "manifest_fingerprint": digest, "human_reviewed": reviewed}
            if handoff["stage"] == "Prepared":
                if st.button("Approve test handoff", disabled=not (synthetic and reviewed), type="primary"):
                    call("POST", base+"/approve", json=confirm)
                    st.rerun()
            else:
                if st.button("Generate test ZIP", disabled=not (synthetic and reviewed)):
                    data = call("POST", base+"/package", json=confirm, binary=True)
                    st.session_state["vendor_package"] = (cid,digest,data)
                saved = st.session_state.get("vendor_package")
                if saved and saved[:2] == (cid,digest) and synthetic and reviewed:
                    st.download_button("Download fictional document package", saved[2],
                        file_name=cid+"_TEST.zip", mime="application/zip")
                st.caption("Generating a ZIP does not send an email. Simulate the manual handoff locally, or test using only an inbox you own.")
                ref = st.text_input("Fictional vendor reference (optional)", max_chars=120, key="vendor_ref_"+cid)
                manual = st.checkbox("I completed a fictional manual handoff test; record this action only.", key="vendor_manual_"+digest)
                if st.button("Record manual test handoff", disabled=not (synthetic and reviewed and manual)):
                    call("POST", base+"/record-handoff", json={**consent, "manifest_fingerprint":digest,
                        "manual_handoff_confirmed":manual, "vendor_reference":ref})
                    st.session_state.pop("vendor_package", None)
                    st.rerun()
        else:
            st.session_state.pop("vendor_package", None)
            st.subheader("Vendor verification tracking")
            st.write("Vendor reference:", handoff["vendor_reference"] or "Not entered")
            checks = handoff["checks"]
            if checks:
                st.dataframe(pd.DataFrame(checks), hide_index=True, use_container_width=True)
                names = [r["check_name"] for r in checks]
                check = st.selectbox("Verification category", names, key="vendor_check_"+cid)
                current = next(r for r in checks if r["check_name"] == check)
                state = st.selectbox("Tracking status", STATES, index=STATES.index(current["state"]),
                    key=f"vendor_status_{cid}_{check}")
                note = st.text_area("Fictional observation / note", max_chars=500, value=current["note"],
                    key=f"vendor_note_{cid}_{check}")
                if st.button("Save tracking observation", disabled=not synthetic):
                    call("POST", base+"/check", json={**consent, "check_name":check, "state":state, "note":note})
                    st.rerun()
                pending = [r["check_name"] for r in checks if r["state"] != "Response received"]
                if pending:
                    st.subheader("Follow-up draft")
                    st.text_area("Copyable fictional follow-up", "Fictional test only.\nCase: "+cid+
                        "\nPlease simulate a response for:\n"+"\n".join("- "+p for p in pending), height=180)
            st.subheader("Vendor response report")
            st.caption("Upload a dummy PDF (up to 10 MiB). The file is stored locally; no authenticity or clearance decision is made.")
            report = st.file_uploader("Fictional report PDF", type=["pdf"], key="vendor_report_"+cid)
            if st.button("Save vendor report", disabled=not (synthetic and report is not None)):
                call("POST", base+"/reports", data={"synthetic_only":"true"},
                     files={"file":(report.name, report.getvalue(), "application/pdf")})
                st.rerun()
            if payload["reports"]:
                st.dataframe(pd.DataFrame(payload["reports"])[["filename","size_bytes","created_at"]],
                             hide_index=True, use_container_width=True)
                rids = {r["report_id"]:r["filename"] for r in payload["reports"]}
                rid = st.selectbox("Report to retrieve", list(rids), format_func=lambda k:rids[k])
                if st.button("Retrieve report for human review", disabled=not synthetic):
                    st.session_state["vendor_report_bytes"] = (cid,rid,call("POST",base+f"/reports/{rid}/download",json=consent,binary=True))
                saved = st.session_state.get("vendor_report_bytes")
                if saved and saved[:2] == (cid,rid) and synthetic:
                    st.download_button("Download stored report",saved[2],file_name=rids[rid],mime="application/octet-stream")
            st.info("Vendor responses and individual check states are recorded for human review. The case is not cleared or closed automatically.")
        st.subheader("Vendor activity history")
        if payload["events"]:
            st.dataframe(pd.DataFrame(payload["events"])[["created_at","event","details"]], hide_index=True, use_container_width=True)
        else:
            st.caption("No recorded activity.")
    except requests.RequestException as exc:
        st.error(error_message(exc))
