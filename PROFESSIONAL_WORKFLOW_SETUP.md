# BGV Operations — professional workflow upgrade
This release is based on the supplied Phase 19.2 source ZIP. The original ZIP and database are not modified.
PostgreSQL, existing company policy profiles, staff login, existing candidate links, document storage, LangGraph,
Gmail, corrections, vendor approval, signed-report requests and final human closure are preserved.
The new tables `candidate_upload_checks` and `candidate_form_activity` are created additively by FastAPI startup.
No old records are re-enrolled, reclassified, migrated, or sent emails simply by copying the code.
Do not rerun older phase installers against this integrated release.

## Upgrade your existing Windows installation
1. Pause automation; stop all six portals and the worker with Ctrl+C. Back up your project and database locally.
2. Extract this ZIP to a **new** folder; open PowerShell in the folder that contains `backend`, `frontend`, `scripts`.
3. You need your existing private local configuration. Copy the old project's `.env` and `secrets` directory to the
   new folder on your own machine only. Never send them to another person or GitHub. Keeping the same database
   settings and agent key allows existing records and managed links to stay valid. Do not replace the old secret key.
   On a mentor's separate computer, follow SETUP_GUIDE.md to create a new database, staff account, and OAuth credentials.
4. Install all dependencies in one command, using the Python interpreter that previously ran your project:
   ```powershell
   python -m pip install -r requirements-all.txt
   python -m scripts.init_agent_secret
   python -m unittest discover -s tests -p test_professional_upgrade.py -v
   ```
   If you prefer a fresh venv: `python -m venv .venv`, then use `.\.venv\Scripts\python.exe` instead of `python`.
   If the original environment's packages are already installed, you can use its Python directly.

## Email and AI configuration
Use only fictional cases and explicitly authorized, distinct test role inboxes. This remains a localhost demonstration.
In your private .env, retain your existing PostgreSQL, OAuth and Gemini configuration. Check:
```dotenv
GMAIL_ENABLE_SEND=true
BGV_DYNAMIC_TEST_RECIPIENTS=true
AGENT_ALLOW_GEMINI=true
AGENT_POLL_SECONDS=5
```
Dynamic test routing is optional: alternatively keep it false and set BGV_ROLE_TEST_INBOXES to
the three authorized addresses, comma-separated. Never add unsolicited third-party addresses.
The existing Gmail sender must have a valid send-only token. If setup is needed, save your own Desktop client OAuth JSON
in secrets/gmail_credentials.json and run `python -m scripts.authorize_gmail`. Do not share the token or credentials.
Gemini remains optional; the existing synthetic-document marker restrictions and three-request limit remain.
Set AGENT_ALLOW_GEMINI=false to run only local review. Tesseract must be installed for scans and images.
`python -m scripts.check_phase14_ocr` checks the existing OCR setup.

## Start the system
PostgreSQL must be running.
```powershell
python -m scripts.run_demo --with-worker --confirm-fictional --open-recruiter
```
Sign in at http://127.0.0.1:8501. If previous automation was paused, open Agent status > Automation controls
and resume once. An existing global pause is deliberately preserved, rather than silently restarting prior test jobs.
The global agent status refreshes approximately every ten seconds; the selected case's activity refreshes every fifteen seconds.
For the main case metrics and tables, use Refresh workspace. The worker processes tasks independently of the browser.

## Workflow and testing
1. Dashboard: four navigation options only. Existing case counts and pipeline charts are visible.
2. Create BGV Case: choose PwC / Adobe / Dell and the BGV type. Enter the three authorized test inboxes.
   Confirm synthetic data and automatic test email authorization once, then Create.
   Registration saves the original private managed link, automatically enrolls the case, and enables the vendor closure configuration.
   With active worker and Gmail available, invitation is discovered and sent without visiting any agent page.
3. BGV Cases > choose new case > Activity & email. Check invitation Succeeded and email Sent. Gmail acceptance is not delivery.
   Check the candidate inbox (recruiter CC). The link works only on the computer running this demonstration.
4. Open candidate link. Save the form. For PwC, the generated BGV form is already attached when applicable.
   On Documents, deliberately choose PAN Card and upload the dummy Aadhaar_Card.pdf. Even if renamed PAN_Card.pdf,
   the upload should be rejected with Expected: PAN Card; Detected in text: Aadhaar Card.
   Use the original correct PAN_Card.pdf next. A blank/unreadable upload is rejected; ambiguous or low-confidence OCR and
   conflicting filename clues are accepted only as observations requiring staff inspection, not as verified documents.
   Existing historical uploads are not retroactively rechecked. The same preflight applies to correction replacements.
   Use `python -m scripts.make_dummy_documents` to generate marked test files.
5. Leave at least one mandatory file missing and wait (one-minute demo delay plus worker polling and other queued jobs).
   The agent will send at most one reminder per unchanged missing-label set, up to three accepted reminders total
   for one-minute enrollments. No repeated sends for a still-unchanged set; uncertain sends are never automatically replayed.
6. Upload the remaining mandatory files, sign the sample authorization if applicable, and submit.
   Mandatory labels must be present; category uncertainty remains a human review item. The background worker
   automatically runs LangGraph with local extraction and optionally Gemini for eligible synthetic documents.
7. Return to BGV Cases > Documents & AI. View document results and extracted-vs-form fields. On the sidebar inspect
   saved upload validation, candidate submission, AI and worker events. Use Activity & email for all saved jobs and their outcomes.
8. If a document needs replacement, use Corrections within the case. Review the reason and approve the request;
   correction notifications and fresh reviews are then processed by the worker. Do not alter valid evidence to match a wrong form.
9. Vendor & closure: inspect current package and independently approve sharing. The existing automated vendor test
   invitation and signed-report request continue after the proper authorization. Vendor results and final HR closure are human-entered.
10. Reports: download the case PDF. Monitoring & Reports retains system-level PDF/Excel exports.
    Legacy manual enrollment controls are still available under Advanced / legacy automation controls (only for older cases).
11. Pause the worker, wait for in-flight work to finish, press Ctrl+C; restart to verify persisted records.
    If automation was paused, resume it explicitly. Never blindly retry an uncertain email.

## Limits and validation
The preflight identifies clear document title/category evidence in extracted text. A filename alone cannot prove document type.
It does not authenticate documents, perform external background checks, or guarantee perfect recognition of arbitrary layouts.
Documents with genuinely missing text require a readable replacement. Unknown category, ambiguous title, partial extraction
and low-confidence OCR need recruiter inspection. A category match is not a pass/clearance decision.
Original real-world documents must not be sent to Gemini. This local application is not a production candidate deployment.
No real email or database credentials, database dump, document contents, backups or virtual environment are included.
The changes were syntax-checked for Python 3.10; the added local policy tests and an actual OCR test were executed.
Full live Gmail/PostgreSQL/Streamlit/LangGraph integration must be tested using the steps above on your system.
