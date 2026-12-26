# Phase 18 — Role-based communication and email routing

Fictional local prototype only. Role routing uses the three email addresses recorded on a NEW case and explicitly authorized at enrollment. Every address must be a distinct owned test address on a private local allowlist. This is not production email deployment. Do not enter actual candidate, recruiter or real vendor addresses. No live email was sent in building this patch.

## Installation
1. Pause automation, wait for active jobs, stop demo launcher (Ctrl+C), and privately back up the project and database.
2. Extract ZIP contents into the existing project root. Keep all earlier phases, private .env and secrets. Activate your existing Python environment.
3. Run:

```powershell
python -m scripts.install_phase18 --check
python -m scripts.install_phase18
python -m unittest discover -s tests -p test_phase18_role_email.py -v
```

Expect preflight success and 20 passing tests. Installer creates private .phase18_backups/ and is idempotent. If source preflight fails, stop and share the exact error. No new dependencies, OAuth scopes, ports or API endpoints. One new additive table role_email_routes is created by existing Base.metadata.create_all at backend startup; no earlier table or row is migrated.

4. Add the following to the private .env (do not commit):

```dotenv
BGV_ROLE_TEST_INBOXES=candidate@example.com,recruiter@example.com,vendor@example.com
```

REPLACE all three example addresses with three distinct email addresses you control and authorize for fictional tests. Do not send to the example addresses. Keep existing GMAIL_TEST_RECIPIENT, BGV_TEST_CC, GMAIL_ENABLE_SEND=true and authorized OAuth token unchanged for legacy cases. One authorized Gmail sending account sends all messages; the role addresses are recipients, not three sending OAuth accounts. Distinct addresses do not by themselves prove distinct physical inboxes; use separate owned inboxes to demonstrate routing. Do not send to your mentor or real vendor unless separately authorized; this prototype is strictly for controlled test inboxes. Add more owned addresses as comma-separated items if testing multiple cases. No wildcard domains. Only simple ASCII addresses supported. Removing an address from the allowlist and restarting blocks new role messages for that case; there is no automatic fallback.

5. With PostgreSQL running, start:
```powershell
python -m scripts.run_demo --with-worker --confirm-fictional --open-recruiter
```
Previously enrolled legacy cases retain their settings; starting the worker may resume their previously approved test messages if automation was enabled. Pause relevant cases before testing if necessary.

## Routing table
Event | To | CC
--- | --- | ---
Invitation | Candidate | Recruiter
Missing document reminder | Candidate | Recruiter
Review summary | Recruiter | None
Document correction | Candidate | Recruiter
Form correction | Candidate | Recruiter
Vendor invitation after explicit package approval | Vendor | Recruiter
Signed report request after fictional vendor checklist completed | Vendor | Recruiter
Completion notice after explicit recruiter closure | Recruiter | None

Same local private links as earlier phases. Candidate/recruiter both receive candidate-access and correction links; vendor/recruiter both receive vendor links, intentionally as authorized test participants. Never forward these links; their bearer access and localhost-only limitations remain. No attachments, raw form values or document contents in the emails. Company policy controls requirements/checks, while case role addresses control routing. Staff login continues to authorize staff actions, rather than deriving the recruiter email from the login username.

## Test 1 — Enrollment and invitation
- Register a NEW untouched fictional case, e.g. PwC / Matrix / Intermittent for a short five-document test. Enter your three allowlisted owned test addresses in Candidate Email, Recruiter Email, Vendor Email at case creation. Do not send the manual invitation or open/save candidate form yet; do not enable Vendor Closure yet.
- Autonomous BGV Agent → select case → confirm fictional data, check automatic test email, select "Route emails by candidate, recruiter and vendor (three owned test inboxes)". Inspect all shown addresses and confirm ownership. Authorize replacing untouched candidate link. Use 1 minute reminder delay for this test only (normal default is 1440 minutes). Enroll, then enable automation.
- Check agent jobs, Gmail Sent and actual test inboxes. Invitation To candidate, CC recruiter, no vendor. This is the new private link; old one is invalid. Wait for invitation acceptance.
- Vendor Closure → select same case → verify displayed vendor To / recruiter CC and enable Phase 10 (do not approve package before review).
- Negative test: try a different NEW fictional case with an address NOT on allowlist (do not use actual third-party email). Enrollment must be rejected; no mail is sent. Never test by sending to a non-owned address. Do not choose legacy mode for this case merely to bypass role enrollment.

## Test 2 — Reminder and AI review
- Open the candidate test invitation on the localhost machine. Fill synthetic data and leave mandatory documents missing. Wait for automatic reminder after configured delay; candidate To / recruiter CC only.
- Upload remaining marked fictional documents and submit. Wait for workflow + review_notice + vendor_prepare. Recruiter-only review summary, no candidate/vendor CC. Existing local reviews and human approval remain.
- Optional correction test: create another NEW role-enrolled Dell Standard case with Phase 15 intentionally wrong fixtures; use Document Corrections to authorize only after inspection. Replacement and form correction notices target candidate To / recruiter CC (not vendor). New workflow expected after submission. No automatic closure.
- Check communication logs (To recipient and CC) and Gmail Sent; do not treat acceptance as delivery. Same-case duplicate event contexts are still prevented, and reserved/uncertain sends require investigation, not replay.

## Test 3 — Vendor and completion
- In Vendor Closure inspect current review and exact package, approve fictional sharing. Vendor invitation To vendor / CC recruiter, not candidate.
- Use the private vendor test link. Record fictional vendor results and comments. After all vendor items are manually marked Passed, automatic signed-report request To vendor / CC recruiter.
- Upload the fictional signed report, inspect the exact file, and explicitly complete fictional BGV as staff. Wait for completion_notice background job. It sends recruiter-only completion notice with case ID and staff portal URL; no candidate or vendor message and no report attachment. Completion notices are only for role-enrolled cases closed through the existing approved vendor workflow, not old completed test records.
- Restart after pausing, confirm persistence of role authorization, communication log, and completion notice. No replay of the same dedupe context on restart. A case with changed role addresses or missing allowlist member stays blocked; use a fresh fictional case if changing recipients.

## Verification and limits
- 20 new policy / MIME / duplicate-key / installer-marker tests plus 203 previous helper tests passed (223 total) against reconstructed Phase 17 sources. The earlier LangGraph-specific module was excluded because its dependency was unavailable. Tested source preflight, installation and repeat preflight, including integration anchors for original and Phase 10 CC-enabled email code. No live PostgreSQL, Gmail, worker, Streamlit or LangGraph runtime was available here. Run the end-to-end steps in Windows.
- Existing routes and security middleware are reused. New immutable role authorization stores addresses and a digest in PostgreSQL; legacy cases cannot be converted after any prior submission/send or closure configuration. The role record must match both the active allowlist and case email fields; role-specific recipient verification is reapplied at dispatch. CC is bound to previews and saved in the existing email CC log. Gmail acceptance is not inbox delivery. This is safety-oriented test routing, not production security or external authorization certification.
- To stop role dispatch remove the exact allowlist address and restart all services, or pause automation/case. Pausing may not stop an in-flight provider call. Do not edit recipient records directly in PostgreSQL. Existing correction and vendor grants still require independent human authorization. No real employee data, automated employment decisions or actual vendor solicitation.
