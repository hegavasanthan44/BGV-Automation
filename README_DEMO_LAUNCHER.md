# PWC BGV personal demo launcher and delivery preflight

Additive utility for the completed Phase 1–11.1 fictional local prototype. It does not replace application source, modify .env, database tables, stored cases, OAuth tokens or agent logic. No new dependencies.

## Merge
Extract the ZIP into your existing project root C:\Users\USER\pwc-bgv-automation, preserving existing files. It adds scripts/run_demo.py, scripts/check_delivery.py, tests/test_delivery_tools.py, this guide.

## One-command demonstration
1. Pause existing automation and wait for running jobs to finish before stopping the old terminals (Ctrl+C). The launcher does not terminate old processes. Keep PostgreSQL running.
2. Open one PowerShell terminal in the project folder. Activate your previously used Python virtual environment if applicable. Run:
   ```powershell
   cd C:\Users\USER\pwc-bgv-automation
   python -m unittest discover -s tests -p test_delivery_tools.py -v
   ```
   Expected six tests (Git test skipped if Git is missing).
3. To start the complete seven-service fictional demo:
   ```powershell
   python -m scripts.run_demo --with-worker --confirm-fictional --open-recruiter
   ```
   The explicit flags mean you authorize running the existing worker only for enrolled fictional test cases and owned inboxes. The launcher does not change global automation status or enroll cases. Previously enabled agent state may resume approved test email, so verify the test configuration before using these flags. To inspect portals without any new worker, run `python -m scripts.run_demo --open-recruiter` (six services).
4. Services launch sequentially: FastAPI at 127.0.0.1:8000, recruiter 8501, candidate 8502, review 8503, vendor 8504, correction 8505, and optional existing worker. Backend health check must return HTTP 200; frontend ports must respond. This is a readiness check, not full workflow validation. The browser opens recruiter only if requested. Use previous staff accounts and private case links.
5. Verify recruiter login, completed cases, existing worker heartbeat and global automation state. The launcher writes individual service output to a private temporary folder outside the Git repository, printed once at launch. To diagnose an error, inspect the corresponding backend.log / recruiter.log / worker.log etc. Do not share raw logs without checking for credentials, tokens or fictional candidate details.
6. To stop, pause automation in the recruiter portal and wait for jobs/provider requests to finish, then press Ctrl+C once in the launcher terminal. It signals only child processes it launched, waits, then terminates lingering child processes if necessary. Windows uses a new console process group for each child; Unix uses a new session. Force-stopping a running provider call can leave an uncertain reservation; use existing log inspection safeguards. PostgreSQL and unrelated processes are not intentionally stopped. No reload processes are created for the demo backend. To develop with live reload use your previous individual commands.
7. If startup says Port(s) unavailable, stop the existing service yourself. Do not kill all Python processes. If worker log says another worker is active, pause and stop the existing worker before retrying. The launcher will stop its own children when a requested service exits, not the old worker. If a backend or frontend stops unexpectedly, inspect logs, fix it and re-run.

## Repository preparation (non-destructive)
From the project root:
```powershell
python -m scripts.check_delivery
```
This checks current tracked path names against likely secret/runtime artifacts and checks representative .gitignore entries. No credential files are opened, and no Git changes or network operations occur.

If ignore rules are missing and you want to append the recommended rules:
```powershell
python -m scripts.check_delivery --add-ignore
```
Existing .gitignore rules are retained. A backup of the previous .gitignore is saved outside the repository. Nothing is untracked, staged, committed, deleted or pushed.

Review:
- .env, secrets/, Gmail OAuth credentials/token, agent_link.key: private; never commit or share.
- Virtual environments, __pycache__, private phase backups and test exports: excluded.
- PostgreSQL database files/backups, private logs and any actual employee documents: do not commit.
- Reproducible *fictional* dummy documents can remain if appropriate; inspect them before sharing.
- .env.example, if maintained, must contain only safe placeholders; not actual secret values.
- The checker does not scan file contents, untracked private data, previous Git history, remotes or repository access settings. A passing check is not certification. If a flagged secret is already tracked or committed, stop sharing/pushing; do not assume .gitignore removes it. Follow company-approved credential rotation/history-remediation process with the repository administrator.
- Review git status and git diff --cached --name-only before any commit. Stage only files you have reviewed; no automatic git add/push.
- Ensure GitHub repository access is appropriate and use company-approved deployment policy if any; this is a local fictional prototype, not production.

## Validated here
Six Python utility tests (Linux): service/command inventory, occupied port conflict, only owned test-child shutdown, private-path checks, Git ignore idempotence, and a disposable Git repository detecting a tracked synthetic .env. Python 3.10 syntax parsed. Windows startup, Ctrl+Break behavior, real service health and PostgreSQL/Gmail integrations must be tested on the actual Windows computer. No project backend, Gmail or database calls were made here.
