# BGV ordinary document layout + professional communication update

Merge-only update for the combined professional automated workflow project with AI review colours. No database migration, no new navigation, no phase installer, no replacement of your project or credentials. The merge contains only changed backend modules, a regression test and this guide. Back up existing code privately first. Never include .env, database backups, candidate documents, exports or secrets in Git or a shared ZIP.

## 1. Merge and verify (Windows PowerShell)

1. Pause automation and wait for running jobs. Stop the demo with Ctrl+C. Back up your existing project code.
2. Extract this ZIP into a temporary folder. Copy its `backend` and `tests` folders into your existing `pwc-bgv-automation` project and confirm overwrite for matching files. Copy this guide optionally. Keep all other folders and files. Do not replace .env or secrets. This is not a standalone application.
3. From the existing project folder run:

    python -m unittest discover -s tests -p test_layout_professional_email.py -v

The update introduces no extra Python package dependencies. Existing project requirements, including OCR libraries and Tesseract, still apply. If the runtime is missing dependencies, use the existing requirements-all.txt and the project's setup guide. In the validation environment the 17 update tests passed, including real Tesseract extraction from a plain PNG and raster-only PDF. 322 regression tests passed including the new tests; the separate LangGraph test could not import because LangGraph was not installed in this environment. No live Gmail, Gemini or local-model call was made during testing. The local model response was mocked. The existing worker, database and portal should be checked on your computer.

## 2. Professional emails

Open the existing .env file (do not overwrite it):

    notepad .env

Add or update these keys once:

    BGV_EMAIL_STYLE=professional
    BGV_MAIL_ORGANIZATION=BGV Operations
    BGV_MAIL_SUPPORT_EMAIL=

Use your organization's name and support mailbox only if authorized. The support line is omitted if unset. The candidate's name is included only for the explicitly authorized role-specific candidate recipient. Company, BGV type, actual saved checklist, private portal link and actual available link expiry are included. No invented document list, deadline, OTP sign-in or corporate sender. If the application has no deadline configured, the email does not invent one. The templates are plain text with clean paragraphs, numbered checklist and sign-off, and cover invitation, missing reminder, AI review summary, document/form correction, vendor invitation, signed report request, recorded closure and the manual handoff draft. Professional mode removes the literal [BGV TEST] subject prefix and replaces development-fixture boilerplate. The emails still state the actual local link limitation, and recipients and send permissions remain restricted by the existing prototype. Default when the key is absent is the previous test wording.

This changes future messages only. Gmail OAuth identity, role routing, confirmation, deduplication, CC, retained send records and no-blind-retry behavior are unchanged. A previously accepted invitation is not resent solely because the wording changed. Gmail acceptance does not prove delivery. Links are currently localhost only; a recipient on a different device cannot open them. Do not use real third-party addresses or transmit real candidate records with this local prototype. Production use needs an approved hosting, privacy and security configuration.

## 3. Original-style PDFs and images

The enhanced inherited pipeline supports text PDFs, scanned PDFs, mixed PDFs, PNG, JPG and JPEG within the existing upload and OCR limits. DOCX text remains supported as before (embedded images not fully inspected). Password-protected or unreadable files need a readable copy. It detects common Aadhaar and PAN headings/issuer cues, recognizable school marksheets, and degree evidence for applicable company collection slots. It reads explicit name/date/qualification/institution/year labels on the same line, next line or in common table layouts. For certificate prose or unlabelled Aadhaar names, literal values are surfaced as tentative observations. Category mismatches are based on content, not a renamed file; uncertain extraction remains orange. Upload policy still rejects strong category mismatches and wholly unreadable documents. No original document is created or changed by this update.

Field comparisons use independently extracted text; they do not search for the expected form value to manufacture a match. No guessed name, model-only inference or OCR uncertainty is marked as a confirmed textual match. Fields without readable evidence stay empty. A textual match is never identity/authenticity or verification clearance. Review vendor evidence separately.

Category classifier version moves to 11.2, so eligible older cached analyses are refreshed on the next explicitly run workflow. For an already-reviewed open, unapproved case, use the review workspace to rerun Analyze all locally, then run the workflow to refresh its saved report; existing approval/closure guards still apply. Do not change closed or frozen historical packages.

## 4. Optional automatic on-device AI

The core extraction improvements work without any AI service or new install. If ordinary text layout rules miss an applicable field, you can enable an optional model on the same machine, to help extract literal evidence. This is not Gemini and not a cloud vision model.

Install Ollama for Windows from https://ollama.com/download/windows. Download the local model once:

    ollama pull llama3.2:3b

Before any document analysis, configure the actual Ollama server in local-only mode by setting `OLLAMA_NO_CLOUD=1` in its service/app environment, or by setting the `disable_ollama_cloud` property to true in the existing %USERPROFILE%\.ollama\server.json file. Preserve any other configuration properties. Restart Ollama and confirm its log reports "Ollama cloud disabled: true". See https://docs.ollama.com/faq. Do not proceed with local AI unless you have confirmed this setting on the actual running server.

Add the following to the project .env only after that configuration:

    BGV_LOCAL_AI_ENABLED=true
    BGV_LOCAL_AI_OFFLINE_CONFIRMED=true
    AGENT_ALLOW_GEMINI=false

The app uses the fixed locally downloaded llama3.2:3b model through http://127.0.0.1:11434/api/generate with no external URL, proxy or redirects. See https://docs.ollama.com/api/generate. Neither the candidate form nor raw document bytes are sent to the model. Bounded extracted text alone is supplied; the model is called automatically for missing applicable fields in new analyses, independently of the old Gemini selection checkbox. It must return a literal value and exact source quote. Unconfirmed suggestions appear as "Extraction needs review", not a green pass or clearance. If no text can be extracted, no AI request is attempted. If the model is unavailable, local results are retained and the observation notes explain the fallback. The actual model was not installed/run in the validation environment; test on your system. Model latency and quality depend on your hardware. If you do not want to set up the model, leave the two BGV_LOCAL_AI flags false or absent; local PDF/OCR parsing still works.

Original documents are never automatically forwarded to Gemini in this merge. External Gemini retains the existing synthetic-only guard and is additionally blocked when local AI mode is selected. Sending actual candidate identity or employment data to an external provider requires a separately authorized, configured deployment with appropriate privacy/security and candidate notice; do not bypass these protections. Existing local prototype case/recipient safeguards remain.

## 5. Restart and verify

    python -m scripts.run_demo --with-worker --confirm-fictional --open-recruiter

Leave the automation setting as you intend; the launcher does not enable it. Verify staff login and agent heartbeat. Use authorized owned inboxes and synthetic ordinary-layout documents. Create a new case and check the invitation's subject, greeting, company, numbered checklist, actual expiry, link and CC. Save a candidate form and upload representative clear documents, including a native text PDF and an image-only PDF. Try an intentionally incorrect category: a readable school marksheet uploaded in a PAN slot must be rejected when content is recognized. Submit the correct documents and wait for the existing worker. Open View BGV Cases, inspect saved fields, category and OCR data, and verify the workflow report. If a field is missing, check the local-AI setting and evidence; do not assume extraction has verified the person. Check the reminder, review notice, corrections, vendor handoff, signed-report request and closure emails as the relevant workflow stages are reached. Continue to require authorized human vendor sharing, vendor results and recruiter closure. There are no new email sends or background processes triggered merely by extracting this ZIP.

