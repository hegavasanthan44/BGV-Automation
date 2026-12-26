# Phase 15 — Company-specific field-level document comparison

Local fictional BGV prototype only. No actual employment decisions, identity or authenticity verification, external criminal/database/reference checks or new email recipients. No actual candidate records or real employee data should be sent to Gemini. The original synthetic-only consent, test inbox, approval, closure, security and correction controls remain.

## What changed

- New field comparison runs after the Phase 14 extraction and existing category classification for individual document reviews and new automatic LangGraph analyses.
- Separate outcomes: Text match, Text differs, Missing in document (no explicit readable labelled value), No saved reference, Conflicting document values, Conflicting form values, Unclear format, Extraction needs review, Category needs review, and Ambiguous address. None indicates official verification or hiring status.
- Names, employer names, roles, addresses and qualifications use conservative Unicode/case/whitespace normalization; no fuzzy matching, transliteration, initials expansion or semantic equivalence. Dates support ISO and unambiguous day-first / English month dates. Ambiguous numeric dates are not guessed. Unknown/unreadable or conflicting values do not become matches or differences. Text differences can be format/recognition differences, so inspect originals.
- Full explicit labelled lines are extracted from local document text, including name, DOB, qualification, institution, graduation year, employer, designation, start/end dates and current/permanent address. Unlabelled or multi-line text can remain missing or incomplete. Generic Address is not assumed to be current or permanent. OCR partial/caution results and unknown/mismatched category prevent field comparisons; displayed extracted values still support review. DOCX is marked partial by Phase 14 because embedded complex content is not inspected, so field values may be available but marked for review.
- Scope depends on category. Aadhaar/PAN/passport: name/DOB (typed address if applicable); education: name/degree/institution/year; Adobe employment slot: name/employer/role/relevant dates, bound strictly to the saved slot, not guessed from document content; COI only category observation. Not all documents contain every field.
- Adobe and Dell education references come from the structured form. Dell address references come from current/permanent form fields. Dell employment evidence types were not specified in the supplied source; the form timeline is collected, but there is no fabricated evidence slot or automatic employment comparison for Dell. PwC uses existing form: only explicitly labelled education fields and a single explicitly labelled previous-employment record can be compared, not arbitrary free text or multiple jobs. PG certificate is not compared against generic graduation references. Example PwC form text: `Degree: BSc; Institution: Fictional University; Graduation year: 2022`. Previous employment text: `Previous Employer: Fictional Alpha; Previous designation: Analyst; Previous employment start date: 2024-01-01; Previous employment end date: 2025-06-30`. No new mandatory documents or template requirements are invented.
- Optional Gemini uses the existing one-request-per-selected-document flow, original synthetic marker guard, max 8,000 chars, and local deterministic comparison. Model may cite an exact complete labelled line; the value and field must match that line literally. Unsupported/hallucinated evidence is ignored. No saved form data, document images, new recipient, or additional cloud call. Actual Gemini model access was not tested here; the request and evidence validation were tested with a mocked SDK.
- Persist new rows in existing review JSONB. Existing `observation` values remain compatible with earlier dashboards, difference counts and vendor workflow. The detailed staff panel displays values/reasons; the workflow report and vendor checklist receive only field names/status counts, not new raw form/field values. Monitoring and Gmail summary retain existing behavior. Existing historical records are not rewritten. New field matches do not trigger automatic vendor approval, correction, clearance or hiring decisions.
- No schema migration, no additional dependencies, no changes to company policies, upload slots, tokens or queued work.

## Install

1. Pause automation; let active jobs finish; press CTRL+C in demo launcher. Back up project and DB privately; do not share/commit secrets, uploads, or backups.
2. Merge ZIP **contents** into the existing project root (e.g. C:\Users\USER\pwc-bgv-automation). Keep old files/folders.
3. Activate the same virtual environment used in Phase 14, if applicable.
4. Run PowerShell:

```powershell
python -m scripts.install_phase15 --check
python -m scripts.install_phase15
python -m unittest discover -s tests -p test_phase15_fields.py -v
python -m scripts.check_phase15_fields
```

Expected: preflight succeeds; installer creates a private .phase15_backups/ source backup; 27 tests pass; 13 fictional files generated and nine PASS offline sample checks. Tesseract must be installed with English language pack for the scanned/mixed sample checks. If a preflight anchor mismatch occurs, share the exact error instead of replacing files manually. The existing Phase 14 review detail panel may be absent if a custom frontend was skipped; the required workflow panel still shows field counts.

5. Start the demo with PostgreSQL running:

