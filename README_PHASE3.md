# Phase 3A — Document extraction and AI-assisted document review

Update your existing tested Phase 2 project. This archive adds files; it does not replace candidate_app.py, app.py, api_client.py, your database configuration, .env, or existing data. Back up your project before merging.

## 1. Merge and install
Stop FastAPI. Extract the archive and copy its contents into your existing pwc-bgv-automation folder. Keep your existing virtual environment.
In a PowerShell terminal from that root:
```powershell
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements-phase3.txt
python -m unittest discover -s tests -p "test_document_review.py" -v
python scripts/make_review_samples.py
```

## 2. Register the new backend route
In backend/main.py add the import at the top:
```python
from backend.routes import review
```
Immediately after app.include_router(candidate.router), add:
```python
app.include_router(review.router)
```
The router imports the DocumentReview ORM model before startup. Your existing Base.metadata.create_all creates the new document_reviews table. Do not delete or recreate old tables.

## 3. Run locally
Terminal 1:
```powershell
.\venv\Scripts\Activate.ps1
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```
Keep your recruiter and candidate portals on ports 8501 and 8502, if needed. Open a new terminal for the reviewer:
```powershell
.\venv\Scripts\Activate.ps1
python -m streamlit run frontend/review_app.py --server.address 127.0.0.1 --server.port 8503
```
Open http://127.0.0.1:8503. Select an existing synthetic submitted case, confirm the synthetic-data checkbox and click Analyze all locally. Choose any analyzed document to view the suggested category and comparisons.
All older dummy PDFs have labels only, so name/date/year comparison may return Not comparable. This is correct.
To test a difference, create a new fictional Full case: name Demo Candidate, DOB 2000-01-01, and include "Graduation Year: 2025" in your education details. Upload the other mandatory dummy PDFs and review_samples/graduation_2024.pdf as the Graduation Certificate. Submit. Analyze that certificate. The graduation year comparison should be "Value differs". To test agreement, use graduation_2025.pdf in a separate fictional case.
Review results survive restarts. Query their metadata in pgAdmin:
```sql
SELECT case_id, document_id, reviewed_at FROM document_reviews;
```

## 4. Optional OCR for image/scanned files
Install Tesseract OCR from the trusted distribution instructions linked at https://tesseract-ocr.github.io/tessdoc/Installation.html and ensure English language data is installed. Add this to your existing .env if needed (adjust path to actual installation):
```dotenv
TESSERACT_CMD=C:/Program Files/Tesseract-OCR/tesseract.exe
```
Restart FastAPI. Without Tesseract, text-based PDF/DOCX extraction still works; OCR errors are noted in review results.

## 5. Optional Gemini mode
Only use the explicitly fictional sample PDFs; never submit real candidate data to a third-party service. Gemini is optional and is not called by local analysis. Follow official AI Studio instructions at https://aistudio.google.com/apikey to obtain an approved API key. Choose a currently available text model from https://ai.google.dev/gemini-api/docs/models, then set its exact model code in your private .env:
```dotenv
GEMINI_API_KEY=your_private_key
GEMINI_MODEL=your_available_model_code
```
Install the SDK in the same virtual environment:
```powershell
python -m pip install -r requirements-gemini.txt
```
Restart FastAPI to reload the .env. Select Gemini mode on port 8503 and Analyze selected document. The optional API sends only up to 8,000 characters of text from documents with both synthetic fixture markers, after explicit confirmation. The saved form stays local. If Gemini fails (including unavailable model or quota), observations fall back to local rules and display a note.
Never commit the key or .env to GitHub. Add review_samples/ to .gitignore. Update requirements.txt after installing the libraries if desired.

## 6. Notes and limitations
- This is Phase 3A, not an official background verification system. Local checks use literal labels and explicit fields, not ML training. Gemini is optional and suggests classifications/fields, never determines truth or employment suitability. No confidence score, clearance, candidate ranking, rejection, vendor status or official check completion is produced.
- Results store structured observations, not the entire extracted text. Comparisons are exact normalized text/date checks and have limited coverage. They may be wrong or unavailable; inspect original documents manually. No automated case status transitions occur.
- The interface is a separate review console to preserve Phase 2 navigation. It uses your existing unauthenticated local API exclusively on the loopback address. Do not expose the applications or use real employee documents; authentication, approved processing, data retention/access controls and secure deployment are prerequisites.
- Filename and candidate labels are not proof of genuine documents. PDF extraction is limited to first ten pages and 20,000 characters. DOCX images/complex structures aren't analyzed. OCR is English, limited and may fail. The fixture marker is only a test guard, not a reliable PII detector.
- Unit tests cover extraction from a generated PDF, labels, comparison and synthetic-marker guard. These ran in the preparation environment. PostgreSQL, Streamlit, Tesseract and a live Gemini call were not available for a full integration test, so verify them on your laptop.
- Next: review workflows, human-confirmed observations, approved reminder emails, and LangGraph orchestration after the extraction module works.
