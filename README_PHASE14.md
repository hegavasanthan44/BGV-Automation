# Phase 14 — Advanced OCR and image-based document extraction

Local fictional BGV demonstration. Preserve Phase 1–13, all company policies, PostgreSQL data, private links, Gmail test-recipient restrictions, human vendor approval and closure. Do not upload real employee documents or send them to Gemini.

## What's new

- Native PDFs: extract selectable text directly, without unnecessary OCR.
- Scanned PDFs: render each page locally and use Tesseract.
- Mixed PDFs: when a page has native text and embedded raster images, extract native text and OCR the rendered page, then combine. Only exactly normalized duplicate lines are removed; uncertain/conflicting values require manual inspection.
- JPG, JPEG and PNG: use EXIF orientation (if present), flatten transparency, grayscale/autocontrast and bounded resize, then OCR. Arbitrary rotation, handwriting, tiny text, poor scans and multilingual documents are not guaranteed to work.
- DOCX: existing text and table extraction retained. DOCX embedded images and complex headers are not inspected.
- OCR word-level confidence and low-confidence-word counts, page/item details, text availability and incomplete extraction indicators.
- Explicitly labeled full name, DOB, graduation year, qualification and institution observations. Conflicting literal value observations are marked not comparable for these comparison fields, not automatically passed/rejected. Existing name/DOB/graduation-year comparison is retained. Qualification and institution are observation only until the detailed comparison phase.
- New reviews retain extraction quality and bounded literal observations inside existing JSONB records. Workflow report contains non-sensitive extraction summaries. No full raw document text is newly persisted; existing comparison fields and source files remain as before.
- Both individual review and automatic LangGraph processing use the same extractor. Existing results, old workflow records, approved exports, vendor links and fingerprints are not rewritten. Reanalysis of earlier eligible cases requires the existing manual review controls; saved historical reviews may still be reused by LangGraph.
- Local extraction uses the installed Tesseract CLI. No cloud OCR service. Existing optional Gemini text analysis still uses its original synthetic-marker and consent guards; no document image is sent to Gemini by Phase 14.

OCR confidence is a word recognition estimate only. It does not establish identity, document authenticity, educational qualification or case clearance.

### Processing bounds
Existing 10 MiB upload limit, at most ten PDF pages, 25 megapixel source image limit, up to 2500 pixels on the longest processed side, 15-second timeout per OCR process and 100-second total OCR-call budget per document. The overall document parsing time may be longer; full raw text retained for analysis is capped at 20,000 characters. The extractor reports partial, failed and blank extraction instead of silently claiming success. Temporary OCR input images are created in the system temp directory and removed after processing. Use only synthetic files.

## Install

1. Pause agent automation, wait for active tasks and stop the local demo with Ctrl+C. Make a private source and DB backup.
2. Extract the ZIP and merge its contents into the existing project root (backend, frontend, scripts, tests). Do not delete existing folders.
3. In PowerShell from `C:\Users\USER\pwc-bgv-automation`, use the same Python virtual environment as Phase 13. Install original Phase 3 packages if missing (they were already installed in the previous setup). No new Python dependencies; this upgrade replaces extraction with a bounded local Tesseract CLI.
4. Run:

```powershell
python -m scripts.install_phase14 --check
python -m scripts.install_phase14
python -m unittest discover -s tests -p test_phase14_ocr.py -v
python -m scripts.check_phase14_ocr
```

The installer checks all required anchors before source edits and makes a private .phase14_backups/ folder. If an anchor fails, send the exact error rather than forcing changes. A custom individual-document frontend may be skipped, in which case the required workflow panel still displays extraction diagnostics. Do not commit backups.

Expected 20 helper tests (the actual OCR test skips if Tesseract is absent) and six PASS diagnostic messages, including the blank image. The diagnostic generates seven marked dummy files under dummy_documents/phase14. It exits nonzero if the engine/language is missing or expected extraction fails.

