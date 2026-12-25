# Phase 9 — Local security hardening and demonstration preparation

This additive update protects existing HTTP routes, adds staff accounts, session management, role checks and security activity records. It does NOT certify production security, implement corporate SSO/MFA, encrypt the existing PostgreSQL document data, or permit real employee processing. Use fictional data only. No email, vendor or Gemini action is triggered by installation. No new Python dependencies beyond Phases 1–8.

## 1. Before installing
Pause the autonomous agent and stop the worker, FastAPI, and all Streamlit portals. Back up your whole project and your local fictional database using pgAdmin's Backup option. Keep backups private, outside Git. In .env update existing values to:
```dotenv
GMAIL_ENABLE_SEND=false
AGENT_ALLOW_GEMINI=false
```
Do not share credentials or candidate links. Extract this ZIP and merge into C:\Users\USER\pwc-bgv-automation. Use your existing virtual environment.

## 2. Apply automatic integration
```powershell
.\venv\Scripts\Activate.ps1
python -m unittest discover -s tests -p "test_security_policy.py" -v
python -m scripts.install_phase9
python -m scripts.security_preflight
```
Installer updates the existing backend/main.py, frontend API client, recruiter and review portals and existing panels in place, preserving their code and navigation. It appends a security installation call to main.py and adds login gates after st.set_page_config. It replaces known direct requests calls with local staff-aware HTTP wrappers. It also extends .gitignore. Before writing, all target files are checked and parsed; originals saved in private .phase9_backups/<timestamp>/; running the script again is safe for standard files. If project files were customized and installer reports a missing file or unsupported pattern, stop and inspect with the assistant; do not start an unprotected alternative backend. This checks known direct requests patterns, not every possible customized API invocation. Security policy is enforced on the backend independently of UI wrappers.

Expected output: 12 tests OK, integration applied to listed files and private backup path. If preflight reports tracked private credentials, do not push or share the repository; review history and rotate exposed credentials with the responsible administrator. Ignoring a file now does not remove it from previous commits.

## 3. Start FastAPI FIRST (creates four new tables)
```powershell
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-proxy-headers --no-access-log
```
New tables: staff_accounts, staff_sessions, security_events, staff_login_throttle. No changes to older tables. Health endpoint remains local/public. Unknown HTTP routes and Swagger/OpenAPI are denied by default. Do not expose ports externally. API requires loopback client and localhost/127.0.0.1 Host; wrapper connects to 127.0.0.1:8000 only. Local browser portals use plain HTTP strictly on loopback for demo; actual deployment requires HTTPS and approved architecture.

## 4. Create staff accounts in a separate terminal
```powershell
python -m scripts.manage_staff create --username admin --role admin
python -m scripts.manage_staff create --username recruiter --role recruiter
python -m scripts.manage_staff create --username reviewer --role reviewer
```
For each, enter a unique password of at least 14 characters twice when prompted (no visible typing). There is no default password. Use your own unique passphrases and keep them private. The CLI is a trusted local operator tool, not a user-accessible HTTP endpoint.
```powershell
python -m scripts.manage_staff list
```
Optional local operator commands: reset-password, disable, enable, revoke (each followed by --username NAME). All of these revoke existing sessions for that account. Password resets clear the account lock. The operator can create other accounts with these roles.

## 5. Start portals
Recruiter:
```powershell
python -m streamlit run frontend/app.py --server.address 127.0.0.1 --server.port 8501
```
Candidate:
```powershell
python -m streamlit run frontend/candidate_app.py --server.address 127.0.0.1 --server.port 8502
```
Reviewer:
```powershell
python -m streamlit run frontend/review_app.py --server.address 127.0.0.1 --server.port 8503
```
Recruiter and reviewer portals now display login before case data. Login to recruiter portal with admin or recruiter. Review portal accepts admin, reviewer (read/write review), recruiter (read-only review). Existing candidate portal uses its previous private case-specific bearer link and does not get a staff login. Existing agent worker is a trusted local process directly accessing PostgreSQL and services; HTTP middleware is not involved. Keep it paused until you intentionally resume fictional test automation.

## 6. Role matrix
| Capability | Admin | Recruiter | Reviewer |
|---|---|---|---|
| Read case listing/details | Yes | Yes | Yes |
| Create case/rotate candidate link | Yes | Yes | No |
| Read review/LangGraph reports | Yes | Yes | Yes |
| Run manual review/LangGraph | Yes | No | Yes |
| Email, vendor handoff, agent controls | Yes | Yes | No |
| Monitoring and report exports | Yes | Yes | No |
| Security activity view | Yes | No | No |

