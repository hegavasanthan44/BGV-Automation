# Phase 10 — Vendor Automation and BGV Closure
Python 3.10 compatible. Additive update to Phases 1–9 (FastAPI, PostgreSQL, Streamlit, LangGraph, Gemini and Gmail). This is a fictional local demonstration, not an official PwC or Matrix system.

## What changes
- Dedicated Vendor Closure recruiter page; independent Vendor Portal at 127.0.0.1:8504.
- Recruiter explicitly configures two owned test inboxes for this case. Candidate invitation and missing-document reminder use the existing Gmail test recipient plus approved CC. Existing older messages remain unchanged; existing Phase 5 cases not enabled for Phase 10 use the old behaviour.
- Phase 7 automatically collects/analyses submitted documents and prepares the vendor handoff. Recruiter reviews the precise manifest and approves sharing once. The same existing worker automatically sends a vendor invitation with a case-scoped private link, CC to the approved test CC inbox. No attachments or real recipient addresses. The vendor downloads the approved archive from the private portal; the original uploaded BGV Form is in the package.
- The vendor records an individual human result and comment for every uploaded document and verification check. AI observations remain separate, and never populate a Passed result. Failed or Needs clarification is not an automated rejection.
- When all checklist items are explicitly Passed, the worker automatically requests a signed report via test email with CC. The vendor uploads a dummy PDF after Gmail acceptance. The recruiter downloads/inspects and explicitly approves closure. The completed case is green in Vendor Closure, counted in the original Dashboard and monitoring pipeline.
- The two new PostgreSQL tables are closure_cases and closure_email_cc. Existing tables, rows and settings are retained; no DROP, delete or migration of old cases. Existing manual handoffs remain unchanged. New vendor emails use existing email_logs and agent_jobs and vendor activity history.
- Scope: localhost, dummy data only. Gmail sends exclusively to the approved configured test inboxes, not the candidate/vendor/recruiter addresses entered on case registration. No actual Matrix integration, no legal/official BGV clearance, no cryptographic signature verification, no employment decision. The report is a simulated sign-off. A private bearer link expires after 7 days; no automatic extension. If revoked/expired or an uncertain message occurs, do not blindly resend or modify the database; inspect local logs. This implementation deliberately uses one grant per fictional case and preserves its evidence; start a fresh dummy case for a repeated end-to-end test. Old Phase 6 manual mutations and Phase 3/4 reruns on an approved Phase 10 snapshot are blocked to preserve review provenance; unaffected cases continue as before.

## Part A — Installation on Windows
1. Stop your existing five terminals/processes (if running): backend, recruiter, candidate, review, worker. Use Ctrl+C in each. Ensure no duplicate process is running.
2. Back up the project folder and PostgreSQL using your normal backup method. Keep secrets private. Make sure backup succeeds before merging.
3. Extract the ZIP. Copy the contents (backend, frontend, scripts, tests, requirements-phase10.txt, README_PHASE10.md) **into your existing project root**, merging folders; do not replace the root or delete existing files. This archive ships only new implementation files. Existing source modifications are applied by the installer.
4. Open PowerShell in project root:
   ```powershell
   cd C:\Users\USER\pwc-bgv-automation
   # Activate your existing virtual environment (if named venv):
   .\venv\Scripts\Activate.ps1
   python --version
   python -m pip install -r requirements-phase10.txt
   python -m scripts.install_phase10
   python -m unittest discover -s tests -p test_phase10_policy.py -v
   python -m scripts.init_agent_secret
   ```
   If environment named .venv use .\.venv\Scripts\Activate.ps1. Keep the earlier environment and packages. Installer validates all source changes before editing and creates a timestamped .phase10_backups folder containing the original modified files. It is idempotent. If it reports an unexpected anchor, stop and provide the exact error; it will not have applied integration edits. Do not overwrite a customized original manually.
