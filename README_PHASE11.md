# Phase 11 — Intelligent Document Correction and Automated Re-verification

Additive fictional local prototype for the completed Phase 1–10 Windows/Python 3.10 project. Uses existing FastAPI, PostgreSQL, LangGraph, Gemini, Gmail, single background worker and staff role checks. No additional dependency or OAuth scope. No actual PwC/Matrix integration or hiring decision.

## Implemented
- A new staff-only **Document Corrections** page at the existing recruiter portal. Displays current suggested category, a clear Match / Mismatch / Unknown classification, and the independent vendor state/comments.
- The Phase 10 vendor and recruiter observation displays distinguish unknown from category match; previous AI review/workflow dashboard display is updated where its original integration anchors are present. Existing stored boolean and difference counts are preserved, so unknown does not masquerade as a confirmed mismatch in historical reports.
- Explicit, human-authorized correction for a single current reviewed document. Works before Phase 10 vendor approval or after vendor invitation (before any signed-report request exists). The existing worker sends one synthetic correction invitation, To and CC restricted to the two approved owned test inboxes. The actual candidate and vendor case addresses are never used.
- A separate private Candidate Document Correction Portal at localhost port 8505. Expiring, one-use, case/request-scoped bearer link using the existing private agent key. It exposes only the requested category, current filename and correction reason. Candidate digital form and other files remain locked.
- Old vendor link is revoked immediately on authorization. Earlier review/handoff mutations and the ordinary agent workflow are paused while awaiting a replacement. No old grant is reactivated. Staff cannot bypass correction via the legacy manual handoff once a correction exists.
- Replacement uses the existing upload validation and blocks identical bytes or files already uploaded elsewhere in the case. Old document bytes, old review and old vendor approval/results snapshot are retained in the new PostgreSQL table. Current inventory gets a new document ID, making the existing workflow stale. Other current document reviews are reused; the worker processes the replacement and saves a new LangGraph report and vendor draft.
- New recruiter sharing approval is required. All old vendor results are reset to Pending, even for unchanged documents, so no stale approval or verification result carries forward. Vendor receives a fresh private link; the previously revoked link remains invalid. Signed-report request and closure use the existing Phase 10 logic only after all revised items are independently passed.
- History, email reservations and job results persist. Existing completed cases remain immutable. One outstanding correction per case (serial requests after replacement supported). A new table is created by startup: document_corrections. No DROP or schema replacement.
- Monitoring stage "Correction requested"; the case timeline includes correction request, accepted email and replacement events.

## Important scope decisions
The agent automatically notifies and reanalyses *after* a human authorizes a correction. It does not automatically conclude a document is invalid from uncertain AI extraction. AI category match is not proof of authenticity; vendor still verifies. The candidate replacement is an upload, not independent verification. An expired, cancelled, reserved/uncertain or lost correction email is never automatically replayed. This prototype has no manual recovery/reissue screen for such a request; inspect the logs and use a separate fictional case if necessary. No corrections after a signed-report request has a send record or a case is completed; those records remain frozen. Prior Phase 10 manually revoked cases without an active correction stay revoked. Do not use real personal data.

## A. Install
1. Stop FastAPI, all Streamlit portals and the single existing agent worker (Ctrl+C in their terminals). Back up your project and PostgreSQL before making changes. Keep backups and secrets private.
2. Extract the ZIP. Copy its contents into C:\Users\USER\pwc-bgv-automation, merging folders. Do not remove existing files or replace the project root. The ZIP contains only new source files; the installer edits required existing source files after validation.
3. Open PowerShell at the project root and activate your existing environment if needed.
   ```powershell
   cd C:\Users\USER\pwc-bgv-automation
   python --version
   python -m pip install -r requirements-phase11.txt
   python -m scripts.install_phase11
   python -m unittest discover -s tests -p test_phase11_policy.py -v
   ```
   Expected: Phase 11 integrated (or already integrated), eight tests OK. The installer is idempotent and backs up all modified files in .phase11_backups/<timestamp>. If a required source anchor differs, it stops before applying integration edits: share the exact error, don't overwrite custom files. Older review_app/workflow_panel cosmetic changes are optional and may be skipped if customized; the new correction page and Phase 10 vendor/recruiter displays still show the three states.