Within this local shared workspace, staff authorized for a module can see all its fictional cases; no per-tenant, recruiter assignment or record ownership isolation. Reviewer case listing uses pre-existing metadata API. Recruiter can see review controls in existing UI but backend rejects review mutations. Admin account management is local CLI only. Backend roles are authoritative even if UI controls appear or someone calls an API directly. Candidate links retain Phase 2 checks and cannot be used for staff routes.

## 7. Security smoke checks
With the backend running, a separate terminal:
```powershell
python -m scripts.security_smoke --role admin
python -m scripts.security_smoke --role recruiter
python -m scripts.security_smoke --role reviewer
```
Each prompts for that account's username and password. It checks no-token route rejection, candidate separation, disabled docs, role boundaries and logout revocation; no case update/email action is authorized by the script. Existing admin is a useful demonstration account, but prefer least privilege for role tests.
The login page rejects invalid credentials; avoid repeated wrong passwords (five failures lock an existing account for ten minutes, and the local global budget permits twenty login attempts per minute). Unknown users receive generic errors. Local CLI can reset password/unlock account. Session max lifetime eight hours, idle expiry thirty minutes; staff API access extends idle time, not absolute lifetime. Logout revokes session in PostgreSQL and clears Streamlit state. A password reset, disable, enable or revoke action invalidates existing sessions. In-flight authorized operations may complete after logout/revocation.

## 8. End-to-end verification
1. Sign in as recruiter; confirm all existing recruiter pages load, create a fictional case, verify link. In a separate browser tab, candidate portal with private link still works; without link it does not.
2. Submit synthetic documents. Login as reviewer in review portal and run local analysis/LangGraph. Check recruiter portal can read results; manual reviewer actions rejected for recruiter.
3. Verify automatic agent still functions: start worker as before, enroll a new fictional case, resume automation; test local workflow and vendor preparation without staff manual processing. Keep Gmail/Gemini off unless explicitly testing approved fictional workflow.
4. Verify prior vendor approval and package safeguards, email duplicate protection, agent pause/resume, Monitoring & Reports PDF/XLSX exports. Do not send to Matrix.
5. Sign in as admin; expand Security activity in sidebar, click Load recent audit events. See login, denied access, authorized attempts and completed HTTP status; no passwords, token hashes, raw paths, headers or file content. Candidate requests logged as anonymous attempts; agent direct operations still tracked in Phase 7 job history, not attributed to HTTP staff audit. Audit is mutable by a trusted DB operator, not an immutable compliance ledger.
6. Sign out then refresh; staff login returns. Confirm previous staff Streamlit session is not usable; rerun smoke checks as needed. Restart services and verify prior data and audit events retained. Pause automation and keep external sending off after demo.

## 9. Security notes and deployment gate
Password storage uses unique salts and Python scrypt N=32768,r=8,p=3 (an OWASP recommended scrypt option; see https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html). Session bearer tokens are cryptographically random; only SHA-256 digests stored. Passwords never supplied in command arguments. Explicit route-policy allowlist; new/custom routes fail closed until reviewed. No-store and other response headers, generic request validation errors, login throttling, minimized audit, protection of private files. FastAPI local-only policy requires exact intended host/port 8000; do not run with a reverse proxy or change port without reviewed changes. Backend authentication fails closed if DB checks/audit start fail. Post-action audit failure cannot undo already completed side effects; a response header indicates it. Global throttle is coarse localhost protection, not distributed production rate limiting. This remains a prototype; staff roles and operator access are trusted, no separate security perimeter for local database/worker.
Before real data or organizational deployment: approved SSO/MFA, tenant/case authorization, network segmentation and HTTPS, production secrets manager, encryption at rest/in transit, database least privilege and separately scoped worker credentials, safe handling of untrusted files/malware scanning, vendor data-sharing agreements and approved channels, retention/deletion policy, backup/restore exercise, hardened deployment monitoring/rate limits, central tamper-resistant auditing, dependency/vulnerability review, security penetration testing and legal/HR/privacy review. No autonomous clearance or rejection. No production deployment has been performed.
Tests: 12 pure policy/password/installer tests passed, Python 3.10 syntax checked, all original planned route patterns reviewed. Full authenticated FastAPI/PostgreSQL/Streamlit integration and smoke tests must be run on your Windows machine. No actual credentials or messages used during development.
