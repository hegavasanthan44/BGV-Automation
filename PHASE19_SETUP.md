# Phase 19 — Professional BGV Management Dashboard

An incremental update for the existing Phase 18 multi-company project, not a standalone application.

## Install on Windows

1. Pause automation, wait for running work to finish, and stop the demo launcher with Ctrl+C. Back up the project and database privately.
2. Extract this ZIP. Merge the backend, frontend, scripts and tests folders into your existing pwc-bgv-automation directory. Do not delete existing files, .env, secrets, or the database.
3. Open PowerShell in the existing project directory, activate the existing virtual environment if you normally use one, then execute:

```powershell
python -m scripts.install_phase19 --check
python -m scripts.install_phase19
python -m unittest discover -s tests -p test_phase19_workspace.py -v
```

Stop if the preflight reports an error. The installer targets the Phase 18 file layout, updates exact known public wording and the Dashboard navigation branch, and saves edited originals under .phase19_backups/ (ignored by Git). Re-running the installer is safe for an already integrated version. Custom labels may remain if their wording differs. No new database tables, dependency files, configuration flags, or credentials are needed; this uses the previously installed FastAPI, SQLAlchemy, Streamlit, pandas and ReportLab dependencies.

4. Keep PostgreSQL running, then start the usual launcher:

```powershell
python -m scripts.run_demo --with-worker --confirm-fictional --open-recruiter
```

The launcher does not alter your automation setting. Previously enabled automation can resume approved test jobs. Keep it paused for dashboard-only testing.

## Verify

Open http://127.0.0.1:8501 and sign in. Select Dashboard. Use existing test cases, including your completed PwC closure, your Adobe case and the Dell case with an institution form correction.

- Select company and stage filters. Search by candidate or case ID. Compare counts against the filtered register.
- Open an existing case. Inspect progress and the current workflow/package indicators. For a consistently completed closure, expect a green completion indication; stale or inconsistent records require attention instead.
- Documents & AI: inspect a saved document's category, extraction method, text differences and saved form/extracted values. A category match does not prove authenticity.
- Corrections: inspect the original and revised filename/value and the first retained comparison, e.g. frictional university to Fictional University in the earlier Dell form revision. A historical state inconsistency is explicitly flagged; viewing the record never repairs it.
- Vendor & signed report: inspect recorded manual results, comments and report metadata; stale results are identified. The existing Vendor Closure page remains the place for approvals and final closure.
- Communication: check saved event, subject, To, CC and status. Historical records keep their original wording. New messages retain [BGV TEST] and existing recipient restrictions. There is no send action on the dashboard.
- Timeline: inspect the latest recorded activities (up to 200, not a complete immutable audit log).
- Reports: confirm test-data export, press Prepare PDF report, then download the consolidated PDF. Optional details include candidate name, form/document values, filenames and comments; default omits them. Recipient addresses, access links, attachments and email bodies are excluded. Keep reports private. Free text can still contain sensitive information: only use synthetic data.
- Visit the existing registration, review, correction, vendor and automation pages to ensure navigation remains available. Restart and confirm the records persist.

## Scope and limitations

The Dashboard is a read-only staff workspace, backed by the existing database and staff authorization. The overview uses saved-record checks and includes up to 1,000 recent cases; open each case for exact current package validation. History sections are bounded. The update does not change real recipient routing, verification logic, human approvals, stored statuses, case data, token handling or consent requirements. It does not claim official verification or production readiness. Repetitive fictional wording is replaced in matched UI labels and future email templates, but test-environment notices, consent, safety gates, existing history, and sample filenames remain.

Validation in the build workspace: 23 new automated tests and 223 earlier tests passed (246 total); the LangGraph integration-specific module was excluded because its dependency was unavailable. The installer was checked on a reconstructed Phase 18 layout, not the user's live Windows project. Live PostgreSQL, Streamlit, LangGraph worker and Gmail checks must be done locally as above.
