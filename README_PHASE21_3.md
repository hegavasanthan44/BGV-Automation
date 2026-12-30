# Phase 21.3 — Original document Gemini workflow

This merge adds original-file authorization to Phase 21.2. It does not require the bundled synthetic files for original-document analysis and contains no identity documents.

## Requirements

- Previous Phase 21.2 multimodal merge installed.
- Existing Python environment and project database.
- Organization-approved Google Gemini API deployment under Paid Services terms and the appropriate candidate disclosure/authorization.
- No Ollama required. Do not send real personal records to unpaid Gemini. Google prohibits submitting sensitive, confidential or personal information to Unpaid Services: https://ai.google.dev/gemini-api/terms
- The paid approval flag records a deployment administrator's authorization; it does not enable or verify billing. Use a key from the approved billed project.

## Install on Windows

Pause automation and wait until no task is running. Stop the launcher with Ctrl+C. Extract this ZIP to a separate folder (for example Downloads/Phase21_3). From your normal project PowerShell:

    python "$HOME\Downloads\Phase21_3\apply_phase21_3.py" --project . --check
    python "$HOME\Downloads\Phase21_3\apply_phase21_3.py" --project .
    python -m unittest discover -s tests -p test_phase21_3_original.py -v
    python -m unittest discover -s tests -p test_phase21_2_visual.py -v

The helper checks file hashes with newline/BOM normalization, refuses to overwrite unknown local modifications, and backs up only changed code outside the repository. If preflight fails, do not force it; compare your changed files. No database migration, email change or worker change.

## Use your original documents

1. Ensure the authorized paid project is configured. Run the application with the worker paused, create a new Dell/PwC/Adobe case, and copy its case ID and private candidate link. Stop the application again before configuring the case. Existing finalized submissions cannot retrospectively grant new consent via this patch; use a new candidate submission.
2. Open .env privately. Update existing entries rather than appending duplicates. Keep your already working GEMINI_MODEL value. Add the case ID to the comma-separated authorized list without deleting any other approved case IDs. Do not enter or commit real API keys in code or chat.

    AGENT_ALLOW_GEMINI=true
    BGV_LOCAL_AI_ENABLED=false
    BGV_GEMINI_ORIGINAL_APPROVED_PAID=true
    BGV_GEMINI_VISUAL_APPROVED=true
    BGV_GEMINI_ORIGINAL_API_KEY=<key from approved billed project>
    BGV_GEMINI_ORIGINAL_CASE_IDS=<new case ID>
    BGV_GEMINI_ORIGINAL_MAX_DOCUMENTS=3

3. Relaunch using your working command. The local review process does not require an active worker:

    python -m scripts.run_demo --open-recruiter

4. Open the candidate's private link. The BGV Form now displays an original-document processing notice, an optional text-processing consent and a separate optional whole-file Gemini consent. The candidate must personally read and select both if they agree. If they decline, local review remains available. Save the digital form, upload their actual documents in the correct slots and submit. The existing format, size and upload-quality checks still apply. No synthetic marker or supplied sample is required on the authorized original path. For education, use the appropriate actual qualification evidence according to the selected company's policy. Do not submit another person's records without authorization.
5. Open http://127.0.0.1:8503, sign in as authorized staff, choose that case. In LangGraph select Gemini Multimodal Analysis, select the actual documents (maximum per configured run), check the staff authorization and raw-file confirmation then Run LangGraph Workflow. Selected files are freshly analyzed even if a local result exists; force reanalysis refreshes the other documents too. Alternative: pick a single document in Analysis controls and click Analyze / reanalyze selected.
6. Inspect Document observations. A successful multimodal result shows the provider "Gemini visual + local comparison", extracted fields, actual category, confidence, readability, observations, evidence and page numbers. If API access or schema validation fails, the app reports a local fallback, not fabricated cloud results. If the mode is unavailable, check the new staff checklist. The review output is not an authenticity or hiring decision.

## What remains unchanged

Original files are never silently redirected to the synthetic/free-key visual mode. Separate raw-file consent is stored as a boolean in the existing form JSON (no migration). The pre-existing text-only Gemini path is unchanged. No per-document cloud submission is done by the background worker under this release; HR selects files as in Phase 21.2. The reference form stays local unless a selected document itself is a form PDF. All original file contents and sensitive extracted values require authorized access and appropriate handling.

The patch does not certify the deployment, change your email recipient safeguards, or make real vendor contact.

## Verification

Offline tests use generated non-personal inputs and a mocked Gemini service. They check native multi-page PDF, PNG and JPEG bytes, no OCR prerequisite, separate recorded consent, key separation, all policy gates, no silent fallback to synthetic processing, and previous Phase 21.2 regressions. No live original document, real candidate data, local PostgreSQL or actual provider request was used by the tests.
