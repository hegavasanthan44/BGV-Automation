# Phase 11.1 — Cross-checklist category classification and exception counts

Focused additive correction to Phase 11. No new packages, ports, environment variables, database tables, or migration. Python 3.10 compatible. Synthetic local testing only.

## Changes
- Upload requirements remain restricted to the case's own mandatory/optional/conditional categories. Document classification now considers the full existing 14-type BGV vocabulary plus any configured checklist labels. Form 16 can therefore be recognized in an Intermittent case as a mismatched upload.
- Literal standalone labels are preferred. Multiple ambiguous independent labels stay Unknown, rather than guessing. A longer category (Post-Graduation Certificate) is not counted twice because it contains a shorter category. A known literal category is retained if Gemini proposes a conflicting label; note the conflict for human inspection. Gemini only receives text from marked synthetic documents as before; no expanded data scope.
- Report exposes category_match_count, category_mismatch_count, category_unknown_count, category_exception_count (mismatch + unknown), and field_difference_count (documents with comparable field discrepancies).
- Existing difference_count retains its prior meaning: count documents with confirmed category OR comparable field discrepancies, once per document. Unknown is not a confirmed mismatch. inspection_count remains all cases requiring inspection incl. unavailable fields/notes; missing_mandatory only tests uploaded inventory labels. No category match is proof of authenticity or independent verification.
- New counts are saved in workflow reports and copied to new vendor manifest observations; displayed in Vendor Closure and Document Corrections, and in the older workflow panel if its known layout anchor exists.
- Cached document review gets category_classifier_version 11.1. On the next *authorized workflow execution*, pre-11.1 cached reviews are re-extracted locally if Gemini is not selected. Current 11.1 reviews are reused unless explicitly requesting Gemini. Installing does not trigger mass reanalysis or alter completed historical reports.
- New keys are only added to a vendor manifest when that workflow report actually contains them. Prior manifests remain byte-equivalent in canonical JSON and fingerprints remain valid, so older cases are not made stale merely by installation. Previously approved/closed or actively correcting cases stay locked by Phases 10–11. Never bypass these guards.

## Installation
1. Stop FastAPI, Streamlit and existing worker (Ctrl+C). Back up existing project and PostgreSQL. Extract ZIP and merge its contents into C:\Users\USER\pwc-bgv-automation.
2. From the existing project root and Python environment:
   ```powershell
   python -m scripts.install_phase11_1
   python -m unittest discover -s tests -p test_phase11_1_classification.py -v
   ```
   Installer validates before edits, saves originals in .phase11_1_backups/<timestamp>, and is idempotent. If a required anchor differs, no edits are made; share the exact error. No pip installation needed.
3. Restart the same services: FastAPI, recruiter (8501), candidate (8502), review (8503), vendor (8504), correction (8505), and the same existing agent worker. Start global automation if paused. No .env changes.

## Refresh your existing unapproved "incorrect uploaded document" case
Important: merely refreshing browser shows the already saved old report. Do not approve vendor sharing. Use admin or reviewer account to open AI review portal at http://127.0.0.1:8503, select that exact case (same ID), confirm fictional data, leave Gemini selections empty, click Run LangGraph Workflow **once**. This is a deliberate one-time refresh of the outdated saved classification cache, not part of ordinary automatic new-document operation. Do not click repeatedly. If your case has an active correction request or a granted vendor package, the existing guard prevents this; complete the targeted correction first or use a new fictional case. Never unlock a closed case.

After the workflow is saved, let the existing worker prepare the updated draft. Refresh Vendor Closure and Document Corrections, select the same case. New manifest should contain counts. Do not use old manifest or old approval. If the worker is enabled and no corrected draft appears, check agent history for vendor_prepare Succeeded on the new workflow run and refresh. New workflow difference summary may trigger a new review notification to configured owned inbox as per existing dedupe policy.

## Expected results for the exact five dummy documents
| Uploaded label | File | Local classification |
| --- | --- | --- |
| Letter of Authorization | Form_16.pdf | Mismatch (Form 16) |
| Aadhaar Card | Fictional_Vendor_Response.pdf | Unknown |
| PAN Card | PAN_Card.pdf | Match |
| BGV Form | BGV_Form.pdf | Match |
| UAN Number / PF Service History | UAN_PF_Service_History.pdf | Match |

Using the project's generated dummy PDFs, the local test produced:
category_match_count=3, category_mismatch_count=1, category_unknown_count=1, category_exception_count=2, field_difference_count=0.
difference_count=1 if no comparable field values differ. Inspection count may still be 5 because dummy docs omit comparison fields. Mandatory labels missing=0 because all categories have uploads; that does not mean correct files were received.

Then authorize one correction in Document Corrections, wait for correction email, upload correct dummy file from the private portal, wait for fresh workflow/draft. Repeat for the second wrong file. After both replacements, expect category_match_count=5 and category_exception_count=0 (for these exact dummy PDFs); do not treat this as verification clearance. Approve revised package and follow Phase 10 human vendor checks and final signed report.

## Validation
Eight added tests and 81 available earlier helper/regression tests passed on merged previous patch sources. Python 3.10 syntax parsed. Verified the exact five generated test PDFs locally and confirmed the old manifest fingerprint stays unchanged. Live Windows PostgreSQL, LangGraph runtime, Gmail and Streamlit workflow not exercised here; Phase 4 LangGraph-specific tests unavailable due missing LangGraph in this preparation environment.