```powershell
python -m scripts.run_demo --with-worker --confirm-fictional --open-recruiter
```

## End-to-end test 1: Dell (scan, PNG and mixed PDF)

Create a NEW Dell / C-First / Standard / dell-standard-v2 test candidate. Use these fictional form values:

- Full name: Phase15 Test Candidate
- DOB: 2000-01-01
- Phone: 0000000000
- Current address: 12 Fictional Current Street
- Permanent address: 24 Fictional Permanent Street
- Bachelor's qualification: BSc
- Institution: Fictional University
- Graduation year: 2022
- Complete the five-year timeline using the displayed range (one Not employed period is sufficient for the demo); confirm fictional consent and save.

From dummy_documents/phase15/Dell upload:

| Category | File | Expected observations |
|---|---|---|
| Aadhaar Card | 01_Aadhaar_Scanned.pdf | Name, DOB and typed addresses match |
| PAN Card | 02_PAN_Wrong_DOB.png | Name matches, DOB differs (document 2001-01-01 vs 2000-01-01) |
| Bachelor's Qualification Certificate (conditional) | 03_Bachelors_Wrong_University.pdf | Degree/year match, institution differs (Fictional Other University) |

Confirm and submit. In Autonomous BGV Agent enroll the new fictional case and enable automation, local analysis initially (Gemini optional as before). Wait for workflow and vendor_prepare success, then reload the new case in review dashboard port 8503. **Do not manually click Run Workflow** for the automatic test. Expect 3/3 analyzed, 2 documents with field differences, 0 missing mandatory labels. Exact OCR may vary; if quality is low, inspect original and report actual observation. The "Field-level comparison report" shows counts; select each document for values and reasons. No case clearance.

## End-to-end test 2: Adobe (employment slot mapping)

Create new Adobe / ScoutLogic / Standard / adobe-standard-v2 fictional case. Same common name/DOB and education fields, current address as above. Choose one employment:
- Employer: Fictional Alpha
- Role: Analyst
- Start: 2024-01-01
- End: 2025-06-30
- Reference email: hr@example.com (fictional address; not used for sending)
Confirm and save. Four base + three employment mandatory labels (7 total).

From dummy_documents/phase15/Adobe upload:

| Category | File |
|---|---|
| COI Screenshot | 01_COI.png |
| PAN Card | 02_PAN.pdf |
| Aadhaar Card | 03_Aadhaar.pdf |
| Highest Educational Qualification Certificate | 04_Highest_Qualification.pdf |
| Employment 1 - Offer Letter | 05_Job1_Offer.pdf |
| Employment 1 - Payslips | 06_Job1_Payslips_Wrong_Employer.pdf |
| Employment 1 - Service Letter | 07_Job1_Service_Missing_Role.pdf |

Submit, enroll and let worker run. Expect offer details match; payslip employer differs (Fictional Beta); service letter start date differs (2024-02-01) and role is missing; service letter end date matches. Verify 7/7 analyzed and 2 documents with field differences. COI has no configured field comparisons. All human vendor decisions remain independent.

## Test 3: exceptions, retention and regression

- Extra folder contains 01_Conflicting_DOB.pdf (two dates), 02_Untyped_Address.pdf (generic address), and 03_Wrong_Category.pdf (Form 16 intentionally placed under PAN). Use separate new synthetic cases, not already approved records. Expected conflicts, ambiguous address or category needs review; not a pass/fail verdict.
- Restart all services and verify new workflow report and detailed review values remain.
- Existing PwC and Phase 12 preview policies, vendor approval, corrections, old reviews and closure records remain unchanged. Existing cached reviews can be reused. To deliberately upgrade an eligible unapproved historical record, use Analyze all locally and rerun LangGraph; do not modify already approved/closed or correction-pending cases. Old reports and exports remain historical.
- Optional Gemini: enable existing synthetic-only setting and select a marked sample; the provider may stay local if quota/network/model is unavailable. Do not change the recipient or send real documents.

## Validation and limitations

27 Phase 15 helper tests and 140 earlier helper tests passed (167 total) against reconstructed patches; preflight and repeat install passed. Nine offline sample checks passed using real local Tesseract for scanned/image/mixed evidence and plain native extraction for other fixtures. The earlier LangGraph-specific test module was excluded because LangGraph is unavailable in this build environment. No live PostgreSQL, Streamlit, worker, actual Gmail/Gemini API or real vendor was used here. Live testing on Windows is still necessary. Field comparison is intentionally conservative: no external verification, no fuzzy identity claims, no unstructured multi-employment inference, no official clearance, and no automatic correction emails until a separate approved workflow is implemented.
