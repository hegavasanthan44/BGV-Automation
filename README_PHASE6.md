# Phase 6 — Matrix/manual vendor handoff

Additive update for the existing Python 3.10 FastAPI + PostgreSQL + Streamlit project (Phases 1–5). Matrix is a configurable label; official vendor templates and access have not been supplied. This is a fictional localhost prototype, not an actual Matrix integration. Never use real candidate or employee information, contact a real vendor, send actual documents, or treat a report as clearance.

## 1. Merge

Stop the servers, back up your project, extract the ZIP, and merge its contents into C:\Users\USER\pwc-bgv-automation. Do not replace backend/main.py or frontend/app.py. Those files are intentionally not included. The new files do not overwrite earlier phase modules. Run from the project root using your existing environment:
```powershell
.\venv\Scripts\Activate.ps1
python -m unittest discover -s tests -p "test_vendor_handoff.py" -v
python -m scripts.make_dummy_vendor_report
```
No new dependencies beyond Phases 1–5 are needed. If your virtual environment has a different folder name, activate that one. The PDF generator requires PyMuPDF, already used in Phase 3.

## 2. Register the backend

In backend/main.py, alongside existing route imports, add:
```python
from backend.routes import vendor
```
Below your existing router registrations add:
```python
app.include_router(vendor.router)
```
Startup's existing Base.metadata.create_all creates vendor_handoffs, vendor_events and vendor_reports. It leaves existing tables intact.

## 3. Register the frontend

In frontend/app.py, with the existing email_panel import, add:
```python
from vendor_panel import render_vendor_panel
```
Add "Vendor Handoff" to your existing sidebar navigation list (keep other pages):
```python
page = st.radio("Navigation", ["Dashboard", "Create BGV Case", "View BGV Cases", "Email Communication", "Vendor Handoff"])
```
Inside the existing main try/if/elif block, directly after the Email Communication branch and before Dashboard:
```python
    if page == "Email Communication":
        render_email_panel()

    elif page == "Vendor Handoff":
        render_vendor_panel()

    elif page == "Dashboard":
        # Keep your existing Dashboard code here unchanged.
```
Do not paste a second main try block or delete other branches. If the first condition is different in your customized version, add the Vendor Handoff elif alongside other existing page branches. Keep indentation consistent.

## 4. Start
Keep GMAIL_ENABLE_SEND=false in .env for Phase 6. No Gmail connection or OAuth changes are necessary.
```powershell
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```
Separate terminal:
```powershell
python -m streamlit run frontend/app.py --server.address 127.0.0.1 --server.port 8501
```
Open http://127.0.0.1:8501; choose Vendor Handoff. API docs: http://127.0.0.1:8000/docs.

## 5. Functional tests
1. Select a submitted fictional Full BGV case with a saved LangGraph workflow report. Confirm fictional data. Prepare / refresh vendor handoff. Expected: Prepared, automatically built checklist, document inventory and draft using the saved report. Unsubmitted cases or cases without workflow report are blocked.
2. Read the latest report in the review portal. Check mismatches and conditional labels. Confirm the human-review checkbox, then approve. Expected: Approved. This approves only fictional package export, not candidate clearance.
3. Generate test ZIP and click Download. Open it locally. It contains a README, manifest.json, email_draft.txt and uniquely numbered uploaded dummy documents. No raw candidate form database values, API keys, portal links or recipient addresses are included; an uploaded BGV Form file itself is included like other files. The draft exported is the original deterministic template, not any edits you made to the text area. Keep all files private. Prototype cap: 50 MiB of uploaded files.
4. Simulate a manual test handoff locally. No email need be sent. If you choose to test email manually, use only your own test inbox and dummy files, never an actual vendor. Enter a dummy reference (e.g. MATRIX-TEST-001), confirm the handoff action and record it. Expected: Handoff recorded, checklist Requested, vendor_status In Progress in the existing case. There is no automatic send or confirmation of delivery.
5. Update one check to Needs clarification or Response received, adding a fictional note. Verify follow-up draft lists the still-open categories. It is copyable only; not sent or scheduled.
6. Upload dummy_documents/Fictional_Vendor_Response.pdf. Expected: Response received and report metadata; second upload of same bytes rejected. Retrieve the stored file for local human review. Upload only dummy PDFs (10 MiB max); header check does not verify file authenticity. No automatic report interpretation or official check result.
7. Repeat for a fictional Intermittent BGV case.
8. Restart backend and Streamlit. Verify records, references, notes, history and report downloads remain. The original verification checklist decision fields, signed report state and overall case stage are intentionally untouched.
9. On another fictional case, prepare and approve. Rerun LangGraph (or rerun individual document analysis and then LangGraph) before generating a package. The old approval must be rejected. Prepare / refresh and reapprove. Once handoff is recorded, replacing the handoff is intentionally blocked in this version.

## 6. PostgreSQL verification (pgAdmin Query Tool)
```sql
SELECT case_id, stage, vendor_reference, created_at, updated_at
FROM vendor_handoffs ORDER BY updated_at DESC;
SELECT case_id, event, created_at FROM vendor_events ORDER BY created_at DESC;
SELECT case_id, filename, size_bytes, sha256, created_at FROM vendor_reports ORDER BY created_at DESC;
```

## Architecture and limitations
- Handoff is a separate tracked lifecycle, with a single record per case and activity history. Preparation is idempotent for an unchanged manifest. Approval is bound to the inventory and latest workflow run; changed reviews require another workflow run and approval. Case-row locks serialize vendor state changes. A package generation log records generation, not proof of download/sending.
- Human approval checkboxes are local prototype gates, not authenticated approval or a tamper-proof compliance log. All routes must remain bound to localhost and all test cases fictional. Production requires authentication, RBAC, data protection, approved vendors and transfer methods, retention and audit policy. Existing local routes are not production security controls.
- The original case vendor_status becomes In Progress only after manual handoff is recorded. The vendor panel tracks individual response states separately; these do not overwrite official verification decision fields or overall status. No automatic clearance, rejection, vendor authenticity determination or email access.
- Designed for Phase 7 automation: independent API actions and deterministic helpers allow event-triggered preparation and follow-up draft building; approval and real vendor handoff remain human-controlled. No scheduling, auto sending, Gmail read permissions or background workers in this update.
- Vendor report handling is local PDF storage, duplicate detection and retrieval for human review; not NLP report interpretation. A new official template can be incorporated once authorized and supplied.
- Ten pure helper tests passed and all included Python files compile. Full FastAPI/PostgreSQL/Streamlit integration and real workflows need testing on your existing Windows project; it was not accessible here.
