# Phase 12 — Multi-company and multi-vendor policy configuration

**Additive update to the completed Phase 1–11.1 PWC BGV project.** No new Python packages, credentials, existing table migrations or ports. Original database records and earlier modules are retained. This remains a local, fictional-data-only prototype.

## What is included

- Company selector: PwC, Adobe, Dell.
- Company-scoped assigned verification agency and workflow selector:
  - PwC → Matrix → Intermittent or Full.
  - Adobe → ScoutLogic → Standard.
  - Dell → C-First → Standard.
- Server-generated checklist, not a client-controlled list. The company policy is displayed before creating a case.
- A configurable, versioned JSON catalog in backend/config/company_policies.json. Master profiles persist in PostgreSQL in company_policy_profiles; an independent snapshot is saved alongside each new case in case_company_policies. Existing cases are not backfilled or rewritten.
- Recruiter case list / company filter, company distribution chart, case details, and candidate portal policy display.
- New cases use company-specific reference prefixes (PWC-BGV-, ADOBE-BGV-, DELL-BGV-). Old case IDs and historical links remain unchanged.
- Existing staff authorization, Phase 11 corrections, OCR, LangGraph and Gmail test restrictions remain. New API endpoints are restricted to admin/recruiter; no real email routing, external vendor checks, data isolation by client, or independent verification decisions are added.
- Adobe/Dell are **collection previews in Phase 12**. Creating a case, opening its private link, saving the existing draft form and uploading matching dummy files are supported. Final submission, automatic enrollment, manual test email and vendor handoff/closure are blocked server-side, until Phase 13 adds correctly structured employment, reference and address requirements. A file per generic label cannot satisfy multiple employments. PwC maintains its existing complete test workflow.

## Source mapping and assumptions

| Source supplied by developer | Profile |
| --- | --- |
| Check list for BGV process.docx | PwC / Matrix, Intermittent and Full. Basic = database, criminal, ID and UAN checks. Full adds education and employment; retain the *existing* PwC upload and check rules verbatim. |
| Scoutlogic BGV check list- Adobe.xlsx, Sheet1 | Adobe / ScoutLogic: COI screenshot, PAN, Aadhaar, highest educational qualification certificate (visible seal/signature), offer letters, payslips and service letters for last four employments, official previous-employer email IDs. The employment upload categories are provisional generic slots, not final per-employment evidence. |
| c-First Dell.docx | Dell / C-First: Aadhaar/PAN, E-Court verification at permanent and current addresses, database check, bachelor's education and last five years' employment. The source does not prescribe precise education/employment evidence types; bachelor's certificate is an illustrative conditional collection label, not a confirmed mandatory document. |

"Standard" is a local workflow name, not an official client label. Neither Adobe nor Dell states a split into Intermittent/Full. Existing digital BGV intake form remains available; no extra official BGV form upload is assumed for the new clients. Check names are human/vendor tasks; seals/signatures, authenticity, database and court verification are not performed automatically by this phase. Confirm employment evidence/application rules with the mentor before enabling new workflows.

## Step 1 — Protect the current working project

1. In your existing recruiter UI, pause global automation, wait for active jobs and stop the demo launcher with Ctrl+C. Stop all old backend/frontend/worker terminals.
2. Back up the existing project source and PostgreSQL database privately. Keep .env, secrets, candidate links, logs, and actual data out of any archive sent to others.
3. Extract this ZIP. Merge its **contents** into your existing project folder (for example C:\Users\USER\pwc-bgv-automation). Do not replace or delete the old project. The ZIP adds new modules, this guide and an installer. It does not carry replacement copies of existing main.py or frontend/app.py.

## Step 2 — Validate and integrate

Open PowerShell in the project root using the same Python environment that ran the earlier phases.

```powershell
cd C:\Users\USER\pwc-bgv-automation
python -m scripts.install_phase12 --check
```

Expected: Phase 12 preflight passed. The preflight checks expected earlier-phase source integration anchors; it does not connect to PostgreSQL or write existing files.

If an anchor fails, stop and provide the exact error and the affected *source file* without credentials. Do not force edit or run the installer on a different project. Especially if you have customized an older Streamlit branch, the installer will not overwrite it blindly.

```powershell
python -m scripts.install_phase12
python -m unittest discover -s tests -p test_phase12_policy.py -v
```

Expected: Phase 12 integrated, private .phase12_backups folder, 14 tests OK. A repeat install should say already integrated. No pip installation is necessary. The original files modified by the installer are backed up; .env and secrets are untouched.

## Step 3 — Run the application

Make sure PostgreSQL is running. Keep Gmail and Gemini settings unchanged, or disable both for the first test; no new recipients should be entered. Starting the worker may resume previously authorized work if global automation was left enabled, so keep it paused until intentionally testing.

```powershell
python -m scripts.run_demo --with-worker --confirm-fictional --open-recruiter
```

Backend startup now creates two additive PostgreSQL tables and seeds the four versioned master profiles. It does not edit any existing cases. Use your existing staff login on port 8501. No new staff account is needed.

Read-only PostgreSQL checks in pgAdmin (pwc_bgv_db, public schema):

