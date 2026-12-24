# Phase 4 — LangGraph case workflow

This is an additive update to the working Phase 3 project. It does not replace your existing reviewer UI, candidate portal, recruiter portal, environment variables, or any database data. Back up before merging.

## 1. Install and merge

Stop FastAPI and the document review terminal. Extract the ZIP. Copy its contents into your existing pwc-bgv-automation project root. The files are new; there is no need to overwrite your existing review_app.py. From the project root run:

```powershell
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements-phase4.txt
python -m unittest discover -s tests -p "test_bgv_workflow.py" -v
```

LangGraph is pinned to 1.2.18, a release compatible with Python 3.10. Check that the same Python interpreter runs the backend, tests, and Streamlit. If you use global Python instead of a virtual environment, install the requirements in that interpreter consistently.

## 2. Register the new backend router

In backend/main.py, add this import:
```python
from backend.routes import workflow
```
Below your existing app.include_router(review.router), add:
```python
app.include_router(workflow.router)
```
You do not need to change any existing model or database initialization. The workflow route imports WorkflowRun, so your existing Base.metadata.create_all creates the workflow_runs table on startup.

## 3. Integrate the workflow into your existing review dashboard

Open frontend/review_app.py (your redesigned Phase 3 file). Add this import with the other imports:
```python
from workflow_panel import render_workflow_panel
```
Find this section within the existing try block:
```python
    docs = api("GET", f"/review/cases/{cid}")["documents"]
    if not docs:
        st.info("No documents available for this case.")
        st.stop()
```
Directly after that block (outside the if, four spaces indentation) add:
```python
    render_workflow_panel(cid, docs)
```
Keep all the other code intact. If you are still using the original Phase 3 screen, it has docs = info["documents"] followed by the no-documents check; add the same line immediately after that check.

## 4. Restart the two programs

Backend (terminal 1):
```powershell
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```

Review dashboard (existing terminal on 8503):
```powershell
python -m streamlit run frontend/review_app.py --server.address 127.0.0.1 --server.port 8503
```

## 5. Test the workflow

Open http://127.0.0.1:8503. Select your previously submitted fictional candidate. Expand "LangGraph case workflow". Confirm fictional data. Leave the optional Gemini selection empty and click "Run LangGraph Workflow". The existing 14 reviews should be reused unless you selected a different case. The previously identified difference should be present. A missing required upload category is assessed based on the candidate's chosen label, not document authenticity. Unknown or unavailable values still require review.

Try a second run after selecting one marked fictional PDF in the optional Gemini selector. This will reanalyze the selected file with a Gemini attempt; at most 3 selected documents per run. Other saved reviews remain in place. If quota/request errors happen, Phase 3 falls back to local results and that latest result replaces the selected prior review; the report distinguishes actual Gemini usage from requests. No API key changes required. The whole case run may take a while if there are unprocessed scans.

To test new local processing, submit a fresh fictional case and run the workflow before analyzing any documents manually. All new files should get local analysis records.

## 6. Verify storage

In pgAdmin Query Tool:
```sql
SELECT run_id, case_id, status, created_at,
       report->>'analyzed_documents' AS analyzed,
       report->>'difference_count' AS differences,
       report->>'reused_analyses' AS reused
FROM public.workflow_runs
ORDER BY created_at DESC;
```
Restart the server and dashboard. Select that case; the last report should still be visible. The panel shows the latest report and indicates how many of the most recent 10 runs were found.

## Design decisions and limitations

- StateGraph nodes collect the inventory, compare mandatory upload labels, reuse or perform document-level processing, and summarize. The conditional edge skips the processing node for an empty inventory. This is a deterministic graph with optional model-driven extraction inside the processing node, not autonomous independent agents.
- This graph is manually started by the recruiter. It automatically carries out the selected case sequence in a synchronous request; automatic submission triggers, durable background jobs, automated Gmail actions and a full human approval workflow are later milestones.
- It does not update the official case status, vendor decision, or clear/reject a candidate. Overall case status stays Awaiting AI Review; workflow run status is Awaiting Human Review. A document label or textual comparison cannot establish authenticity, identity or employment suitability.
- Existing document reviews are reused unless selected for a fresh Gemini attempt. Missing reviews are created locally. A selected fresh review may replace old results including a Gemini-to-local fallback. Results are saved atomically with the workflow report in PostgreSQL on successful completion. Runs are audit summaries, not immutable originals or official facts.
- The existing Phase 3 fictional document guard remains in place. No real employee records, internet/LAN exposure or production use. No LangSmith tracing is enabled by the workflow code; data is stored locally. Production requires approved storage, auth, verification process, data access controls and retention.
- The test suite ran against an installed LangGraph 1.2.18 with injected fictional callbacks. Full PostgreSQL and Streamlit integration and live Gemini calls must be verified in your environment.
