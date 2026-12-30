# Gemini-only startup compatibility repair

The paid multimodal merge removed apply_visual, but the Phase 21.4 review
pipeline still imported it. This package connects both existing analysis
routes to review_bytes and restores the original/synthetic readiness helpers.

Stop services before applying. Extract the ZIP into a separate folder. In the
existing project root run:

    python "$HOME\Downloads\GeminiRepair\apply_gemini_repair.py" --project . --check
    python "$HOME\Downloads\GeminiRepair\apply_gemini_repair.py" --project .
    python -m unittest discover -s tests -p test_gemini_startup_repair.py -v
    python -c "from backend.utils.review_pipeline import process_review, should_reuse; from backend.utils.visual_document import enabled, synthetic_ready; print('Gemini imports OK')"
    python -m scripts.run_demo --open-recruiter

Adjust the extracted folder path if needed. Stop if the preflight reports an
unexpected version; do not manually overwrite it. Original changed source
files are backed up to a temporary directory outside the project.
No .env values, credentials, case data, schema, or emails are modified.

This repair retains the Phase 21.4 review/workflow API, original policy, and
frontend. Choose Gemini Multimodal Analysis in the review dashboard, select
the document, then explicitly confirm the raw-file request and reanalyze.
Original processing still requires authorized paid configuration, both
candidate consents and the HR request. All-case scope is supported by the
existing BGV_GEMINI_ORIGINAL_ALL_CASES=true setting. Legacy text mode and
local mode now produce unavailable observations (no OCR, no external send).
Do not use Analyze all locally if you wish to retain saved visual results.
The older UI retains local/legacy labels: these are no longer extraction
methods. Agent jobs do not silently send original file bytes under legacy
requests. Existing saved records may be reused; select Gemini for fresh
analysis. Discrepancy suggestions require human review.

The PDF/image preflight validates actual file structure and limits; document
classification and readability happen in the approved Gemini analysis.
PDF-to-image fallback is rasterization, not OCR. DOCX is not supported by
the direct-file module. OCR compatibility stubs remain for historical imports
and reports; no Tesseract executable is needed on the active review path.

Tests: eight focused unit tests with actual generated in-memory test files,
mocked provider response, no real candidate information or network calls.
Older OCR/obsolete interface tests may no longer apply. No live Gemini
request, Windows server launch, or existing database was tested here.
PostgreSQL migration is not included.
