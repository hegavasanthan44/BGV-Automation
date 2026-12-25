# PWC BGV Automation Agent — mentor installation guide

**Scope:** Phases 1–11.1, fictional local demonstration only. This guide assumes the complete merged project from GitHub, with the demo launcher and delivery tools included, and a fresh Windows computer. No previous cases or credentials are transferred. This is not an official PwC or Matrix integration.

## 1. Prepare the computer

Install Python (3.10 is the version used in the original successful test) and PostgreSQL, including pgAdmin if preferred. Administrator/IT authorization may be needed on an organizational device. VS Code and Git are optional. Use Python with a valid available interpreter; OCR via Tesseract is optional. Do not expose the local ports on a corporate or public network.

Download the latest GitHub repository ZIP, extract it and enter the folder containing `backend`, `frontend`, `scripts`, `tests` and the requirements files. Merge the two files from this handover ZIP into that root. Do not replace a pre-existing private .env or database.

## 2. Install dependencies in an isolated environment

From PowerShell in the project folder, check:

```powershell
python --version
Test-Path .\backend\main.py
Test-Path .\scripts\run_demo.py
Test-Path .\requirements-all.txt
```

Use the same Python version as the original test where possible. All three file checks should be True. If requirements-all.txt was not committed, create it with these lines (keep all referenced files):

```text
-r requirements.txt
-r requirements-phase2.txt
-r requirements-phase3.txt
-r requirements-gemini.txt
-r requirements-phase4.txt
-r requirements-phase5.txt
-r requirements-phase8.txt
-r requirements-phase10.txt
-r requirements-phase11.txt
```

