# Phase 5 — Gmail communication (preview-first local prototype)

This update adds an explicitly confirmed Gmail sending module to the existing recruiter portal. It does not modify candidate records, LangGraph reports or old application files. It cannot address actual candidate/recruiter email addresses; it sends only to a single configured test inbox you own. Use fictional cases only.

## 1. Merge and install
Stop FastAPI and recruiter Streamlit. Back up your local project. Extract the ZIP and merge its contents into your existing project root (pwc-bgv-automation). Activate the virtual environment used by FastAPI:
```powershell
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements-phase5.txt
python -m unittest discover -s tests -p "test_email_content.py" -v
```

## 2. Protect private credentials FIRST
Add these lines to the existing .gitignore BEFORE downloading credentials:
```gitignore
.env
secrets/
credentials.json
token.json
```
Do not commit or share client JSON, refresh tokens, API keys, access links, real documents or real employee data.

Append to your existing .env (do not replace your database or Gemini settings):
```dotenv
GMAIL_TEST_RECIPIENT=your_own_test_inbox@example.com
GMAIL_ENABLE_SEND=false
```
Change the example address to your own controlled test inbox. Leave sending false initially.

## 3. Google Cloud setup
Official quickstart: https://developers.google.com/workspace/gmail/api/quickstart/python
- Open https://console.cloud.google.com/ and choose or create a development project.
- Enable Gmail API in APIs & Services.
- Go to Google Auth Platform: configure Branding, Audience and Data Access. For personal Gmail development use External / Testing and add your own approved Gmail account as a test user. For a managed Workspace account follow organization/admin approval; do not bypass restrictions.
- In Data Access choose only https://www.googleapis.com/auth/gmail.send.
- In Clients create an OAuth client with application type Desktop app. Download the JSON.
- Create the project's secrets folder; save the JSON as secrets/gmail_credentials.json.
- In PowerShell run git check-ignore secrets/gmail_credentials.json to ensure Git ignores it.
- Run the following from the root, in the same Python environment:
```powershell
python -m scripts.authorize_gmail
```
The browser opens Google OAuth. Choose your authorized test sender Gmail account and review the send-only permission. On success secrets/gmail_token.json is created. The authorization script does not send any emails. Check that the token file is ignored with git check-ignore secrets/gmail_token.json.
If OAuth is blocked or expired, check the project's test users, desktop client type and org policy, then authorize again. Never send token files to anyone.

## 4. Register the backend router
In backend/main.py add:
```python
from backend.routes import email as email_routes
```
After app.include_router(workflow.router) add:
```python
app.include_router(email_routes.router)
```
Your existing Base.metadata.create_all creates email_logs when the server starts.

## 5. Add Email Communication to the existing recruiter portal
Open frontend/app.py. Add an import:
```python
from email_panel import render_email_panel
```
Extend its existing sidebar navigation:
```python
page = st.radio("Navigation", ["Dashboard", "Create BGV Case", "View BGV Cases", "Email Communication"])
```
Locate the main try block containing if page == "Dashboard":. Immediately inside that block:
```python
try:
    if page == "Email Communication":
        render_email_panel()

    elif page == "Dashboard":
        # Keep all your existing Dashboard code and remaining elif branches.
```
Change only the existing Dashboard if to elif and add the preceding branch. Do not replace the whole application.

## 6. Run and preview
Terminal 1:
```powershell
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```
Terminal 2:
```powershell
python -m streamlit run frontend/app.py --server.address 127.0.0.1 --server.port 8501
```
The candidate and reviewer portals can continue on 8502/8503.
Open http://127.0.0.1:8501 and choose Email Communication.

Test 1: Create a new fictional case, but do not submit it yet. Copy its private candidate access link. Select that case in Email Communication, Candidate invitation, paste the link into the password input, confirm fictional data and generate preview. With sending disabled, no email can be sent.
Test 2: For the same unsubmitted case (or another fictional draft), upload some but not all required files. Choose Missing document reminder; paste that case's link. Preview should list only missing mandatory labels. An already-finalized case or a case with no missing mandatory categories cannot receive a reminder.
Test 3: Choose an existing submitted fictional case with a LangGraph workflow report. Choose Recruiter review notification; no candidate link is needed. Preview includes only fictional case ID, BGV type, analyzed/difference/missing counts, and localhost review URL.

## 7. Explicitly send to your test inbox
After preview and Gmail OAuth setup have worked, append or change the EXISTING setting to GMAIL_ENABLE_SEND=true in .env. Restart FastAPI and refresh Streamlit (do not duplicate contradictory .env lines). Confirm the test mailbox shown belongs to you. Generate the relevant preview again, confirm the send checkbox, and click Send test email via Gmail ONCE. Check your sender's Gmail Sent folder and your test inbox.
The link works only on the Windows laptop running this prototype, not on other devices. Never send production candidate access links or employee data with this test setup.
Try previewing the same unchanged message again: a duplicate status should be displayed and the button disabled. The database also enforces duplicate protection. If a send outcome is uncertain, check Sent and logs; do not retry, rotate a link just to retry, or delete the reservation to bypass protection.
Disable sending again when finished: GMAIL_ENABLE_SEND=false, restart backend.

## 8. Check PostgreSQL
```sql
SELECT case_id, event, recipient, status, gmail_message_id, created_at
FROM public.email_logs
ORDER BY created_at DESC;
```
- Reserved: send reservation persisted; check Gmail Sent before assuming it was sent.
- Sent: Gmail returned an acceptance identifier; this does not prove delivery or reading.
- Uncertain - inspect Sent: the provider/network outcome is ambiguous. Do not automatically retry.
- No send rows for previews.
The logs do not store full email body, token, link, candidate form data or Gemini extraction values. Recipient is the test inbox.

## Design and limitations
- Composition is deterministic: invitation from mandatory checklist, reminder from currently missing uploaded labels, recruiter review notice from latest LangGraph report. No raw documents, real candidate addresses, CC or BCC are used.
- Human explicitly triggers every message; this is Phase 5A. Automatic sends after case creation, recurring reminders, approved real-recipient mapping, production authentication, hosted links and scheduling are subsequent work. The existing backend remains localhost only.
- Candidate links are bearer credentials; copy from existing recruiter portal. A replacement invalidates earlier links. The API validates token and expiration. The actual private link is included only in a confirmed email to the configured test mailbox; it may persist in Gmail Sent and Inbox. Protect the test mailbox.
- Preview fingerprint detects content changes; server checks valid case/link before reserving a send. An unchanged reminder is blocked once per missing label set; an invitation is blocked once per link; review notice is blocked once per summary. Uncertain provider outcomes require manual reconciliation.
- OAuth scope is send only; cannot read emails programmatically. Credentials are loaded from the local private secrets folder. User authorizes on their laptop. No actual email sent during development of this ZIP.
- Seven deterministic content, URL, duplicate and MIME helper tests passed; full PostgreSQL/Streamlit/Gmail authorized delivery on the laptop still needs testing.
