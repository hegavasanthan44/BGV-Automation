"""Recruiter-side email panel. No automatic real delivery."""
from staff_auth import staff_request
import requests
import streamlit as st
import pandas as pd
from api_client import get_all_cases, get_case, error_message

API = "http://127.0.0.1:8000"
EVENTS = {"Candidate invitation": "invitation", "Missing document reminder": "missing_reminder",
          "Recruiter review notification": "review_notice"}

def api(method, path, **kwargs):
    r = staff_request(method, API + path, timeout=90, **kwargs)
    r.raise_for_status()
    return r.json()

def render_email_panel(case_id=None):
    st.header("Email Communication")
    st.warning("Test mode only. Legacy cases use the original test inbox. Role-enrolled cases use the immutable owned test role addresses.")
    try:
        config = api("GET", "/email/config")
        c1, c2, c3 = st.columns(3)
        c1.metric("Sending", "Enabled" if config["sending_enabled"] else "Disabled")
        c2.metric("OAuth token", "Found" if config["token_file_exists"] else "Missing")
        c3.metric("Recipient mode", "Test only")
        st.write("Configured test inbox:", config.get("test_recipient") or "Not configured")
        if not config.get("test_recipient") and case_id is None:
            st.info("Set GMAIL_TEST_RECIPIENT in .env to your own test inbox, then restart FastAPI.")
            return

        cases = get_all_cases()["cases"]
        if not cases:
            st.info("Register a test case first.")
            return
        by_id = {c["case_id"]: c for c in cases}
        if case_id is not None and case_id not in by_id:
            st.info("Case unavailable for this action.");return
        cid = case_id if case_id is not None else st.selectbox("Select BGV Case", list(by_id),
                          format_func=lambda x: f"{by_id[x]['candidate_name']} | {by_id[x]['bgv_type']} | {x}")
        case = get_case(cid)
        label = st.selectbox("Email template", list(EVENTS), key=f"email_event_{cid}")
        event = EVENTS[label]
        submission = case.get("candidate_submission", {})
        if event == "review_notice":
            st.caption("Uses the latest saved LangGraph review summary. No document contents or personal fields are sent.")
        else:
            if submission.get("submitted"):
                st.info("This case is already submitted. Invitation and missing-document emails are not applicable.")
            elif event == "missing_reminder":
                st.write("Missing mandatory labels:", ", ".join(submission.get("missing_mandatory", [])) or "None")
        link = ""
        if event != "review_notice":
            st.caption("Paste the private candidate link from Create BGV Case or View BGV Cases. If expired/lost, deliberately generate a replacement there; doing so invalidates the previous link.")
            link = st.text_input("Candidate portal link", type="password", key=f"email_link_{cid}")
        fictional = st.checkbox("I confirm this is a fictional test case and the test inbox belongs to me.", key=f"email_fictional_{cid}")
        payload = {"event": event, "candidate_link": link, "synthetic_only": fictional}
        # The saved preview is bound to current inputs; switching cases or templates invalidates it.
        current = (cid, event, link, fictional)
        blocked = (event != "review_notice" and (not link or submission.get("submitted")))
        if st.button("Generate email preview", type="primary", disabled=not fictional or blocked):
            st.session_state.pop("email_preview", None)
            try:
                value = api("POST", f"/email/cases/{cid}/preview", json=payload)
                st.session_state["email_preview"] = {"input": current, "value": value}
            except requests.RequestException as error:
                st.error(error_message(error))
        saved = st.session_state.get("email_preview")
        if saved and saved["input"] == current:
            p = saved["value"]
            st.subheader("Email preview")
            st.text("To: " + p["recipient"])
            if p.get("cc"):
                st.text("CC: " + p["cc"])
            st.text("Subject: " + p["subject"])
            st.text(p["body"])
            if p.get("duplicate_status"):
                st.warning("Duplicate prevented: existing record status is " + p["duplicate_status"])
            confirm = st.checkbox("Send exactly this preview once to the displayed owned test recipients.",
                                  key="email_send_" + p["fingerprint"])
            if st.button("Send test email via Gmail", type="primary",
                         disabled=not (fictional and confirm and config["sending_enabled"] and config["token_file_exists"] and not p.get("duplicate_status"))):
                try:
                    with st.spinner("Sending one test email..."):
                        sent = api("POST", f"/email/cases/{cid}/send", json={
                            **payload, "confirm_send": True, "preview_fingerprint": p["fingerprint"]})
                    st.success("Gmail accepted the message. Check your test inbox.")
                    st.text("Gmail message ID: " + sent["gmail_message_id"])
                    st.session_state.pop("email_preview", None)
                except requests.RequestException as error:
                    st.error(error_message(error))
                    st.caption("Check the communication log and Gmail Sent folder before attempting another send.")
                    st.session_state.pop("email_preview", None)
        st.divider()
        st.subheader("Communication log")
        rows = api("GET", f"/email/cases/{cid}/logs")["logs"]
        if rows:
            st.dataframe(pd.DataFrame(rows)[["event", "recipient", "cc", "status", "gmail_message_id", "created_at"]],
                         hide_index=True, use_container_width=True)
        else:
            st.info("No send records yet. A preview does not send or create a send record.")
    except requests.RequestException as error:
        st.error(error_message(error))
# PHASE10_INTEGRATION
# PHASE18_INTEGRATION
# PHASE19_INTEGRATION
