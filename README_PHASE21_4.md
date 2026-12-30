# Phase 21.4 — All-case Gemini scope

This small merge extends the Phase 21.3 original-document analysis configuration
to all valid case IDs, with one explicit administrator setting. It does not
require an allowlist entry for each candidate. No database migration or new
dependencies. The existing HR-triggered multimodal workflow is retained.

## Merge

Pause automation, wait for active work to finish and stop the application.
Extract this archive to Downloads/Phase21_4, then from your project's PowerShell:

    python "$HOME\Downloads\Phase21_4\apply_phase21_4.py" --project . --check
    python "$HOME\Downloads\Phase21_4\apply_phase21_4.py" --project .
    $env:PYTHONUTF8 = "1"
    python -m unittest discover -s tests -p test_phase21_4_all_cases.py -v

The installer checks hashes against Phase 21.3 and backs up only the changed
source files outside the repository. Unknown local edits are not overwritten.
The patch modifies two existing Python files and adds one test file.

## Enable once

After your organization has authorized the paid cloud deployment for the full
eligible case population, open .env privately, add or update exactly one entry:

    BGV_GEMINI_ORIGINAL_ALL_CASES=true

Do not change or disclose your API key. Keep the existing paid approval, Gemini
enable, visual approval, model, and local-only flags configured as in Phase 21.3.
The existing BGV_GEMINI_ORIGINAL_CASE_IDS list is now optional while global
scope is enabled. Keep the list if you plan to revert to narrower scope later.
Setting the all-case flag does not enable Google billing or grant individual
candidate consent.

Restart your usual application. For every company, create a case normally.
The candidate portal provides the same separate cloud consent options before
submission. No case ID needs to be manually added, and no per-case restart is
needed. After the candidate submits, choose Gemini Multimodal Analysis in the
HR review dashboard and run a selected-file analysis or LangGraph workflow.

## Scope and limits

- All-case scope treats every valid case as an original-document pilot while
  enabled, including historical cases. This prevents use of the free/synthetic
  visual mode for these cases, and the existing analysis-only pilot deliberately
  continues to block fictional vendor exports and post-submission fictional
  vendor automation. The patch does not establish a production vendor-sharing
  workflow or remove email safeguards.
- Existing finalized cases that lack separate recorded whole-file consent
  cannot retrospectively transmit files. Use a new authorized submission
  when necessary. Local review remains possible.
- A new candidate may decline either consent and continue with local review.
- The raw-file API call still requires an explicit HR request and confirmation.
  A configured all-case scope, by itself, never sends files.
- To restore per-case scope, set BGV_GEMINI_ORIGINAL_ALL_CASES=false and keep the
  intended IDs in BGV_GEMINI_ORIGINAL_CASE_IDS. Restart. Cases recorded as original
  do not silently switch to fictional mode after revocation.

## Tests

9 new offline tests and 37 existing tests passed. They cover all companies,
no manual ID list, invalid case IDs, fail-closed configuration, candidate
consent, HR authorization, approved-key use, scope revocation, and existing
individual-case/synthetic workflows. The installer was tested for preflight,
merge and idempotence. Tests use mocked Gemini calls, no genuine candidate
files or live database. Live end-to-end processing needs local testing.
