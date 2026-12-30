# Direct Gemini comparison upgrade

Requires the Gemini startup repair and automatic Gemini merge. This update
changes the comparisons, quality presentation and staff workflow display.
It does not modify the candidate submission flow, Gemini authorization,
automatic worker, Gmail, vendor handoff, database configuration or schema.

Stop running services. Extract separately. From the existing project root:

    python "$HOME\Downloads\GeminiComparison\apply_comparison_upgrade.py" --project . --check
    python "$HOME\Downloads\GeminiComparison\apply_comparison_upgrade.py" --project .
    python -m unittest discover -s tests -p test_gemini_comparison_upgrade.py -v

A preflight conflict makes no changes. Changed files are backed up outside
the project. No new dependency or environment settings are needed.

Start as before:

    python -m scripts.run_demo --with-worker --confirm-fictional --open-recruiter

Existing completed Gemini analysis: in the document review page, select the
case, choose "Use saved analyses (no new API calls)" under LangGraph workflow,
authorize staff access and select Run LangGraph Workflow once. For eligible
unfrozen cases, old direct Gemini comparisons are recomputed locally from saved
structured fields. No new Gemini requests are made. Existing saved visual
observations are retained. The report may be refreshed; earlier workflow
runs remain stored. Do not force reanalysis; manual Gemini reanalysis is
optional and sends selected files again.

New submissions: new comparisons happen automatically with the installed
worker. No additional per-case click is required.

Rules:
- Exact case/whitespace normalized name agreement is a text match.
- Initial expansion, name reordering or plausible spelling variation is only
  a manual-review hint, not an exact match or identity assertion.
- ISO/unambiguous numeric or named-month dates normalize to comparable values.
- Ambiguous numeric date ordering is never inferred from the reference form or
  document category. A possible match is described for human review. An
  explicitly printed format, read and reported separately by Gemini, may
  resolve order; this remains model-read evidence.
- Clear text differences are marked red only as document observations;
  unreadable, incomplete, conflicting or uncertain evidence remains orange.
- Green requires positive comparisons for every applicable field, recognized
  category, current workflow and acceptable readability, not just zero
  differences. Human review and vendor verification remain separate.
- Direct Gemini panels no longer show fake OCR characters/word confidence.
  Historical OCR metadata remains available for historical records.
- New comparison-version metadata is distinct from older Phase 15 records.
  Cross-version correction snapshots are not treated as equivalent.
- Manual reanalysis of all documents locally and retired legacy Gemini text
  controls are removed from the review UI. Existing endpoints remain.

Tests: 10 new focused tests plus 8 automatic-mode and 8 startup-repair tests
(26 total) on a reconstructed source tree with mocked Gemini. The prior
startup test expectation of "Extraction needs review" for every clear visual
value was updated to expect a normalized text match. No live API, Windows
server, production records, or PostgreSQL end-to-end run was performed here.
