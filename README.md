# Recruiter status notifications — private-link safe
Apply after the registered-address and company-specific email merges.

Each candidate invitation, missing-document reminder and signed-report request now queues a separate professional email to the registered recruiter after Gmail acceptance of the original. The existing separate vendor handoff, AI review, signed report received and completion notices remain.

| Workflow event | Primary To | Separate recruiter notice |
| --- | --- | --- |
| Invitation | Candidate | Candidate Invitation Sent |
| Missing document reminder | Candidate | Document Reminder Sent |
| AI review ready | Recruiter | Already primary recruiter email |
| Approved vendor invitation | Vendor | Vendor Handoff Sent (existing) |
| Signed report request | Vendor | Signed Report Request Sent |
| Signed report received | Recruiter | Already primary recruiter email |
| Case closure | Recruiter | Already primary recruiter email |

In the original-case routing mode, CC remains intentionally empty for confidential-link messages. The separate recruiter email appears as its own row in the Email tab. A recruiter status message provides the case reference, client, BGV type, partner and action/status; it has no candidate or vendor access token, access code or confidential attachments. The recruiter accesses case details in the staff portal with their own sign-in.

## Windows installation
1. Pause automation, wait for active work and stop the application using Ctrl+C. Retain your project/database backup.
2. Extract the ZIP into `%USERPROFILE%\Downloads\BGV_Recruiter_Notifications_Merge` (or substitute your actual extracted path).
3. From your existing project root in PowerShell:

```powershell
python "$env:USERPROFILE\Downloads\BGV_Recruiter_Notifications_Merge\apply_recruiter_notifications.py" --project . --check
python "$env:USERPROFILE\Downloads\BGV_Recruiter_Notifications_Merge\apply_recruiter_notifications.py" --project .
python -m unittest discover -s tests -p test_recruiter_notifications.py -v
```

The installer checks known source hashes, backs up replaced files, refuses unexpected local modifications, and is idempotent. There is no new database table or dependency. Existing .env settings, AI, company templates, routing, HR approvals, vendor codes and reminder interval remain unchanged.

4. Restart the usual application with the worker. Create a new authorized original-document case using verified test inboxes. The candidate receives the invitation; the recruiter receives a separate notification. Leave mandatory documents unsubmitted until the configured reminder interval elapses; the reminder and recruiter status appear separately. If one-minute reminder was set earlier, this package does not overwrite it. Continue normal HR approval/vendor workflow and check the separate signed report request status.

## Logs and safety
New event names: original_invitation_recruiter_notice, original_reminder_recruiter_notice and original_signed_request_notice.
- Follow-up work is queued in the existing durable queue only when a primary email is accepted by Gmail, in the same database transaction as recording acceptance.
- The job is keyed to the specific primary message and immutable case contact authorization. No duplicate follow-up for the same original email. Uncertain sends are not blindly replayed. Pausing automation, invalid recipient binding or revocation blocks delivery.
- Previously sent candidate invitations, reminders, and signed report requests are not retroactively replayed or backfilled. New eligible primary messages in enrolled authorized original cases may trigger the new notices. Old fictional test routing is unchanged.
- Recruiter notices may arrive on a later worker cycle and still describe the historical communication accurately, even if the candidate has since submitted.
- Gmail acceptance is not proof of inbox delivery. The application remains a localhost portal.
- 100 tests passed on the reconstructed project baseline, including eight new tests. Tests used mock Gmail and case records; no live emails were sent and the user's local database was not exercised.