Create a virtual environment and use its interpreter directly (this avoids PowerShell activation policy issues):

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-all.txt
.\.venv\Scripts\python.exe -m pip check
```

If the install fails, stop, retain the error, and resolve the Python version or package conflict before launching. Do not reinstall in the global interpreter or remove dependency constraints at random.

## 3. Create a fresh local PostgreSQL database

Keep PostgreSQL running. In pgAdmin, connect to the local server using the mentor's own installation administrator account. The password used for PostgreSQL administration does not need to be placed in the app.

1. Right-click **Login/Group Roles** under the local server > Create > Login/Group Role.
2. Set the name to `bgv_app`. Under Definition, choose a new unique private password; use a password manager. Under Privileges, enable **Can login?**. Do not enable superuser or elevated server privileges.
3. Right-click **Databases** > Create > Database. Set database name `pwc_bgv_db` and owner `bgv_app`.
4. Save and verify the service is listening at host 127.0.0.1, port 5432 (or update the template to the actual local port).

Use a fresh database. If a role/database with that name already exists, do not reset, overwrite or drop it; use a different fresh name and update the environment file. The application requires permission to create its tables in the database's intended schema; ownership normally provides this on a fresh install. If the server's customized privileges deny creation, have the PostgreSQL administrator grant the required schema usage/create access, not superuser privileges. The backend initializes its registered tables at startup; no old database backup is necessary.

## 4. Configure the private local environment

In the project root, copy the template ONLY if there is no existing .env:

```powershell
if (-not (Test-Path .\.env)) {
    Copy-Item -LiteralPath .\.env.example -Destination .\.env
} else {
    Write-Host "Existing .env kept unchanged. Review it privately."
}
notepad .\.env
```

In .env, set DB_PASSWORD to the newly created login-role password. Retain the other database values if they match the local PostgreSQL settings. For a fresh developer password, use a strong randomly generated value that avoids dotenv-special characters, or quote appropriately. Do not disclose the password. Leave Gmail sending and agent Gemini disabled; blank external settings are intentional.

The template lists all 12 environment variable names supplied by the developer. The values are example defaults, not copied credentials. No DATABASE_URL is needed for this project's current DB_* configuration.

Generate the new private agent key:

```powershell
.\.venv\Scripts\python.exe -m scripts.init_agent_secret
```

This creates secrets/agent_link.key if absent. It does not restore old candidate links and never prints or replaces an existing key.

## 5. Start the local demonstration

```powershell
.\.venv\Scripts\python.exe -m scripts.run_demo --with-worker --confirm-fictional --open-recruiter
```

Keep this terminal open. PostgreSQL must already be running; the launcher does not change automation settings. Expected services:

| Service | Local address |
| --- | --- |
| Backend | http://127.0.0.1:8000 |
| Recruiter portal | http://127.0.0.1:8501 |
| Candidate portal | http://127.0.0.1:8502 |
| Document review | http://127.0.0.1:8503 |
| Vendor portal | http://127.0.0.1:8504 |
| Correction portal | http://127.0.0.1:8505 |
| Agent worker | Background process, no browser port |

Readiness is not a workflow test. If backend does not become ready, examine the launcher log folder printed in PowerShell (keep private logs private). Verify .env database credentials and PostgreSQL first. If a port is occupied, stop the specific old service, not all Python processes.

## 6. Create the first staff account

Once the backend is ready, open a second PowerShell terminal in the same project folder.

```powershell
.\.venv\Scripts\python.exe -m scripts.manage_staff create --username admin --role admin
.\.venv\Scripts\python.exe -m scripts.manage_staff list
```

Choose a unique password of at least 14 characters when asked. It is not your database password. Sign in at http://127.0.0.1:8501. No previous staff accounts, cases or raw links are carried over from GitHub.

Optional: create separate recruiter and reviewer accounts by changing --username and --role to recruiter or reviewer. The first admin can operate both staff modules for a fictional demonstration.

## 7. Demonstrate automatic local review without Gmail or Gemini

If dummy files were not tracked on GitHub, generate them locally:

```powershell
.\.venv\Scripts\python.exe -m scripts.make_dummy_documents
```

1. In Create BGV Case, register a new fictional Intermittent case with dummy addresses such as candidate@example.com, recruiter@example.com and vendor@example.com. Retain its private candidate link.
2. In Autonomous Agent, enroll the case after confirming fictional data. Leave automatic email and Gemini OFF. Enable global automation and confirm worker heartbeat.
3. Open the private candidate link on the same computer. Complete the digital form with fictional data. Upload the five matching generated dummy files: BGV Form, Letter of Authorization, Aadhaar Card, PAN Card and UAN / PF Service History. Perform final submission.
4. Do not manually trigger LangGraph. Check Agent Execution History for workflow and vendor_prepare Succeeded.
5. Sign in at the review portal. Confirm the saved 5/5 analysis report. Category matches are observations, not authenticity checks.
6. See the prepared draft in Vendor Handoff. The local-only demonstration stops at the human review/manual handoff boundary; automated invitation, correction email and signed-report request require Gmail configuration.

## 8. Optional: complete email-based vendor closure and Gemini

This is a separate optional step after the local demonstration succeeds. Never use actual employee documents or real candidates/vendors. Pause the automation and wait for active jobs, then stop the launcher using Ctrl+C before editing .env. Keep PostgreSQL running.

**Gmail:** use an authorized test sender and two distinct inboxes owned/controlled by the tester. Follow the repository's README_PHASE5.md and README_PHASE10.md for Gmail API send-only OAuth setup; respect the organization's restrictions. Put the new Desktop client JSON under secrets/gmail_credentials.json, then run:

```powershell
.\.venv\Scripts\python.exe -m scripts.authorize_gmail
```

Only after successful authorization, set GMAIL_TEST_RECIPIENT and BGV_TEST_CC to the two distinct owned test inboxes, then set GMAIL_ENABLE_SEND=true in .env. The registered case email addresses remain fictional; no real Matrix communication occurs.

**Gemini (independent and optional):** set GEMINI_API_KEY to a new authorized test key, GEMINI_MODEL to a model available to that key, and AGENT_ALLOW_GEMINI=true only for approved synthetic tests. Model and quota availability can change. Local review remains available without Gemini. Only explicitly marked synthetic document text may be sent.

Restart the launcher. Use a fresh untouched fictional case and follow the current Phase 10 instructions: configure Vendor Closure test recipients before enrollment; enroll with test emails permitted; allow the worker to collect/review documents; approve the current package; open the test vendor invitation; enter manual fictional checklist results/comments; wait for the automatic signed-report request; upload a dummy signed report; obtain explicit recruiter closure. Follow the Phase 11 instructions for targeted document replacements and fresh approval. The system never independently clears a person or validates a legal signature.

## 9. Shutdown and troubleshooting

Pause global automation and wait for active jobs before pressing Ctrl+C once in the launcher terminal. It stops services it launched, not PostgreSQL. Avoid interrupting provider calls; inspect uncertain email records before continuing.

| Symptom | Check |
| --- | --- |
| .env not found | Copy .env.example to .env in the project root, not a nested folder. Ensure Windows did not add .txt. |
| Database connection refused | PostgreSQL running and DB_HOST/DB_PORT correct. |
| Password authentication failed | DB_USER / DB_PASSWORD match the new login role. |
| Permission denied for schema | Use the intended fresh database owner or ask DB administrator for appropriate rights. |
| Staff login fails on fresh setup | Initialize database by starting backend first, then create staff account in second terminal. |
| No worker tasks | Check heartbeat, enroll fictional case, confirm automation enabled, complete submission. |
| No Gmail messages | Sending intentionally disabled by default; configure owned inboxes and your own OAuth only for tests. |
| Candidate/vendor link unavailable | Use private link issued on this machine; links from developer's localhost database are not transferable. |

## 10. Safe GitHub handover (developer only)

After reviewing the template and guide, stage only these files (ensure requirements-all.txt is already tracked, or stage it separately if needed). For a new ZIP download, Git repository checks may not run because .git is absent; use these on the original developer's repository.

```powershell
git status --short
git add -- .env.example SETUP_GUIDE.md
git diff --cached
python -m scripts.check_delivery
```

If .env.example is ignored, check the exact ignore rule and allowlist only the public placeholder template (not actual .env). Review the staged files and only commit/push after inspecting them and confirming repository access is appropriate.

```powershell
git commit -m "Add mentor setup guide and safe environment template"
git push
```

Never share original .env, OAuth credentials/token, agent key, DB backup, virtual environment, logs, private links, actual data or exports. A current tracked-path check does not inspect file contents or prior Git history; do not treat it as secret certification.

**Validation limit:** These files were prepared using the developer's supplied environment variable names and existing phase/launcher code and READMEs. The guide has not been run on the mentor's fresh Windows/PostgreSQL installation. A clean-machine smoke test is still required.