4. Keep your existing .env unchanged. GMAIL_ENABLE_SEND=true, GMAIL_TEST_RECIPIENT, BGV_TEST_CC (two distinct owned test inboxes), OAuth token and existing agent key must already be configured. Do not use real company/candidate/vendor addresses. The same local secret and Gmail send-only scope are reused.
5. Start backend in its own PowerShell terminal:
   ```powershell
   python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
   ```
   Check FastAPI /health. Refresh pgAdmin: new table document_corrections should appear, with all earlier tables/data intact.
6. Start each portal in its own activated PowerShell terminal, from your project root:
   ```powershell
   python -m streamlit run frontend/app.py --server.address 127.0.0.1 --server.port 8501
   python -m streamlit run frontend/candidate_app.py --server.address 127.0.0.1 --server.port 8502
   python -m streamlit run frontend/review_app.py --server.address 127.0.0.1 --server.port 8503
   python -m streamlit run frontend/vendor_app.py --server.address 127.0.0.1 --server.port 8504
   python -m streamlit run frontend/correction_app.py --server.address 127.0.0.1 --server.port 8505
   python -m scripts.run_agent
   ```
   Only one worker. Restart FastAPI and worker after .env changes. Ensure "Recently seen" heartbeat and global automation Enabled. These six commands are separate terminals (plus backend). Existing Phase 9 recruiter/admin credentials apply to recruiter portal; correction portal uses a scoped link, not a staff login.

## B. Step-by-step testing
### Test 1: Regression and access boundary
- Sign in on 8501. Verify old completed Intermittent/Full cases remain Completed, their signed reports are retained.
- Select **Document Corrections**. Existing closed case cannot request a replacement. New portal 8505 without a private link shows no case details.
- Optional local unauthenticated checks: `curl.exe -i http://127.0.0.1:8000/correction-portal/session` and `curl.exe -i http://127.0.0.1:8000/corrections/cases/fake`; both should return 401. Invalid correction token: 401. Candidate/vendor tokens cannot access correction routes, and correction tokens cannot access candidate/vendor routes. Never paste actual tokens in your progress output.

### Test 2: Deliberately incorrect document
- Use new fictional Intermittent case "Phase11 Correction Test". Enable Phase 10 before enrolling in Autonomous BGV Agent, authorize automatic owned-test email, replacement of initial private invitation link; start automation if paused.
- Generate fixtures if needed: `python -m scripts.make_dummy_documents` and `python -m scripts.make_dummy_vendor_report`.
- Open the candidate invitation email and complete fictional form. Upload normal BGV Form, Letter of Authorization, Aadhaar Card, UAN/PF Service History. For PAN Card deliberately upload **Fictional_Vendor_Response.pdf**, a wrong dummy report; do not also upload PAN_Card.pdf at this stage. This sample should be Unknown. Finalize. 
- Wait for workflow and vendor_prepare Succeeded. Review **Document Corrections** and the review dashboard. PAN Card shows Unknown/manual inspection; matching fixtures show Match/category only. For an optional definite mismatch test, create a separate dummy PDF whose internal label matches another allowed document type but whose bytes differ from all current uploads; classification should show Mismatch if local rules identify that category. The initial uploader rejects identical files across labels.
- For a simulated post-handoff correction, knowingly approve this fictional package to owned test inboxes only in Vendor Closure and wait for vendor_invitation Succeeded. Open old vendor link; mark wrong PAN item Needs clarification with a specific fictional comment, save. Signed-report request must remain Not sent. Alternatively authorize correction before vendor sharing (skip old-link revoke test when no grant exists).

### Test 3: Human authorization, automatic notification, previous access revoked
- In Recruiter → Document Corrections select the same case and current wrong document. Enter reason e.g. "Fictional response PDF uploaded instead of PAN Card; please replace with the correct dummy PAN file."
- Confirm human review and fictional data, click **Authorize correction** once. Case state Correction requested. Vendor Closure indicates correction pending; no new approval, signed-report request or ordinary workflow should be started. Old vendor link should be denied on refresh, not just hidden in UI.
- Wait for **document_correction — Succeeded** in existing Autonomous BGV Agent jobs. Gmail subject "[BGV TEST] Document correction requested". Check To and CC in your own inboxes. No manual email send. Email log means accepted, not delivery.
- Agent may need several poll cycles. No duplicate correction email for the same request after refresh or restart.

