# Case workflow and document register — combined merge
For the existing Multi-Company BGV Automation Agent after the Gemini comparison upgrade (15.1-gemini). This package includes the prior HR Comparison Review upgrade, so either a pre-HR or installed-HR project can use the same installer.

## What changes
- A distinct responsive, six-stage case journey: Document collection → HR review → With vendor → Vendor results received → Final report review → Closed.
- Seven focused sections within a case: Documents, Case details, Vendor, Discrepancies, Reports & closure, Email, Audit history. Sidebar navigation remains the same four destinations.
- Compact document register, unchanged AI colours, per-file HR notes derived from current evidence, conditional requirements, missing-label warning and an explicit file selector. Inspect the stored PDF/image using the authenticated original-file control after final submission. HR notes apply only to specific eligible compared fields.
- Company-policy-assigned vendor is shown at the top. Review vendor handoff takes you to the existing approval and dispatch controls. It does not approve/send or change the assigned vendor.
- Existing vendor results remain separate from AI and HR notes. Signed-report inspection and closure are in Reports & closure; correction actions remain in Discrepancies; actual Gmail records are in Email; recent worker, workflow, HR and other events are in Audit history. Audit history is bounded, not immutable.
- Stage display comes from saved case states, current package evidence and recorded report/closure; no AI or HR note advances the stage or clears a candidate. Missing mandatory labels and stale/blocked cases cannot be presented as having reached downstream stages.

## Deliberate differences from reference
The existing workflow stores completed vendor checks and then requests a signed report. No separate interim report is created by this merge. "Vendor results received" accurately displays that existing milestone instead. There is no arbitrary vendor reassignment or bypass for missing mandatory files. Existing email, sharing, report and human closure safeguards remain, as does the current PostgreSQL database. No new vendor check types or TAT management were added.

## Install (Windows PowerShell)
1. Pause automation, let in-flight jobs finish and stop the running demo with Ctrl+C.
2. Extract this archive into `$HOME\Downloads\CaseWorkflow` (keep files in the same folder as the installer).
3. Open PowerShell from the existing pwc-bgv-automation project root.
4. Preflight:
   ~~~powershell
   python "$HOME\Downloads\CaseWorkflow\apply_case_workflow.py" --project . --check
   ~~~
   Expected: 15 edits if the Gemini comparison upgrade is installed but HR Comparison Review is not; 8 edits if HR Comparison Review is already installed. A previously applied merge reports 0.
   If an unexpected local version is detected, STOP: the installer does not overwrite unknown files.
5. Install and test:
   ~~~powershell
   python "$HOME\Downloads\CaseWorkflow\apply_case_workflow.py" --project .
   python -m unittest discover -s tests -p test_case_journey.py -v
   python -m unittest discover -s tests -p test_hr_comparison.py -v
   python "$HOME\Downloads\CaseWorkflow\apply_case_workflow.py" --project . --check
   ~~~
   Each of the new test suites has 13 tests; the final check reports 0 planned edits. Original changed files are backed up in a private temporary directory.
6. Restart using the existing launcher:
   ~~~powershell
   python -m scripts.run_demo --with-worker --confirm-fictional --open-recruiter
   ~~~
   No additional package or .env setting is required. If HR Comparison Review was not installed, the existing backend startup creates the new hr_comparison_reviews table. No existing tables are altered.

## Demo checks
- Open Recruiter (http://127.0.0.1:8501) → BGV Cases, select an existing case.
- Check the stage rail against saved stage, including collection, pending review, vendor and closed examples.
- In Documents, check the assigned vendor, missing mandatory labels and AI colours; select a submitted PDF/image for inspection. Open HR Comparison Review and record an eligible interpretation based on the original. The HR column updates; AI colours remain independent.
- Open Vendor using the handoff button. Check that the original confirmation and approval are required and that no sharing occurs from navigating there.
- Open Discrepancies, Email and Audit history. Inspect existing records and the HR event if saved.
- In Reports & closure check that the signed report must be present, current vendor results recorded and the existing original-file inspection/final closure confirmation used. Generate the existing synthetic-only consolidated report only when authorized.
- Switch between PwC, Adobe and Dell cases to confirm company-specific checklist and configured vendor are unchanged.

## Verification
72 automated tests passed on a reconstructed source checkout: 13 new case-journey and projection/wiring tests, 13 HR tests, 26 previous Gemini/startup/worker tests and 20 previous traffic-light tests. Both pre-HR and already-HR installer paths applied successfully and repeat checks had zero edits. Tests use fictional in-memory data and mocked provider calls. SQLAlchemy, Streamlit and PostgreSQL live integration were not available in this execution environment; verify the actual UI and database on your Windows system. No credentials, database, actual candidate records, provider requests or uploaded documents are included in this archive.
