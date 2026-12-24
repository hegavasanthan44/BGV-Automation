# Phase 8 — BGV Automation Control Center
Read-only dashboard for your existing Python 3.10 FastAPI, PostgreSQL and Streamlit application (Phases 1–7). All dashboard numbers come from saved database records, not sample counts. Do not use real employee data; this remains a localhost prototype. No new tables, no schema edits or changes to existing agent jobs, communications, workflow state, approvals or candidate information.

## 1. Merge and install
Stop FastAPI and recruiter Streamlit; pause and stop the autonomous worker while installing. Back up the project, extract and merge the ZIP into C:\Users\USER\pwc-bgv-automation. No prior files are replaced. From the project root:
```powershell
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements-phase8.txt
python -m unittest discover -s tests -p "test_monitoring.py" -v
```
If your environment folder is named differently, activate your usual environment. Expected: 10 tests, OK. Plotly is for interactive charts, ReportLab for PDF, OpenPyXL for XLSX.

## 2. Register the FastAPI route
In backend/main.py add alongside your existing router imports:
```python
from backend.routes import monitoring
```
Below your existing router registrations:
```python
app.include_router(monitoring.router)
```
All existing models are read as-is. PostgreSQL transactions for monitoring endpoints are read-only and repeatable-read so each response uses a consistent database snapshot.

## 3. Register frontend navigation
In frontend/app.py add with your existing panel imports:
```python
from monitoring_panel import render_monitoring_panel
```
Append "Monitoring & Reports" to your existing navigation list (preserve other options):
```python
page = st.radio("Navigation", ["Dashboard", "Create BGV Case", "View BGV Cases", "Email Communication", "Vendor Handoff", "Autonomous Agent", "Monitoring & Reports"])
```
Inside the existing main try/if/elif block, directly below the existing Autonomous Agent branch:
```python
    elif page == "Autonomous Agent":
        render_agent_panel()

    elif page == "Monitoring & Reports":
        render_monitoring_panel()
```
Do not add a second try block or replace existing dashboard code. Keep indenting at the same level as prior page conditions.

## 4. Start
Keep all Phase 7 automation paused and GMAIL_ENABLE_SEND=false, AGENT_ALLOW_GEMINI=false during initial reporting tests. A worker is not required to read saved records. Start FastAPI:
```powershell
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```
Separate terminal:
```powershell
python -m streamlit run frontend/app.py --server.address 127.0.0.1 --server.port 8501
```
Open http://127.0.0.1:8501 > Monitoring & Reports. The existing other pages remain accessible. If desired, run the existing worker later with explicitly authorized fictional cases. Dashboard refresh does not start or pause it.

## 5. Dashboard tests
1. Open Overview with all filters. Compare total cases to the existing recruiter dashboard. Check sum of pipeline stage counts equals total cases.
2. Filter Intermittent and Full separately. Test vendor, derived monitoring stage, registration-date range and empty date range. All tabs and exports should reflect the same selected cohort. Dates/timestamps are IST (+05:30). Date filter selects by case creation; events count all history of those cases, not only events within that date window. Naive legacy timestamps, if present, are interpreted as UTC.
3. AI review: compare saved current document review count to records. Provider distribution counts each current review once, not every historical Gemini request; difference means reported label/field difference (not authenticity or candidate risk). Review records may change after a workflow; current workflow requires matching inventory, review times, and submission.
4. Agent jobs: compare Succeeded / Needs review / Pending etc. with agent dashboard for same cohort. Success rate uses Succeeded / (Succeeded + Needs review + Failed); pending/running/skipped excluded. Average successful job turnaround is creation-to-last-status-update (includes queue and retries), not measured processor runtime. Submission-to-first-report duration uses first saved workflow after final submission.
5. Email: counts by state and event; Sent means Gmail accepted, not delivery. Reserved/uncertain shown separately. No addresses or content in dashboard data or exports.
6. Vendor: test existing Full case with report and Intermittent handoff. Counts distinguish prepared/approved, recorded handoff and received report; old handoffs remain recorded with stale review indicator as appropriate. Open checks are check records whose response tracking state is not Response received; not a clearance assessment.
7. Case timeline: search by case ID, inspect events from all modules. Latest document/review/job/email records show latest known state; deleted uploads or intermediate agent/email transitions may not be reconstructable. Vendor event history is persisted. Timeline is capped to 200 latest recorded events, not an immutable audit log.
8. Reports: confirm fictional export and generate/download XLSX and PDF. Open in Excel/PDF viewer. Sheet Summary, Cases, Pipeline, BGV Types, Vendors, AI Providers, Job States, Email States, Jobs by Action, Emails by Event and Daily Activity in workbook. PDF includes summary metrics, pipeline/providers/job/email counts and case register. The report uses the same selected filters but a fresh snapshot (numbers may change if worker executes during export). Case IDs are pseudonymous within local test environment; keep exports private. No names, recipient addresses, raw form fields, file content, filenames, bearer links, API keys or tokens in exported payloads. Excel text cells explicitly not formulas.
9. Restart both servers and verify report counts remain. Start/pause worker in existing Autonomous Agent page only; reporting page does not modify jobs or issue email/Gemini requests. Old legacy stored case status is shown separately from derived monitoring stage.

## 6. PostgreSQL verification (pgAdmin)
```sql
SELECT count(*) FROM verification_cases;
SELECT state,count(*) FROM agent_jobs GROUP BY state ORDER BY state;
SELECT status,count(*) FROM email_logs GROUP BY status ORDER BY status;
SELECT result->>'provider' AS provider,count(*) FROM document_reviews GROUP BY provider;
SELECT stage,count(*) FROM vendor_handoffs GROUP BY stage;
```
Compare unfiltered values (for provider counts, only existing case records). This update creates no database objects.

## 7. API
- GET /monitoring/options
- GET /monitoring/overview?bgv_type=Intermittent
- GET /monitoring/cases/{case_id}/timeline
- GET /monitoring/export?format=xlsx&confirm=true (or format=pdf)
- Filters: start, end (YYYY-MM-DD registration date IST), bgv_type, vendor, stage. Omit filter for all. Derived stage filter applies consistently to related metrics.
- A 1,000 case cohort limit protects the local prototype; narrow date/type/vendor filters if exceeded. Timelines limit latest 200 events. No raw report/document blobs read or returned, although the saved workflow's compact document list and vendor checklist are read internally to derive metrics; filenames and notes are discarded before response.
- Agent status is global rather than cohort-filtered. Worker recent heartbeat is an indicator, not a health guarantee.
- PDF uses standard fonts (designed for ordinary English/Latin test labels); XLSX retains Unicode text. No official Matrix template. No final clearance statements or employment decisions.
- Local-only confirmation gates are not authentication. Production security, RBAC, retention, encryption, approved external providers and integration validation remain Phase 9.
- Ten aggregation and export tests passed. Sample PDF was opened and text bounds checked; XLSX was reopened and formula-like vendor label verified as text. All source files were checked for Python 3.10 syntax. Actual backend/DB/Streamlit integration has not been run on your Windows machine and needs the tests above.
