# Authorized Gemini original-document analysis pilot — merge update

This update builds on the professional email and original layout merge. It is not a standalone project. No PostgreSQL migration, no new navigation, no Ollama installation and no replacement of existing .env or secrets. Existing fictional test flows and professional email templates remain unchanged. The original-document analysis pilot deliberately stops at review, not the existing fictional vendor export/closure. Do not use the local development application for general production employee data or actual vendor sharing.

Gemini can analyze ordinary PDFs and images after PyMuPDF / Tesseract extracts readable text. This update enables Gemini requests for explicitly approved cases without the old synthetic markers. It does not upload original image/PDF binary or the saved BGV form. Up to 8,000 characters of extracted text are eligible for the call. Common ID/account/contact values are masked on a best-effort basis; remaining text can still contain personal information, including names and dates of birth. This is not anonymization. Gemini suggestions must quote literal document text. Model-only contextual suggestions remain tentative, including when they agree/differ from the form; they cannot establish authenticity or automatically approve a document. Independently extracted local field values continue to be compared. Poor OCR, missing values, and model failures require local/manual review.

## Why paid configuration is required

Google's Gemini API Additional Terms distinguish free/unpaid and paid API services. The unpaid terms explicitly prohibit personal, confidential and sensitive information; paid API use requires an active billing account attached to the Cloud project. See https://ai.google.dev/gemini-api/terms. Do not assume a working API key is a paid or approved key. Do not enable a paid project or send actual records unless your organization authorizes the specific data flow, confirms applicable terms/controls and has appropriate notice/permission from the document owner. Paid billing alone is not authorization. This patch cannot independently verify billing or compliance. No key or personal record is supplied in this package. No data was transmitted to an external AI service during validation.

## 1. Merge

Pause automation and allow any running work to finish; Ctrl+C to stop the launcher. Back up current code. Unzip the update to a temporary directory and copy backend, frontend and tests to your existing project, allowing matching files to be replaced. Keep .env, secrets, DB, uploads, auth, professional email files and other code. Copy the guide optionally.

From project root:

    python -m unittest discover -s tests -p test_gemini_original_mode.py -v

Sixteen targeted tests use mocked Gemini requests, not real credentials. They cover no paid permission, no candidate consent, missing dedicated key, unlisted case, wildcard rejection, original text without dummy markers, masking of common identifiers, SDK routing to the approved key, no saved form sent, local fallback and tentative model evidence. The full runnable regression suite was also exercised; the LangGraph test module could not import in the validation environment because LangGraph was not installed. Check the live worker, database, API and UI on your machine.

## 2. Default: keep your existing free Gemini API for synthetic data only

If you do not have a specifically approved paid API project, keep the existing settings. Do not enable original processing or add a real candidate case to its allowlist. Improved local OCR and field comparisons continue working. No need for Ollama.

## 3. Enable the paid pilot for a newly approved case

a. Start the existing application and pause automation before creating a new case. Use owned, authorized test inboxes (or keep email disabled). Register a new case and copy its case ID from the recruiter dashboard. Use a fresh case that has not been submitted or shared.

b. Stop the application, then edit the existing .env in private:

    notepad .env

Add once, only after your organization's authorization and confirmation of active paid billing:

    BGV_LOCAL_AI_ENABLED=false
    BGV_LOCAL_AI_OFFLINE_CONFIRMED=false
    AGENT_ALLOW_GEMINI=true
    BGV_GEMINI_ORIGINAL_APPROVED_PAID=true
    BGV_GEMINI_ORIGINAL_API_KEY=YOUR_APPROVED_PAID_GEMINI_API_KEY
    BGV_GEMINI_ORIGINAL_CASE_IDS=YOUR_NEW_CASE_ID
    BGV_GEMINI_ORIGINAL_MAX_DOCUMENTS=3

Retain your existing GEMINI_MODEL setting. The new dedicated key is used only for the authorized original-text path, never falls back to the regular GEMINI_API_KEY, and must belong to the approved paid project. Never share the actual key or commit .env. No wildcard support; comma-separate exact authorized case IDs if needed. The max documents setting defaults to 3 and is bounded between 1 and 20 for each authorized workflow, subject to provider quota and cost. All other documents get local analysis. Start conservatively; more requests take time and may incur costs. Do not set the paid confirmation to true unless verified.

c. Restart with:

    python -m scripts.run_demo --with-worker --confirm-fictional --open-recruiter

This launcher does not restore or enable automation automatically. Ensure worker heartbeat and enable automation as appropriate. Open the case's candidate portal; authorized pilot notice appears. Complete the form and explicitly select the optional cloud-processing consent when the document owner permits it. The case proceeds with local analysis if they decline. Consent is stored in existing form JSON, including the isolated pilot flag. Save the form before uploading; final submission starts existing agent workflow. No individual document approval is required.

d. Verify http://127.0.0.1:8503 and the recruiter case workspace. In the workflow report check:
- Gemini used on N of N requested documents (N depends on pending documents, limit, extracted text, model success).
- Provider: Gemini + local comparison.
- Mode: authorized original text in saved individual review result.
- Actual comparison and tentative details display. Some files may still need local review.

Do not expect Gemini to see pixels if OCR cannot read the file; no text means no cloud call. Existing already-reviewed documents are reused for automatic workflows; start fresh or use the eligible unapproved case's explicit review workflow to request selected files again. A successful request is not a verification result.

## 4. Disable / withdraw

Pause automation first and wait for running calls to finish. Remove the case ID from the list or set BGV_GEMINI_ORIGINAL_APPROVED_PAID=false and restart. The case's saved pilot flag prevents falling back to synthetic cloud mode or fictional vendor exports even after deauthorization. No new cloud requests are permitted by that path. This does not undo a past provider request. Handle retention, deletion, authorization withdrawal and any production compliance through approved organizational processes. The pilot deliberately ends at the document review stage; the prior fictional cases still support existing full workflow. Actual vendor contact, production closure, hosting, consent management and real recipient delivery need separately approved release work.