### Tesseract configuration

You previously installed Tesseract at C:\Program Files\Tesseract-OCR\tesseract.exe. Phase 14 discovers this standard path automatically even if the tesseract command is not in PATH. It can also use any executable set in TESSERACT_CMD or on PATH.

```powershell
& 'C:\Program Files\Tesseract-OCR\tesseract.exe' --list-langs
```

Expected eng (English); osd may also be installed. If the executable is elsewhere, set in the same PowerShell session before launching:

```powershell
$env:TESSERACT_CMD = "C:\Program Files\Tesseract-OCR\tesseract.exe"
python -m scripts.check_phase14_ocr
```

Use the actual installed location. If needed, the same setting can be added to the private .env for the backend, provided your existing application loads .env at startup. No network is required for OCR.

5. Start local demo (PostgreSQL already running):

```powershell
python -m scripts.run_demo --with-worker --confirm-fictional --open-recruiter
```

## End-to-end test — Dell new case

Create a NEW Dell / C-First / Standard case using `dell-standard-v2`. Use fictional name **OCR Test Candidate**, DOB **2000-01-01**, contact **0000000000**, fictional current and permanent addresses, BSc / Fictional University / graduation year **2022**, and a valid complete five-year timeline as displayed in the candidate form. For an easy test choose one Not employed period covering the entire displayed range. Confirm and save.

Upload exactly these three files:

| Candidate selection | Filename | Expected extraction |
|---|---|---|
| Aadhaar Card | 02_Scanned_Aadhaar.pdf | Tesseract OCR |
| PAN Card | 03_PAN_Image.jpg | Tesseract OCR |
| Bachelor's Qualification Certificate (conditional) | 04_Mixed_Bachelors.pdf | PDF text + Tesseract OCR |

Files are generated under dummy_documents/phase14. They are intentionally generic marked text fixtures; they do not replicate real IDs or certificates. Some fields are included on all files for testing; real category-specific field applicability is future work.

Confirm and submit. Enroll the case in Autonomous BGV Agent (or enroll before submission), enable automation using fictional-only settings, and wait for workflow and vendor_prepare to succeed. No manual Run Workflow click is needed. For initial OCR test choose local only; email/Gemini optional test settings remain unchanged.

Open review dashboard on port 8503 and select the new case; reload. Expect a new 3/3 report and the “OCR and extraction quality by document” table. Check the extraction method and page details for each document. Selecting the mixed bachelor's document should reveal literal name, DOB, graduation year, qualification and institution if the review detail panel was integrated. Expect local comparison same text values for the three original comparison fields when clearly extracted. OCR text may not be exact across devices, so manually inspect uncertain results. No case clearance.

## Additional test options

- 01_Native_Aadhaar.pdf: native text only.
- 05_PAN_Image.png: alternative image format.
- 06_Blank_Image.png: no readable text; review should explicitly flag it.
- 07_Blurred_PAN.png: imperfect text; OCR may return partial, inaccurate or no text; inspect original. Do not expect a particular confidence value.

Use a separate fictional case for negative tests to avoid replacing approved evidence. Never use real personal details. If you manually rerun an eligible historic unapproved case, use Analyze all locally then run LangGraph to generate a new report. Existing approved cases remain governed by earlier freeze guards. New records automatically capture extraction quality.

## Test coverage and limitations

Phase 14 was applied to reconstructed earlier phase sources; installer preflight/idempotence, Python compilation, 20 new helper tests and 120 earlier helper tests passed, excluding the existing LangGraph-specific test module (missing LangGraph in the build environment). Tesseract ran successfully on synthetic native/scan/mixed/JPG/PNG fixtures and identified the blank fixture. No live PostgreSQL/Streamlit/worker integration was executed here. Actual Windows and automatic LangGraph test remain for the user. The installer may require adapting the UI anchors if your local customized layout differs.
