# AI review colours — merge update
Base: BGV_Professional_Automated_Workflow (the current four-navigation Streamlit project).

This update only adds a read-only document checklist view and uses saved review records.
No database schema changes, no new packages, no changes to agent scheduling, Gmail,
Gemini, correction requests, vendor authorization, or human closure. No real data is included.

## Merge
1. Pause the worker and stop the application. Keep a private local backup.
2. Extract this ZIP and copy its backend, frontend and tests folders into your existing
   pwc-bgv-automation folder. Replace matching files when asked.
   The ZIP has six Python files: five implementation files and one test module.
3. From the existing project root, run:
   python -m unittest discover -s tests -p test_ai_review_colours.py -v
   Expect 20 passing tests.
4. Start the existing application:
   python -m scripts.run_demo --with-worker --confirm-fictional --open-recruiter
5. Sign in > BGV Cases > choose a candidate > Documents & AI.
   Resume the worker only if you intend the already-authorized test cases to continue.

## What the colours mean
GREEN: a current version-15 comparison has readable text, a matching category, at least
one explicit comparable field, all evaluated fields agree, and no outstanding upload
warning. This is limited to applicable text comparisons; it is not a verification result.
ORANGE: missing/pending/ambiguous/unreadable/low-quality/historical/stale evidence,
unresolved conditional requirements, or review warning. Missing mandatory slots appear
even before a file is uploaded. A rejected wrong-category upload stays missing.
RED: a current, readable saved review has a material category or field difference.
This is an observation for human review, not a failed background check.
Absent optional items remain neutral. If several files share a checklist slot, each
file is shown so a green result cannot hide a red result.

The panel has GREEN / ORANGE / RED counts, filters, actual saved filenames,
reasons and separately recorded vendor results. HR actions remain in the existing
Corrections and Vendor & closure sections; no separate HR decision has been invented.
Inspect saved fields beneath the checklist. Current workflow freshness is required for
GREEN and RED; historical evidence remains visible but ORANGE.
Use fictional test cases. No data is changed by viewing these colours.

## Test visually
- Create a new synthetic case; required missing files show orange.
- Upload a clear dummy file whose labelled text matches the saved BGV form; finish
  submission and wait for current AI workflow. A file with all applicable fields
  matching and no warning shows green.
- For a red example, upload a synthetic document with the correct category but
  an explicit field difference (e.g., fictional name or unambiguous DOB). Submit
  and wait for workflow. The saved observation shows red.
- A mismatched file category rejected by existing preflight is not stored; the
  missing slot stays orange and shows the latest rejection reason.
- Filter each colour. Inspect the existing field-level evidence and check the
  vendor results remain independent.

Validation: 20 new tests, 19 existing automation/upload tests and 23 existing
workspace tests passed in an isolated source copy. The live PostgreSQL/Streamlit
interface was not run here; verify the display after merging on your computer.
