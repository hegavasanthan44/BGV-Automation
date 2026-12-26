# Phase 17 — Targeted BGV form field correction (fictional local demo)

## Purpose
The supplied fictional case has saved Institution "frictional university" while its corrected Bachelor's certificate says "Fictional University". Do NOT change a valid certificate to match a wrong reference. Use an authorized correction of the submitted reference field. This is not identity verification or a hiring decision.

## Installation
1. Pause automation, wait for any active processing to complete and stop the demo launcher with Ctrl+C.
2. Privately back up your project and PostgreSQL database. Extract this ZIP and merge its contents into the existing project root. Keep earlier phases, .env, and local private secrets unchanged. Activate the existing Python environment.
3. In PowerShell from the root:

```powershell
python -m scripts.install_phase17 --check
python -m scripts.install_phase17
python -m unittest discover -s tests -p test_phase17_form_revision.py -v
```

Expected: preflight passes, installer creates private .phase17_backups/ and 16 tests pass. Preflight catches unexpected source anchors before modifying integration files. If it fails, stop and share the error. No new dependencies, database schema change, routes, permissions, ports or Gmail scopes. The unit test generates marked fictional Phase 16 replacement fixture files and checks actual local PDF text extraction. It does not send email or touch the database.

4. Start PostgreSQL and then:

```powershell
python -m scripts.run_demo --with-worker --confirm-fictional --open-recruiter
```

## Test the existing case
1. Confirm the case has no open correction, is not closed, signed-report requested/uploaded, or otherwise revoked. It must already be configured in Vendor Closure (Phase 10), enrolled with email authorization for the two owned test inboxes, and automation enabled. Wait for workflow and vendor_prepare to succeed. Do not approve vendor sharing.
2. Recruiter portal → Document Corrections → select Phase15 Test Candidate / Dell / Standard / DELL-BGV-3AC72668F1784496B7E1B00443294DD5. Existing discrepancy report should show one text difference.
3. Scroll past the existing document replacement controls to **BGV form field correction**. Select **Institution**. Saved value should be "frictional university". Inspect the certificate and the original form manually. Review the draft reason, confirm authorization, and click **Authorize form correction**. Do NOT click the earlier document-only Authorize correction button.
4. The existing correction worker sends **[BGV TEST] Form field correction requested**, using the same owned test To/CC as the document correction. No raw reference field values are put in the email. Wait for the test email; the reserved/uncertain send policy is unchanged. Existing agent job action remains document_correction (shared infrastructure); distinguish mail by its subject. No manual replay.
5. Open the private localhost link (port 8505) on the same machine. Only the authorized Institution field should be editable. Replace "frictional university" with "Fictional University". Confirm fictional correction and click Submit form correction. No file upload is shown. The link closes; old vendor access remains superseded.
6. Wait for automatic workflow and vendor_prepare success. Do not click a manual analysis button. All current cached document reviews are invalidated (archived first); the worker reanalyses all 3 preserved original/current document uploads against the revised form. Previous document IDs, bytes, upload timestamps, and original submission timestamp stay unchanged.
7. Reload Document Corrections. Expect 0 replacement candidates, 0 reported text differences, and 0 review-first if the other comparisons all remain comparable. In Form revision history choose the Institution request. Verify original/revised values, notification acceptance, and first workflow ID and table. Institution should change Text differs → Text match.
8. In the 8503 review dashboard select the Bachelor's certificate: form and document institution both read Fictional University. Other values must stay unchanged. Verify old correction history still exists. Restart and recheck.
9. Vendor Closure: fresh approval still required. Verify the previous grant/link cannot be reused (if one existed); independently inspect the new package. Use fictional vendor results only. Do not mark real case complete or contact any real vendor.

## Supported scope and limitations
- One allowlisted field per request, currently reported as Text differs by Phase 15, whose saved reference value still matches the current form. Supports structured education qualification, institution, graduation year for Dell and Adobe, and corresponding explicitly labelled unique legacy PwC education fields. Common current address and DOB, plus Dell permanent address, are supported when a field-level difference exists. DOB uses ISO YYYY-MM-DD.
- No unrestricted form reopening, full-name / identity record changes, consent changes, email changes, employment-slot/timeline changes, or arbitrary JSON edits. No automatic selection of the correct value from AI output. Candidate controls the revised value after recruiter authorization. Legacy education without one explicitly labelled field is not eligible. Unchanged structured employment timelines and checklist remain preserved.
- Reuses DocumentCorrection as a tagged form revision record to preserve the single-open-case constraint, token hashing, existing email deduplication, and freeze/revocation controls. Original form JSON bytes and original review observations are retained in PostgreSQL; revised snapshot and first post-revision workflow comparison are stored in prior_snapshot.phase17. This is not a general-purpose immutable audit system. The older document-only correction history is rendered separately.
- Prior vendor snapshot retained, old token never reactivated. The first complete workflow is retained; subsequent current results may change. A form edit never makes an official pass/clearance decision. No new email routing, real candidate data, production deployment, or new external model call beyond the existing synthetic-only worker settings. The agent may use existing configured Gemini mode on fresh marked test docs.
- Only existing supported fictional case types and an eligible fresh package. Expired or blocked corrections retain the existing Phase 11 limitations; contact recruiter rather than reusing a stale link. Closed and signed-report-stage cases remain blocked.
- The patch was checked against a reconstructed Phase 16 fixture, not your live Windows project. 16 new helper/fixture tests passed, including actual original vs corrected university reference comparison on the Phase 16 certificate. Live PostgreSQL, worker, Gmail, Streamlit and LangGraph runtime are not available here. Test the full integration locally before considering delivery.
