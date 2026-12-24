# Phase 7 — Autonomous BGV agent orchestration

Additive update for the existing Phase 1–6 project. Python 3.10 compatible. The worker discovers committed database changes every five seconds by default, plans deterministic jobs, and calls the existing LangGraph, Gmail and vendor services. It is not necessary to click Run Workflow, Send Email or Prepare Vendor Handoff for each enrolled case. This is a local, fictional-only prototype; human approval remains necessary for vendor export and official decisions.

## 1. Merge and test

Stop FastAPI, Streamlit and any prior workers. Back up your project. Extract the ZIP and merge contents into C:\Users\USER\pwc-bgv-automation. New files only; do not overwrite backend/main.py and frontend/app.py. Activate your usual virtual environment:
```powershell
.\venv\Scripts\Activate.ps1
python -m unittest discover -s tests -p "test_agent_policy.py" -v
```
No new dependencies are needed beyond Phases 1–6 (SQLAlchemy, FastAPI, python-dotenv, LangGraph, Streamlit, Gmail libraries). A dedicated Python polling worker is used rather than APScheduler to avoid scheduler-version dependencies and duplicate workers inside Uvicorn reload/Streamlit reruns.

## 2. Configure private secret and environment

Ensure your existing .gitignore contains:
```gitignore
.env
secrets/
```
Then from the project root:
```powershell
python -m scripts.init_agent_secret
git check-ignore secrets/agent_link.key
```
The script never prints or replaces the secret. Keep this file private and stable; losing it means old managed links cannot be reproduced. Do not share secret files, URLs or OAuth credentials.

Add/update these lines in existing .env; do not replace your database/Gemini configuration:
```dotenv
AGENT_POLL_SECONDS=5
AGENT_ALLOW_GEMINI=false
GMAIL_ENABLE_SEND=false
```
Start with local mode to test. When you intentionally test automatic email, set EXISTING GMAIL_ENABLE_SEND=true, confirm GMAIL_TEST_RECIPIENT is the one inbox you own and Gmail OAuth authorization is still valid. Restart FastAPI and worker after changing .env. Never configure real candidate or vendor addresses. Gemini is independently optional: enable AGENT_ALLOW_GEMINI=true only for explicitly consented fictional documents with the Phase 3 marker checks; no form or files sent, up to 3 selected previously unreviewed document texts. Phase 3 falls back to local results on quota/network errors. Without it, use local extraction/rules through LangGraph.

## 3. Backend registration

Add to backend/main.py with your other router imports:
```python
from backend.routes import agent
```
Below existing include_router lines add:
```python
app.include_router(agent.router)
```
Startup creates agent_control, agent_enrollments, agent_jobs via your existing Base.metadata.create_all. No existing schema changes.

## 4. Recruiter navigation

In frontend/app.py add:
```python
from agent_panel import render_agent_panel
```
Add "Autonomous Agent" to existing page list:
```python
page = st.radio("Navigation", ["Dashboard", "Create BGV Case", "View BGV Cases", "Email Communication", "Vendor Handoff", "Autonomous Agent"])
```
Inside the existing main try/if/elif block, immediately after the Vendor Handoff branch:
```python
    elif page == "Vendor Handoff":
        render_vendor_panel()

    elif page == "Autonomous Agent":
        render_agent_panel()
```
Keep all other branches and Dashboard code as-is.

## 5. Start four terminals

Terminal 1 (FastAPI, start first):
```powershell
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```
Terminal 2 (recruiter portal):
```powershell
python -m streamlit run frontend/app.py --server.address 127.0.0.1 --server.port 8501
```
Terminal 3 (candidate portal):
```powershell
python -m streamlit run frontend/candidate_app.py --server.address 127.0.0.1 --server.port 8502
```
Terminal 4 (worker; same environment):
```powershell
python -m scripts.run_agent
```
Optional review portal on 8503:
```powershell
python -m streamlit run frontend/review_app.py --server.address 127.0.0.1 --server.port 8503
```
Open recruiter > Autonomous Agent. Automation begins paused on first install. Worker should show Recently seen after refresh; heartbeat is an indication only, can be delayed by long work. The worker doesn't depend on keeping Streamlit open. Keep FastAPI/PostgreSQL/worker running. The persisted enable flag survives a normal restart; pause before shutdown if you do not want processing to resume. Only one worker per database can acquire the PostgreSQL advisory lock.

## 6. First test: automatic local workflow
1. Create a fresh fictional Intermittent case from the existing recruiter page. Retain its private candidate link locally.
2. Autonomous Agent: select the case, confirm fictional data, leave automatic email and Gemini off, click Enroll fictional case. This initial enrollment is a one-time case-level safety gate; no existing link is rotated if email is off. Click Start automation after confirming fictional scope.
3. Open original candidate link on your laptop, save the fictional digital form, upload all five dummy mandatory categories, and submit. Do NOT run LangGraph or document review manually.
4. Refresh agent monitor after a few seconds. Job workflow should appear Running then Succeeded. The separate worker discovers submitted cases after the commit.
5. Next eligible task vendor_prepare should succeed. Open document review portal; verify latest workflow result saved and human review required. Open Vendor Handoff; stage Prepared with automatically generated draft (no manual Prepare button needed).
6. The agent stops short of package approval, export and manual handoff. No official case decision.