5. In your existing .env, keep all database/Gemini settings unchanged. Set these variables exactly once (replace address placeholders with **two inboxes you own**, not employer/candidate/vendor accounts). If you used an owned Gmail test inbox already, preserve it.
   ```
   GMAIL_ENABLE_SEND=true
   GMAIL_TEST_RECIPIENT=your-first-owned-inbox@example.com
   BGV_TEST_CC=your-second-owned-inbox@example.com
   ```
   You must own both inboxes; they must be distinct. The test To inbox simulates candidate and vendor; test CC simulates recruiter. Existing OAuth token is reused, with no additional Gmail permission. If token absent, follow Phase 5 authorization. Do not share .env, OAuth files, link tokens or test package archives.
6. Start FastAPI in one terminal (after activating the environment):
   ```powershell
   python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
   ```
   The existing app lifespan creates the 2 additional tables. Verify /health and check closure_cases + closure_email_cc in pgAdmin (refresh Tables). Do not create/drop tables manually unless your earlier startup logic differs.
7. In separate activated PowerShell terminals in the project root:
   ```powershell
   python -m streamlit run frontend/app.py --server.address 127.0.0.1 --server.port 8501
   python -m streamlit run frontend/candidate_app.py --server.address 127.0.0.1 --server.port 8502
   python -m streamlit run frontend/review_app.py --server.address 127.0.0.1 --server.port 8503
   python -m streamlit run frontend/vendor_app.py --server.address 127.0.0.1 --server.port 8504
   python -m scripts.run_agent
   ```
   Each command runs in its own terminal. The worker is the same single-worker Phase 7 script. If it says another worker is active, do not launch a duplicate; stop old worker cleanly and restart. Always restart both backend and worker after editing .env.

## Part B — Step-by-step tests
Use new fictional cases, with no real documents, personal numbers or vendor addresses. Prefer Intermittent first (5 document labels / 4 verification checks).

### Test 1 — Regression and access
- Sign in to recruiter portal http://127.0.0.1:8501 using your existing Phase 9 recruiter/admin account, check prior cases and monitoring.
- Open vendor portal http://127.0.0.1:8504 without a link; there must be no case list/data.
- Run `python -m scripts.security_smoke` from project root (existing Phase 9 checks). See Phase 9 README for role-specific tests.
- Optional PowerShell:
  ```powershell
  curl.exe -i http://127.0.0.1:8000/vendor-portal/session
  curl.exe -i -H "Authorization: Bearer vendor_invalid" http://127.0.0.1:8000/vendor-portal/session
  curl.exe -i http://127.0.0.1:8000/closure/cases/fake
  ```
  Expect 401; do not supply actual tokens in terminal output.

### Test 2 — Create and enable new case
- In Create BGV Case, register fictional name e.g. Phase10 Test, Test Candidate email candidate@example.com, recruiter@example.com, vendor Matrix, vendor@example.com, Intermittent. These are dummy case labels; mail is never sent to these addresses.
- Go to Vendor Closure, select the new case. Confirm the two displayed test inboxes belong to you, enable Phase 10 **before** enrolling in Autonomous BGV Agent.
- In Autonomous BGV Agent, select the new case, confirm synthetic-only; enable automatic test invitation/reminder/review emails, authorize owned test inbox, authorize replacing the original link (new untouched case). Set reminder delay 1 minute for testing only. Gemini option optional; existing marker restrictions apply. Enroll. Start global automation if paused.
- Check agent job invitation Succeeded, inbox To/CC headers. Only open localhost private link from the test inbox. No manual email click.

### Test 3 — Missing document reminder
- Upload only 1 or 2 mandatory dummy files, save dummy digital form. Do not finalize.
- Wait at least the configured delay; refresh agent history. Gmail inbox receives missing-label reminder automatically; check CC. With unchanged missing set, no duplicate reminder should be sent. Uploading additional mandatory labels changes missing set and permits another reminder after delay.
- Complete remaining files and submit. The agent runs LangGraph automatically, sends review notice, prepares vendor draft; no manual workflow click.