### Test 4: Candidate targeted replacement
- Open the private correction link from your owned inbox, port 8505. Only requested PAN Card, filename, reason and replacement upload should be displayed.
- Try uploading exactly the original wrong file: rejected. Try a file already present under another category: rejected. Upload the *correct* dummy PAN_Card.pdf, confirm fictional-only. Click Submit replacement.
- Expect success, correction state Replaced, original/replacement hashes and names shown in recruiter history. Refreshing old correction link must deny access (one use). There is no general candidate form editing.
- Check the case ID stays the same and completed earlier cases unchanged.

### Test 5: Automatic review and fresh vendor approval
- Wait for new workflow and vendor_prepare Succeeded on the same case ID (new workflow run ID). Existing unchanged document reviews should be reused and new document analyzed. Review notice may reuse existing accepted message if the meaningful summary is unchanged; the fresh workflow run is authoritative.
- Verify the corrected PAN label shows Match/category only. If still Unknown/Mismatch, require manual inspection and, when necessary, another correction before signed-report request.
- Open Vendor Closure. Approve the new package only after inspecting its updated inventory and AI observations. Previous grant is never reactivated, old link continues to fail. If the new package isn't current yet, approval is hidden and API rejects stale fingerprint.
- Wait for new vendor_invitation Succeeded. Verify new owned test email with CC. Open new private link. All vendor results are Pending, not automatically passed from the old revision. Verify downloaded package includes replacement, not prior file.

### Test 6: Closure and persistence
- Record fictional independent vendor results and comments for each item. All Passed triggers signed_report_request automatically. Generate `python -m scripts.make_dummy_signed_report`, upload fictional signed PDF through current vendor portal; inspect report and complete closure as in Phase 10.
- Restart FastAPI and worker. Verify completed case, correction history, revised results and stored report remain; no duplicate correction/new invitation/sign-request for same revision. Old vendor/correction links stay denied.
- Review monitoring pipeline, email log, agent jobs and stored correction history. Test another correction before signed-report request if desired; multiple serial revisions supported. No concurrent corrections and no reopening a completed case.
- For a Full BGV test, use dummy Offer_Letter.pdf as the correct replacement for a wrong fictional response PDF under Previous Employment Offer Letter; make sure it wasn't uploaded elsewhere in the same case.

## Troubleshooting and rollback
- Missing navigation: restart recruiter portal after installer; verify "Phase 11 integrated." Older custom dashboard changes may be skipped by installer, but Document Corrections still works.
- Correction authorization disabled: verify phase10 enabled, fresh prepared package, allowed agent email enrollment, global worker enabled, both approved inboxes and Gmail. Signed request or closed/revoked case is deliberately ineligible.
- Correction email not Sent: check agent history, current Gmail token, env and worker log. A Reserved/Uncertain/Cancelled message is not automatically resubmitted; inspect Gmail Sent. Do not delete reservations from PostgreSQL. If expired or unrecoverable, retain history and test a new fictional case.
- Pending correction freezes vendor and older review/handoff changes deliberately. Do not use old Phase 6 manual approval/recording after a Phase 11 revision. Use Vendor Closure for new grant.
- If upload fails, validate extension, size (10 MiB), file bytes and category. Non-identical bytes alone do not establish suitability: new analysis and human review required.
- Installation changes are backed up. Stop all services and restore modified source files from .phase11_backups/<timestamp> only if truly rolling back; do not run older worker after starting a correction, because older code doesn't understand correction pauses. Preserve database records and do not DROP the table. Prefer repairing the installer integration instead of rolling back a live revision.

## Local validation performed when creating this update
Python 3.10 syntax parse of merged prior patches; fresh installer and idempotent repeat; 8 new pure helper/security policy tests and 73 available Phase 2–10 regression helper tests passed. LangGraph-specific tests and live SQLAlchemy/PostgreSQL, Gmail, Streamlit end-to-end unavailable in the preparation environment (the Windows project must run those). No real email or database writes were made here.