## 7. Second test: end-to-end automatic Gmail + workflow
1. Pause automation. Confirm test inbox ownership and set GMAIL_ENABLE_SEND=true. Restart backend and worker; if OAuth expired use existing scripts.authorize_gmail. Keep AGENT_ALLOW_GEMINI=false initially.
2. Register a NEW untouched fictional case (not an existing partial or invitation-sent case). Important: the ordinary Phase 2 private link was stored as a hash and cannot be recovered. For auto-email enrollment only, the agent replaces this unused link once with a managed link. The old URL becomes invalid. It is not automatically rotated or renewed after that.
3. In Autonomous Agent select the new case. Confirm fictional data, automatic emails, owned inbox, and consent to replace original link. For quick test set reminder delay to 1 minute (production-like default 1440 minutes = 24h). Enroll once and Start automation. Enrollment fixes the policy; options cannot be changed for that case in Phase 7. If you chose wrong, pause it and use a fresh test case.
4. Without going to Email Communication, wait for invitation job Succeeded and verify actual inbox delivery. Use the new link from that email on YOUR laptop. Never paste its token into chat.
5. Save form, upload a subset of mandatory files, leave unsubmitted. After delay, check automatic reminder in inbox. Only currently missing categories appear. Same set won't send again; new sets may trigger another message after the minimum delay between accepted reminders. Phase 5 duplicate reservation also applies. Avoid manually sending while automation is running.
6. Upload remaining mandatory files and submit. No invitation/reminder is eligible after submission. Workflow starts automatically; review_notice and vendor_prepare follow when report is current. Check review summary in test inbox and verify Prepared in vendor panel. No real Matrix contact.
7. The existing emailed localhost URL works only on your laptop. If it expires, gets manually replaced, or the agent secret is lost, automatic invitation/reminder is no longer eligible; dashboard shows link state. Do not rotate a link to retry a delivery. For a failed/uncertain email, pause case, inspect communication log and Gmail Sent before action. Do not reset/delete reservations.

## 8. Additional test cases
- Non-enrolled case: no agent jobs.
- Pause global or individual case: no new work starts; any currently running work may finish. Resume continues eligible queued work; not a cancel button.
- Restart: job records retained; completed actions do not rerun for unchanged contexts. A job in Running at unexpected worker shutdown becomes Needs review next worker start. No automatic blind replay.
- One worker lock: launching a second terminal with run_agent exits because a worker already holds the lock.
- Local failure retry: one retry after 30s for pure local workflow (Gemini not approved) or vendor preparation. No automatic retry for email, Gemini-enabled workflow, or interrupted external calls. Needs review is terminal for this specific job context; resolve manually using the existing module; do not bypass or delete logs. New genuinely changed input may yield a new job.
- If test recipient changes or Gmail disabled, no new automated mail; approved address remains fixed at enrollment. Uncertain/reserved emails block new automation for that event type until manually resolved (no reconciliation UI in this version).
- Approval remains valid only for current Phase 6 manifest. Worker does not approve packages; rerunning reviews can require fresh approval.
- Optional Gemini test: start a new fictional case with correctly marked synthetic dummy docs (Phase 3), set AGENT_ALLOW_GEMINI=true before starting worker and check the enrollment opt-in; latest workflow report provider can show Gemini + local comparison. Quota failures fall back local, not blindly retried.

## 9. PostgreSQL verification

```sql
SELECT * FROM agent_control;
SELECT case_id, enabled, email_allowed, gemini_allowed, reminder_minutes
FROM agent_enrollments ORDER BY created_at DESC;
SELECT case_id, action, state, attempts, detail, updated_at
FROM agent_jobs ORDER BY created_at DESC;
```

## 10. Design boundaries

- Only explicitly enrolled fictional cases are processed. Case creation and candidate uploads still need user input; a one-time enrollment is required. No automatic enrollment of real or existing cases. Existing candidate form and recruiter portal untouched.
- Background database polling observes submission and missing-document state; no explicit webhooks, no APScheduler, no automatic sending to actual addresses. Persistent idempotency keys and Phase 5 reservations prevent repeated jobs/sends. Invitation once per managed link; reminders once per distinct missing set, plus cooldown; review notice once per meaningful summary. No Gmail read/response automation.
- Link secret and nonce derive an unpredictable managed bearer token; only hash in candidate_access, nonce in enrollment, secret in private filesystem. No bearer token, raw candidate data, extracted text or credentials in agent job records. Private token does appear in intended test email and is not a production access design.
- Human approval is a local checkbox, not authentication. Keep services on 127.0.0.1. Production needs real authentication, RBAC, approved data handling and vendor channels, deletion/retention policy, secure deployment, monitoring and actual templates. No job may make clearance, rejection or employment decisions.
- Fifteen deterministic policy tests and Python compilation passed in the development environment. Full FastAPI/PostgreSQL/Streamlit integration, actual authorized Gmail and Gemini testing must be performed on your Windows machine. No live messages were sent in creating this ZIP.

After testing, pause automation, stop worker, and restore GMAIL_ENABLE_SEND=false and AGENT_ALLOW_GEMINI=false; restart backend before further local use.
