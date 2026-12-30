# Phase 21.2 — HR-triggered Gemini multimodal review
Merge-only update for pwc-bgv-automation(2), Phase 21, and the previous multimodal merge. Stop all project services and make a private backup first. Extract this ZIP into your existing project root, retaining its folder structure; replace matching files. The ZIP includes only review-related source, tests, and four generated fictional samples. It contains no .env, keys, credentials, database exports, or candidate records. No migration, new dependency, email, vendor or candidate portal changes.

## Configure
Use the existing GEMINI_API_KEY and GEMINI_MODEL that passed your standalone live PDF test. In the existing .env, retain a single copy of each setting:
AGENT_ALLOW_GEMINI=true
BGV_LOCAL_AI_ENABLED=false

The fictional visual mode uses GEMINI_API_KEY. It does **not** require a paid key or paid approval flags. If you do not have a genuinely authorized paid deployment, set BGV_GEMINI_ORIGINAL_APPROVED_PAID=false and BGV_GEMINI_VISUAL_APPROVED=false. Do not set fake consent or add the actual candidate case ID to a pilot allowlist as a workaround.

Only the exact SHA-256 fingerprints of the four supplied samples pass the fictional raw-byte guard, even with empty OCR. Do not modify or re-save those files. A marker, file name or HR checkbox alone does not prove the entire file is fictional. Other arbitrary files never enter this raw-byte free mode. The prior text-only synthetic route is preserved unchanged. Paid visual requires previous paid configuration, allowlisted case, separate authorized key, recorded original-text consent AND separate explicit whole-file consent (gemini_visual_consent=true). The current candidate portal only records consent for extracted text, so paid visual remains unavailable until an authorized full-file consent workflow is implemented. Don't edit consent in PostgreSQL. No real original files should be sent through the sample mode.

## Test locally on Windows PowerShell
python -m unittest discover -s tests -p test_phase21_2_visual.py -v

Expected: 13 tests pass. No network calls in tests; mock SDK and actual local file rendering used. The changes were syntax-checked for Python 3.10. Dependencies already installed in your project; no need to reinstall. In our environment the four sample files passed the existing real local OCR/preflight. Existing suites: 4 multimodal, 16 original Gemini mode, 3 Phase 21 intelligence, 17 layout/professional email, 27 Phase 15 field comparison tests passed. No live PostgreSQL/Streamlit or live Gemini API test of this patch was performed here; your previous standalone live PDF test succeeded on your own system.

## Run
Pause the autonomous agent and stop existing services before merging. For this manual review test use:
python -m scripts.run_demo --open-recruiter

Keep PostgreSQL running. Do not enable the background worker for this test. Use admin or reviewer staff login and open http://127.0.0.1:8503 after candidate submission. Other staff permissions unchanged.

1. Create a NEW fictional Dell Standard case; use controlled test inboxes and fictional data only. Do not use your existing actual identity case or enable email automation. Open the candidate portal from the generated private local link.
2. Fill the form: Demo Candidate; DOB 2000-08-23; B.Tech; Fictional University; graduation year 2025. Provide any other mandatory data using invented values and satisfy the existing Dell timeline validation. Use the applicable existing collection policy.
3. In phase21_2_samples upload Aadhaar_Card_Synthetic.png to Aadhaar Card and PAN_Card_Synthetic.pdf to PAN Card; optionally upload Bachelors_Qualification_Certificate_Synthetic_Scan.pdf under the Bachelor's Qualification Certificate conditional slot. The alternative PAN_Card_Synthetic.jpg can be used in a separate fresh case or via the existing correction workflow. Do not upload two PAN variants to the same slot if the portal limits uploads. The original upload preflight still requires readable local text; OCR must be installed for image/scan upload. Visual review itself does not depend on OCR text.
4. Submit and open Document Review. In LangGraph case workflow, select Gemini Multimodal Analysis, select the supplied samples (up to 3), confirm both fictional-data and selected-file raw-byte authorization, optionally tick Force reanalysis of all documents, click Run LangGraph Workflow. With force checked, non-selected docs are freshly analyzed locally. Selected Gemini docs always get fresh review, even without force.
5. Inspect chosen doc. "Gemini visual + local comparison" and a Gemini multimodal observations panel are success indicators. Actual model output may differ from sample expectations. Visual classification remains separate from local classification; model-only fields remain tentative, low confidence/conflicting values require human review. No hiring or authenticity decisions. Dynamic field values are shown exactly as returned, with nulls; name aliases are mapped for existing comparisons. OCR may still be poor.
6. For one document: select it under Document checklist; choose Gemini Multimodal Analysis; confirm both checkboxes and press Analyze / reanalyze selected. This always replaces its saved review. The LangGraph summary remains historical until a new workflow. Run workflow again if needed to refresh summary and package. Existing freeze locks/approval invalidation remain enforced.
7. If an API error or authorization block occurs, read the visual status and notes; local fallback is saved, not fabricated Gemini output. If client times out, refresh before retrying. The older automatic worker continues its legacy local/text path; no raw visual request is made automatically. No additional Gemini text call occurs on an explicit visual run.

## Files included
backend/utils/visual_document.py — direct bytes, PDF render fallback, JSON schema, guards, aliases.
backend/utils/visual_fixtures.py — fixed sample fingerprints.
backend/utils/review_pipeline.py — visual-first shared pipeline; fallback.
backend/utils/field_comparison.py — retain both conflicting values and source uncertainty.
backend/routes/review.py, backend/routes/workflow.py — explicit request options and fresh analyses.
frontend/review_app.py, frontend/workflow_panel.py, frontend/visual_panel.py — existing reviewer UI only.
tests/test_phase21_2_visual.py — tests.
phase21_2_samples/ — four unmistakably fictional fixtures.

Provider response and OCR are unverified observations, not authorization for vendor sharing. Current storage uses the existing DocumentReview JSON; full output is available to authorized staff in the review interface. Original document processing needs an approved data-handling and retention workflow before enabling any real-person analysis.