```sql
SELECT profile_id,
       policy->>'company_name' AS company,
       policy->>'vendor_name' AS vendor,
       policy->>'workflow_type' AS workflow,
       policy->>'collection_ready' AS ready
FROM company_policy_profiles
ORDER BY profile_id;

SELECT case_id, profile_id, snapshot->>'company_name' AS company
FROM case_company_policies
ORDER BY created_at DESC;
```

Expected: four seeded profiles (3 companies), and the second table initially empty until new cases are created. No old rows are changed or lost. If the existing verification_cases.bgv_type column is constrained to only Intermittent/Full at the database level, Standard creation may be rejected safely; do not manually change the database. Share the sanitized model definition and error so we can adapt the schema explicitly.

## Step 4 — Test all three companies

In Create BGV Case:

1. Choose PwC. Assigned vendor should be Matrix. Switch Intermittent ↔ Full; the original checklists should update as before.
2. Choose Adobe. Vendor should be ScoutLogic. BGV Type should be Standard. The four initial mandatory labels and three provisional employment-evidence categories appear. The source requirements include COI, seal/signature visibility, last four employments and reference email IDs. Notice the collection-preview banner.
3. Choose Dell. Vendor should be C-First. BGV Type should be Standard. Aadhaar/PAN are mandatory inventory labels; bachelor's certificate is conditional pending confirmed evidence rules. The five stated check categories and the two address requirements are shown in the policy text.
4. Create one new case for each company using distinct fictional names (e.g. Demo PwC, Demo Adobe, Demo Dell) and fictional email addresses (e.g. candidate@example.com / recruiter@example.com / vendor@example.com). Check the confirmation box. Vendor and workflow are determined by the selected profile on the server, not arbitrary user input.
5. Open **View BGV Cases**. Filter by company and check company/vendor/workflow and stored policy ID. Existing cases show "Legacy PwC workflow" rather than falsely asserting a newly confirmed company policy; historical vendor names are preserved.
6. Open each new private candidate link locally. Observe correct company/vendor/checklist. Upload appropriate fictional files and save a draft form. The Phase 12 Adobe/Dell final submit button must be disabled even if all initial mandatory labels are uploaded. They are not offered for autonomous agent enrollment or vendor closure. Do not bypass the server guard.
7. For **PwC**, run the existing end-to-end local test as before (same form, documents, agent, LangGraph, manual approval). New PwC cases support the existing test-only email integration if already configured; no real recipient or new vendor email is sent by default.
8. Restart services; verify all newly created cases and policy IDs remain, plus older saved and completed cases.

## How to extend configurations

The catalog is a data file, not a hardcoded dropdown in the frontend. A developer can introduce a new profile/version in the catalog and restart the backend. A profile ID is immutable once persisted; if the definition has changed under an already stored ID, startup deliberately fails rather than overwriting history. To revise a policy, use a new unique profile_id and increment policy_version; select only the desired current profile for each company/workflow pair. Remove the previous profile from the active JSON list, not from the database. Its saved case snapshots remain. Do not edit the existing snapshot rows or mark a preview as ready manually. Phase 12 deliberately permits full workflow enrollment only for the existing PwC workflows. Admin graphical policy editing, tenant authorization, and dynamic forms are future changes.

## Troubleshooting and rollback

- Installer fails: no existing-file integration edits are applied on a failed preflight. Retain the old project. Send the shown anchor error; do not copy credentials.
- Backend fails: inspect private backend.log printed by the launcher. Check DB permission to create the two tables. Existing base-table column constraints can vary; never drop, reset or recreate old tables to get Standard working.
- To revert source integration before new company cases are created: stop all services and restore only the original files from the timestamped .phase12_backups folder. Keep the added modules and database tables untouched. Do not roll back the entire application after creating new Standard cases without a reviewed migration plan; older application versions do not know their preview guards. Keep new case data and snapshots safe.
- Do not share private invite links. Keep portal URLs on localhost.
- The previous Phase 9 security gate remains; case list access is intended for authorized local prototype staff. This is not production multitenant isolation.

## Phase 12 completion checklist

- [ ] Preflight and 14 policy/installer tests passed.
- [ ] Backend started; four master profiles stored.
- [ ] Dropdown switches company, vendor and workflow correctly.
- [ ] PwC, Adobe, Dell cases created with distinct saved policy snapshots.
- [ ] Candidate link displays the appropriate checklist.
- [ ] Company filter and restart persistence verified.
- [ ] Adobe/Dell preview finalization/agent enrollment blocked.
- [ ] Existing PwC regression verified.
- [ ] Only approved source files committed; private files ignored.

**Validation in preparation environment:** 14 new unit tests plus 89 available earlier helper tests passed on a reconstructed merged patch tree; Python 3.10 syntax checked; installer preflight/idempotence and new staff route allowlist checked. The original Phase 1 database models, the complete live Windows repository, real PostgreSQL instance, Streamlit and LangGraph runtime were not available for integration testing here. Actual case storage, backend readiness, and the UI must still pass the steps above on your computer. No email was sent and no employee data was used.

**Next phase (13):** structured Adobe last-four employment entries with per-employment files and official reference-email fields; Dell permanent/current address fields and five-year employment timeline, with confirmed evidence requirements. Only unlock these new workflows after complete server-side validation and tests.
