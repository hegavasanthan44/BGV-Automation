# Automatic Gemini review after final submission

Prerequisite: BGV Gemini Startup Repair installed on the Phase 21.4 project.
This is an opt-in organization-authorized paid deployment mode. It removes the
two optional Gemini consent checkboxes for eligible new candidate submissions,
shows a plain processing notice, and records the notice version server-side
on final submission. It does not create or backdate candidate consent records.
Existing general BGV submission confirmation and required authorization
documents (e.g. LOA) remain unchanged.

## Apply

Stop services. Extract this archive separately. From your project root:

    python "$HOME\Downloads\AutomaticGemini\apply_automatic_gemini.py" --project . --check
    python "$HOME\Downloads\AutomaticGemini\apply_automatic_gemini.py" --project .
    python -m unittest discover -s tests -p test_automatic_gemini.py -v

If a preflight conflict appears, stop; no files are edited. Private source
backups are created outside the project. No data migration or new tables.

## Configure

Only enable after the organization has approved this processing arrangement,
including the notice and permission to transmit original documents to the
paid service. No candidate-specific AI checkbox is needed in this mode.

Set the following existing/new flags in .env (edit existing values, do not
append duplicates):

    AGENT_ALLOW_GEMINI=true
    BGV_LOCAL_AI_ENABLED=false
    BGV_GEMINI_ORIGINAL_APPROVED_PAID=true
    BGV_GEMINI_VISUAL_APPROVED=true
    BGV_GEMINI_ORIGINAL_ALL_CASES=true
    BGV_GEMINI_AUTOMATIC_ORIGINAL=true
    BGV_GEMINI_ORGANIZATION_AUTHORIZED=true

Retain GEMINI_MODEL and BGV_GEMINI_ORIGINAL_API_KEY from the existing authorized
paid configuration. A free/synthetic key is never used for original files.

Start the existing launcher with its worker:

    python -m scripts.run_demo --with-worker --confirm-fictional --open-recruiter

The legacy launcher flag confirms existing test-email behavior, not that
original candidate files are fictional. Existing enrolled test emails may
resume if automation is enabled. This new automatic mode does not authorize
any new email or vendor sharing. Ensure the agent's global control is enabled
once; a prior explicit case pause is preserved.

Create a fresh BGV case and open its candidate link. The candidate portal shows
a processing notice instead of the two AI consent checkboxes. Submit. The
backend records the notice version, and creates an analysis-only enrollment
if none exists. The durable worker discovers one automatic_gemini job for the
saved submission inputs and processes every document in bounded batches.
Check the worker job history and latest document review report. No separate
per-case enrollment or HR raw-file click is needed for new submissions.
You may still use the existing authorized manual review controls for inspection
or reanalysis. A failed or interrupted automatic job is not blindly replayed.

Older finalized submissions that did not receive the notice are not
retroactively marked as notified or authorized. Existing separately consented
cases retain their previous manual path. New authorized submission is needed
to use automatic mode. The configuration can be disabled at any time; this
does not change old notice records.

The "Direct Gemini completed" statistic distinguishes actual completed calls
from unavailable analysis records. All results remain human-reviewed
observations; no automatic vendor transfer or employment decision.

Tests: eight focused tests, mock provider and fictional disposable image.
No live paid call, actual candidate records, or Windows/PostgreSQL end-to-end
test was performed in this workspace. PostgreSQL remains unchanged.
