# Phase 13 — Dynamic Company BGV Forms and Evidence

**Local fictional test prototype.** No real candidate, vendor or employer information, identity/authenticity decisions, external database/E-Court checks, or real email recipients. All existing Gmail/Gemini synthetic-only controls and human vendor approvals remain in place.

## What changes

- PwC/Matrix: original Intermittent/Full case and collection behavior unchanged.
- Adobe/ScoutLogic: new `adobe-standard-v2` policy. Four base uploads: COI screenshot, PAN, Aadhaar, highest qualification certificate. The form requires highest qualification, institution and graduation year, plus up to four most recent employment records (or explicit no-employment declaration). Each employment generates three mandatory evidence labels: Offer Letter, Payslips, Service Letter; the reference email is collected as text and syntax-checked only. No reference email is sent. Evidence applicability exceptions need a mentor-confirmed policy revision; no document authenticity or employer association is implied by category matching.
- Dell/C-First: new `dell-standard-v2` policy. Current and permanent address, bachelor's degree, institution and graduation year, and last 60 calendar months of employment/non-employment periods. All months must be accounted for; simultaneous employment is allowed but non-employment cannot overlap employment. The UI displays the exact month range based on the computer's date. Aadhaar and PAN mandatory; bachelor's certificate is a conditional illustrative label. The supplied Dell source does not specify acceptable education proof or employment evidence filenames/types. Discuss with mentor before requiring additional file types.
- Existing Adobe/Dell v1 preview cases remain locked. Create new v2 cases; draft fields and files from the old case are not deleted, migrated, or reopened. Existing private links still reference original cases.
- Form + derived checklist are saved together under the existing case-row lock in PostgreSQL. The final submission validates the structured form and required document labels again. Removing a job or changing a job tied to an uploaded file is blocked until affected files are removed. Existing uploaded-file count/size limits remain.
- The approved synthetic vendor package includes the structured candidate form, tied to the package fingerprint. No previous manifest is modified. The vendor portal can display the approved form, not unapproved drafts.
- Adobe document category review recognizes per-job upload slots by evidence kind. It does NOT prove an employer's identity, a certificate seal or signature, or that the document belongs to a given employment. Existing OCR, name/DOB/graduation-year observations and worker remain; deeper field checks will come later.
- Initial test mail describes the structured form. Existing invitation/reminder/approval/closure logic remains. Emails still use only the approved owned test inboxes. No credentials supplied.

## Install (Windows PowerShell)

1. Pause automation, wait for active jobs, stop the demo with Ctrl+C. Make a private source backup and PostgreSQL backup before changes. Do not copy secrets into Git or send them to anyone.
2. Extract the ZIP. Merge its **contents** into the existing `C:\Users\USER\pwc-bgv-automation` folder (backend/frontend/scripts/tests). Do not delete existing directories. This archive adds files only; installer edits existing sources after preflight.
3. In the project root, activate the same virtual environment if you used one before. Phase 13 needs no new packages.
4. Run:

```powershell
python -m scripts.install_phase13 --check
python -m scripts.install_phase13
python -m unittest discover -s tests -p test_phase13_collection.py -v
python -m unittest discover -s tests -p test_phase12_policy.py -v
python -m scripts.make_phase13_dummy_documents
```

Expected: preflight succeeds; installer creates private .phase13_backups/; 17 Phase 13 and 14 Phase 12 helper tests pass; 19 dummy PDFs generated. An anchor mismatch stops before integration edits; share the exact error instead of forcing replacement. Do not commit backups.

5. Start local demo (PostgreSQL running):

```powershell
python -m scripts.run_demo --with-worker --confirm-fictional --open-recruiter
```

Open recruiter port 8501, candidate link opens 8502, review 8503, vendor 8504. Check staff login, worker heartbeat and automation settings. Automation stays paused until deliberately enabled. Existing enrolled cases may resume approved test emails if enabled.

## Test 1 — Dell (fix the previous preview issue)

1. In Create BGV Case, select Dell / Standard / C-First. Verify policy `dell-standard-v2`. Create a **new** fictional candidate and open its new candidate link.
2. Use fictional personal data (e.g. Fictional Dell Test, 2000-01-01, 0000000000, 12 Fictional Current Street). Enter a fictional permanent address, bachelor's qualification (BSc), institution (Fictional University), graduation year (2022). Do not claim real records.
3. For straightforward testing choose one timeline period, select Not employed, leave employer/role blank. Use the start/end months displayed by the UI. With current date December 2026 this would be 2022-01 through 2026-12. Confirm the history and synthetic consent. Save.
4. Negative test: leave a month uncovered or permanent address blank and try saving. Expect rejection. Restore correct data and save.
5. Documents: upload dummy_documents/phase13/Dell/Aadhaar_Card.pdf and PAN_Card.pdf; optionally upload Bachelors_Qualification_Certificate.pdf under the bachelor's slot. The label counter should show 2/2 mandatory. Review & Submit, confirm, then submit. Expected: received / Awaiting AI Review (not clearance).
6. For automatic workflow test, enroll this new case in Autonomous BGV Agent and enable automation, use local analysis or synthetic-only Gemini as previously configured. After final submission wait for worker. Expect workflow and vendor_prepare jobs; verify report on port 8503. If test emails enabled, they go only to the configured owned inbox(es). A manual workflow action is not needed for this test.

## Test 2 — Adobe

1. Create another new case: Adobe / Standard / ScoutLogic; verify `adobe-standard-v2`. Open its candidate link.
2. Select number of employment records = 2 before typing into form. Enter fictional common details, highest qualification, university, graduation year. Job 1: Fictional Alpha, Analyst, 2024-01-01 to blank (current), hr@example.com. Job 2: Fictional Beta, Intern, 2022-01-01 to 2023-12-31, hr@example.org. Confirm history and consent, save.
3. Document tab now shows 10 mandatory categories (4 base + 2 x 3). Upload the four base Adobe dummy files and the three evidence files for Employment 1 and Employment 2 from dummy_documents/phase13/Adobe/.
4. Test missing evidence: omit one file and check final submission remains blocked. Then upload it and submit.
5. Test a fresher separately: 0 jobs, explicit history declaration. Four mandatory categories. A four-job case has 16 mandatory labels.
6. Check that a wrong document uploaded into a job slot is observed as a differing category or unknown (use a distinct file not already uploaded in that case). This does not prove or disprove identity.
7. Enroll and run the worker; verify workflow and vendor package. If running Phase 10 closure, explicitly enable the case's sharing to approved owned inboxes and inspect the frozen fictional form before approval. Vendor sees only approved case, not other candidates. Human vendor submits test results and signed fictional report; recruiter closes after review.

## Test 3 — regression and persistence

- Existing Phase 12 locked Adobe/Dell drafts remain locked.
- Existing PwC case and new PwC Intermittent/Full retain original checklists and submission.
- Reopen/restart application and verify newly saved v2 form, checklist and prior cases.
- Run all prior tests in your prepared environment. Review any application errors before use.

## Validation limitations

The package was integrated against reconstructed earlier patch sources, with Phase 12/13 helper tests, prior pure helper tests and Python compilation. The build environment lacks live PostgreSQL/SQLAlchemy, Streamlit and LangGraph, so a real end-to-end run was not performed here. No database, actual email, or credentials were accessed. Source integration anchors deliberately reject unexpected custom code. Previous phase source files are not bundled or replaced wholesale.
