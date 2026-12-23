# PWC BGV Automation — Phase 2 update

This is a complete **update to your already working Phase 1 project**, not a replacement for your database or entire project. Python 3.10 syntax is supported. Keep your existing virtual environment, .env, PostgreSQL database, backend/database.py, backend/models/bgv_case.py, backend/models/db_models.py, backend/utils/checklist.py, and existing package __init__.py files.

## 1. Back up and install

1. Stop both existing FastAPI and Streamlit terminals using Ctrl+C.
2. Make a backup of your existing project folder (leave the password-containing .env private).
3. Extract the ZIP into a temporary folder.
4. Copy the **contents** of the extracted folder into C:\Users\USER\pwc-bgv-automation (your actual project root). Merge matching directories and replace only the five files listed below. Do not put the update inside a nested phase2 folder.
5. Open that project in VS Code. In PowerShell from the project root, run:

```powershell
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements-phase2.txt
python -m pip freeze > requirements.txt
python -m unittest discover -s tests -v
python scripts/make_dummy_documents.py
```

If PowerShell blocks activation, use the interpreter explicitly, e.g. ` .\venv\Scripts\python.exe -m pip install -r requirements-phase2.txt`. Do not share .env or actual credentials.

Existing files replaced:
- backend/main.py (registers candidate router and tables)
- backend/routes/recruiter.py (generates links and exposes submission summary)
- frontend/api_client.py (new API calls)
- frontend/app.py (complete recruiter dashboard, retained editable vendor and BGV type dropdown)
- .streamlit/config.toml (explicit high-contrast light theme, 10 MB uploader limit)

New files:
- backend/models/candidate_models.py
- backend/models/candidate_form.py
- backend/routes/candidate.py
- backend/utils/candidate_security.py
- frontend/candidate_app.py
- requirements-phase2.txt
- tests/test_phase2_helpers.py
- scripts/make_dummy_documents.py

No change to your old verification_cases table is necessary. SQLAlchemy will automatically create candidate_access, candidate_submissions and candidate_documents on startup. Existing rows remain in verification_cases. Create a backup first.

Add dummy_documents/ to .gitignore. Your .env and venv/ should already be excluded.

## 2. Run three terminals

From the project root, activate the same virtual environment in each terminal.

Terminal 1:
```powershell
.\venv\Scripts\Activate.ps1
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```

Terminal 2:
```powershell
.\venv\Scripts\Activate.ps1
python -m streamlit run frontend/app.py --server.address 127.0.0.1 --server.port 8501
```

Terminal 3:
```powershell
.\venv\Scripts\Activate.ps1
python -m streamlit run frontend/candidate_app.py --server.address 127.0.0.1 --server.port 8502
```

Recruiter URL: http://127.0.0.1:8501
API docs: http://127.0.0.1:8000/docs
Candidate URL: the tokenized link produced by the recruiter after creating a case. Visit from the same laptop.

## 3. Testing the end-to-end flow

1. Create a new Full case using fictional data, for example Demo Candidate, demo@example.com, recruiter@example.com, Matrix, vendor@example.com. Copy the generated candidate link.
2. Open the candidate link in another browser tab. Do not open a bare port 8502 address without the token.
3. Save the digital BGV form using fictional details only. Example: birth date 2000-01-01, phone 0000000000, address "Demo Test Street", graduation "B.Tech, Demo College, 2025", employment "Not applicable — fresher". Select the prototype consent checkbox.
4. In Documents, select each mandatory document label and upload its matching fictional PDF from dummy_documents. Use distinct test files, not one repeated file. For the earlier Full checklist: BGV Form, Letter of Authorization, Aadhaar Card, PAN Card, UAN Number / PF Service History, Graduation Certificate. Follow the actual checklist shown by your case.
5. Observe that mandatory categories become Received. Optional and conditional labels remain visible. Do not treat a received file as genuinely verified.
6. Review & Submit: verify the saved form and mandatory document collection, acknowledge the submission review and submit. Expected: Awaiting AI Review; vendor status is still Not Started, signed report still Pending.
7. Recruiter View BGV Cases: select the new case, see form status, uploaded file metadata, missing mandatory items, and submitted timestamp. Dashboard shows Awaiting AI Review.
8. For an older Phase 1 case, choose Generate / Replace Candidate Link. Copy the new URL and test it. Generating another link invalidates the old one. To test that, open the old link in a fresh browser tab and expect Invalid or expired candidate link.
9. Restart the three programs and verify that candidate submission information persists. Raw invite links are not recoverable from the database; generate a replacement if needed. Existing unexpired copied links still work.

## 4. Verify in pgAdmin

Run on pwc_bgv_db:

```sql
SELECT case_id, expires_at FROM candidate_access;
SELECT case_id, updated_at, submitted_at FROM candidate_submissions;
SELECT case_id, document_type, filename, size_bytes, uploaded_at
FROM candidate_documents;
SELECT case_id, candidate_name, bgv_type, document_status, overall_status
FROM verification_cases;
```

Do not query or share form_data, token_hash or content when taking screenshots.

## 5. Prototype decisions and limitations

- The random link lasts 7 days. Only its SHA-256 digest is stored. Rotation replaces the old token. The plaintext link is shown to the recruiter at creation/rotation; remember that it is a bearer credential. It can remain in browser history or session memory.
- The candidate portal uses a separate local Streamlit app on port 8502 and only the matching token's case. The recruiter API is still unauthenticated and intended for your own laptop only; do not expose it over the internet or LAN. Use no actual employee data or documents. Before deployment: approved identity and role-based authorization, TLS, secrets and log management, encrypted approved storage, consent/privacy approval, rate and request-size limits, malware scanning and retention/deletion policy.
- The stored form is a digital prototype and not an official BGV form or legally established authorization. The existing mandatory BGV Form and LOA uploads remain required by the checklist.
- The candidate chooses document labels manually; Phase 3 will perform AI-assisted classification/extraction/comparison. Uploaded bytes are stored in PostgreSQL BYTEA for the small prototype, not approved production object storage. File signature checks are preliminary, not a malware scan or authenticity check. The 10 MB application check is not an upstream request-size limit.
- Existing checklists are retained exactly. Full adds education/employment details; conditional document applicability and official document rules remain unconfirmed and require human review. No case is automatically cleared or sent to Matrix.
- Final submission freezes the candidate form/files. A controlled recruiter reopen/correction workflow will be added when implementing reminders and review.
- Gmail is not connected yet and no real emails are sent. Gemini and LangGraph are not connected yet.
- Python syntax compilation and six standard-library helper tests were completed in the development workspace. Full FastAPI/PostgreSQL/Streamlit integration has not been executed there; perform the above tests on your existing Windows installation.