### Test 4 — Approved handoff & vendor link
- Review latest report in 8503 (AI observations are not verification). Review conditional applicability and package. Return to Vendor Closure. Check manifest and confirm human approval, click Approve vendor sharing once. This is the one necessary human sharing authorization, not a manual send.
- Wait for worker; reload. Vendor invitation Sent; agent job vendor_invitation Succeeded. Check To/CC and open private link from your owned inbox. Vendor Portal should show only this case and its items. Confirm synthetic test and download the ZIP. Inspect archive; contains the approved uploaded files incl BGV Form and manifest. No ordinary real attachment is emailed.
- Try direct vendor portal with invalid or candidate token: blocked. Staff accounts are not vendor tokens. Try earlier Vendor Handoff mutations after approval: blocked, because snapshot is frozen.

### Test 5 — Vendor results and clarification
- In Vendor Portal, first mark a document Needs clarification or Failed; save fictional comment. Recruiter refresh should show red/attention, no signed report request.
- Mark it Passed after simulated manual review and write test comment. Save each uploaded document and each verification check independently as Passed with a fictional comment, e.g. "Simulated test inspection complete." Do not use AI to mark any item Passed.
- Refresh recruiter view: green all passed, but no Completed until signed report and recruiter sign-off. Wait for automatic signed_report_request Succeeded. Check inbox and CC. Do not manually send it.

### Test 6 — Signed report
- In PowerShell: `python -m scripts.make_dummy_signed_report`
- In Vendor Portal refresh. Signed PDF upload appears only after every result is Passed and request has been accepted by Gmail. Upload dummy_documents/Fictional_Signed_BGV_Report.pdf, attest test signed PDF. Once saved, results and PDF are frozen. Signature is visibly simulated; no cryptographic validation.
- In Recruiter Vendor Closure, refresh; click Load report for inspection, then Download PDF and inspect signature. Confirm the exact test report, click Complete fictional BGV. This final human sign-off is required.
- Expect BGV COMPLETED green, original dashboard Completed Cases increases by one, monitoring stage BGV completed, email activity and timeline show saved events. Vendor access ends immediately on closure.

### Test 7 — Persistence, duplicate prevention and revocation
- Stop/restart FastAPI and worker. Refresh recruiter portal; closure, outcomes and signed report remain. No duplicate invitation/request on restart; do not retry uncertain/reserved sends.
- Repeat on another new fictional Full case; Full checklist includes 6 verification checks and all uploaded documents. Confirm old Phase 6 cases remain unchanged.
- For a separate new nonclosed test case, authorize then revoke sharing. Old link is denied and no new sends for this grant; if a provider call was already in progress it may finish. A fresh fictional case is required for another run.

## Troubleshooting
- Vendor Closure absent: installer did not apply or Streamlit not restarted.
- Automation not ready: enroll case with automated test emails, start global worker, set GMAIL_ENABLE_SEND=true and both approved distinct owned email addresses, ensure OAuth token exists. Restart backend and worker after config edits.
- No vendor invite: check latest workflow and prepared package, mandatory labels, current approval, enrollment and worker heartbeat. Terminal may show sanitized blocked-task type (OAuth, stale report, etc.). Check recruiter status/email log. A Reserved, Cancelled or Uncertain row blocks automatic replay. Inspect Gmail Sent; use fresh fictional case for testing instead of clearing any log.
- Port 8504 busy: stop wrong server, start vendor_app.py on exactly 8504. Do not run recruiter app on vendor port.
- Earlier phase manual actions blocked for granted case: intentional. Use Phase 10 workflow; review evidence is frozen. A new case is the safe retry path.
- If installer fails: it validates first, no edits applied. Provide error and relevant source snippet. To rollback a successful installer, stop all services and restore original files from the timestamped backup; new tables remain. Do not roll back while running worker. Do not restore an earlier database blindly over new records.
- The package was checked for Python 3.10 syntax and pure helper/installer tests using previous patch sources. Live PostgreSQL/Gmail/Streamlit end-to-end tests must be run on your Windows project; no actual mail or DB writes were made in preparing this patch.
