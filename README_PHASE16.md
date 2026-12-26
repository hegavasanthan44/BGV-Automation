# Phase 16 — Intelligent discrepancy reports and document corrections

For the fictional local BGV prototype only. Requires the earlier integrated phases through Phase 15 and the existing correction module. Preserve all prior files, data, and controls. No real employee documents, live vendor contacts, or production recipient routing.

## Install
1. Pause automation; let active work finish; stop the launcher with Ctrl+C. Privately back up the project and database. Never commit or share credentials, real uploads, or backups.
2. Extract this archive and merge its contents into C:\Users\USER\pwc-bgv-automation (the existing project root).
3. Activate the same virtual environment, if applicable. No new packages or database migration.
4. Run:

```powershell
python -m scripts.install_phase16 --check
python -m scripts.install_phase16
python -m unittest discover -s tests -p test_phase16_discrepancy.py -v
python -m scripts.check_phase16_replacements
```

Preflight checks source anchors before installing. If it reports an unexpected layout, stop and share the exact error. The installer edits five existing source files and adds a backup ignore rule, retains private backups in .phase16_backups/, and is idempotent. It does not overwrite frontend/review_app.py or change the existing worker or Gmail configuration. The final check regenerates Phase 15 and Phase 16 fictional fixtures and checks four original/replacement pairs using local extraction (Tesseract English required); it does not access PostgreSQL or send email.

5. With PostgreSQL running, restart:

```powershell
python -m scripts.run_demo --with-worker --confirm-fictional --open-recruiter
```

## New Dell end-to-end test

Create a NEW Dell / C-First / Standard case using the dell-standard-v2 policy. Use the exact fictional saved reference values:
- Full name: Phase15 Test Candidate
- DOB: 2000-01-01
- Phone: 0000000000
- Current address: 12 Fictional Current Street
- Permanent address: 24 Fictional Permanent Street
- Bachelor's qualification: BSc
- Institution: Fictional University
- Graduation year: 2022
- Complete the displayed five-year timeline with a fictional Not employed period.

Save the form and upload from dummy_documents/phase15/Dell:
- Aadhaar Card: 01_Aadhaar_Scanned.pdf
- PAN Card: 02_PAN_Wrong_DOB.png
- Bachelor's Qualification Certificate (conditional): 03_Bachelors_Wrong_University.pdf

Submit and enroll the case in Autonomous BGV Agent, enable automation and the approved owned test email configuration. Enable Phase 10 for this case in Vendor Closure, but do NOT approve sharing. Wait for workflow and vendor_prepare success. No manual LangGraph trigger is necessary. Open Document Corrections and choose this case. Expected: two reported field differences and two replacement candidates if extraction succeeds. A read-only discrepancy report is available even before Phase 10 is enabled. CSV export requires confirmation of fictional data; it contains case identifier, filenames, categories and field status names, not raw form/extracted values.

Select PAN Card in Document requiring replacement. Inspect the original form and document; confirm the document rather than the saved form is wrong. Review/edit the automatically generated reason, tick authorization and click Authorize correction. If unavailable, check current enrollment, Gmail test inbox authorization, matching owned test To/CC, fresh vendor handoff and existing correction guards. Only one active correction at a time; closed/signed-report/revoked cases cannot be corrected through this flow. Existing stale-package checks remain.

The worker sends the existing [BGV TEST] Document correction requested email with a private localhost correction link; use only the configured owned inbox. Open the link on the same machine, inspect the reason in the correction portal (8505), and upload dummy_documents/phase16/Dell/Corrected_PAN.pdf. Submit. Do not manually run analysis. Wait for workflow and vendor_prepare success for the replacement. Refresh Document Corrections, select the request under Original vs. replacement review. Expect Differences now match = 1, New text differences = 0, Remaining text differences = 0 for that PAN replacement. The Bachelor's difference still exists at case level until corrected. Repeat with Corrected_Bachelors.pdf if appropriate. Old vendor access is not reactivated; fresh human approval remains required. Open the review report to verify the new analysis and restart to verify retention.

## Optional Adobe test

Use a new Adobe case with the same reference name/DOB/education as above and the Phase 15 Adobe fixtures. Employment 1: Fictional Alpha, Analyst, 2024-01-01 to 2025-06-30. The incorrect payslip employer and incorrect service letter start date each yield one difference. Use dummy_documents/phase16/Adobe/Corrected_Job1_Payslips.pdf and Corrected_Job1_Service.pdf. The correct service letter also supplies the previously missing role.

If a valid document differs because the saved form was entered incorrectly, do not request altered evidence. This version does not implement reopening the submitted form; use a new correctly entered fictional test case. In particular, the fixture candidate name is Phase15 Test Candidate, NOT Fictional Alpha (the employer).

## Design and limitations
- Drafts are deterministic explanations based on saved AI observations, not extra model calls. Category/field differences suggest review of references and evidence. Missing or ambiguous text or extraction problems require inspection, not automatic rejection.
- Staff authorize corrections, and the existing worker sends the test notification. No real recipient routing or automatic decision. API checks the latest review digest for new UI requests under the existing case lock; old clients retain compatibility.
- First replacement review is retained within the existing correction JSONB snapshot under the same transaction as the review. Existing original bytes/review/vendor snapshot remain preserved. Legacy requests without a frozen first replacement review can only display the currently available observation, explicitly labelled; no historical reconstruction. Compared field counts are only reported on compatible Phase 15 snapshots.
- 20 Phase 16 tests and 167 previous helper tests passed against reconstructed patch files (187 total). Four offline replacement comparisons passed. Python syntax and preflight/repeat installation passed. The earlier LangGraph-specific test module was excluded because its runtime dependency was unavailable. No live Windows installation, PostgreSQL/Streamlit/worker/Gmail/Gemini API execution was tested in the build environment. Run the above live tests locally.
