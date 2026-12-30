# HR Comparison Review — additive merge
For the existing Multi-Company BGV Automation Agent with the Gemini comparison upgrade (15.1-gemini) installed.

## What changes
- On Recruiter > BGV cases > Documents & AI and BGV Document Review, inspect a saved document and expand **HR Comparison Review**.
- For eligible, readable, category-matching Gemini observations, record an evidence-based initial-expansion interpretation, confirmed date order, actual text difference or unresolved interpretation. The app calculates date consistency using the confirmed order; the reviewer cannot force a text match for a differing date.
- Load and optionally download the private original PDF/image explicitly. Original-file retrieval requires an authenticated staff session, matching case/document IDs and a valid stored checksum. Do not forward originals or enter sensitive identifiers into review comments.
- Review comments, staff identity, time and interpretation are recorded as a separate append-only journal. The most recent 50 events for the selected document are shown; current interpretations are tied to the same case, document hash, form, saved Gemini evidence and review timestamp. Historical annotations remain stored, even when a document is replaced; the panel only displays the selected document's own history.
- This is a human interpretation of compared text, never identity verification or an employment decision. It does not change Gemini findings, AI counts or colors, trigger mail, create correction requests or change vendor decisions. Use the existing Corrections workspace after independent inspection when a real document/form correction is appropriate.
- Recording is locked during pending corrections or approved vendor sharing/closure, using existing locks. Older/uncertain/category-mismatched analyses are not eligible for the controlled interpretations.

## Installation (Windows PowerShell)
1. Sign in to the recruiter portal, pause automation, wait for in-flight work and stop the launcher using Ctrl+C.
2. Extract this ZIP into a separate folder, e.g. `$HOME\Downloads\HRComparison`. Do not blindly replace directories.
3. Open PowerShell at your project root (`pwc-bgv-automation`).
4. Review the merge:
   ~~~powershell
   python "$HOME\Downloads\HRComparison\apply_hr_comparison.py" --project . --check
   ~~~
   Expected: 9 planned edits on the matching base. If preflight reports unexpected local files, stop and share just the filenames and error; the installer refuses to overwrite unknown modifications.
5. Apply and verify:
   ~~~powershell
   python "$HOME\Downloads\HRComparison\apply_hr_comparison.py" --project .
   python -m unittest discover -s tests -p test_hr_comparison.py -v
   python "$HOME\Downloads\HRComparison\apply_hr_comparison.py" --project . --check
   ~~~
   Expected: 13 tests OK; planned edits: 0 after installation. The installer stores a private backup of the original modified source files.
6. Start PostgreSQL (if not already running), then:
   ~~~powershell
   python -m scripts.run_demo --with-worker --confirm-fictional --open-recruiter
   ~~~
   The existing startup calls SQLAlchemy create_all and creates one additional table, hr_comparison_reviews, if absent. No existing tables are altered. The database user must be able to create the new table. No extra Python package or environment variable is required.

## Verify in the UI
1. Open http://127.0.0.1:8501, sign in, open BGV cases, select a previously reviewed case, then Documents & AI. Alternatively use http://127.0.0.1:8503.
2. Select an identity document with a saved Gemini comparison showing a name-initial variation or ambiguous numeric DOB. Expand HR Comparison Review.
3. Load the original, inspect it privately and compare it with the saved reference. Select Full name. If independent evidence confirms the initial expansion, select Confirm initial expansion. Otherwise select actual difference or leave unresolved. Enter a meaningful comment, check the attestation and save.
4. Select Date of birth. Confirm DD/MM/YYYY or MM/DD/YYYY only if supported by the document or reliable source evidence; otherwise leave unresolved. The selected order is used to compute consistency with the reference. Do not choose an order merely to make the values agree.
5. Save, reload, and inspect Current HR interpretations and Recent HR review history. Verify the AI comparison and color are unchanged. No document is sent to Gemini by this action.
6. Repeat after a new review or form change; previous events should be marked historical or retained against the replaced document. On locked vendor/closed cases the panel should be read-only.

## Verification scope
39 automated Python tests passed in a reconstructed checkout (13 new HR policy, route wiring/security and source compatibility checks; 26 prior comparison, automation and direct Gemini checks). The merge installer was tested against the reconstructed base and its repeat preflight reported zero edits. Tests use fictional in-memory values and mocked Gemini calls. The live PostgreSQL journal, Streamlit interaction and authenticated original-file endpoint still need the Windows smoke test; this environment lacks SQLAlchemy and Streamlit. No actual candidate files, key, token, mail, or database were accessed or included in the ZIP.
