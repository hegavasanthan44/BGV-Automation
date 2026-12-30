"""Atomic creation of a managed link and enrollment for newly authorized test cases."""
import secrets
from fastapi import HTTPException
from backend.models.agent import AgentEnrollment
from backend.models.closure import ClosureCase
from backend.routes.candidate import issue_link
from backend.utils import role_email_service as roles
from backend.utils.agent_service import SECRET, email_ready, get_control
from backend.utils.agent_policy import managed_token

def register_automation(db, case, policy, authorized):
    # Older API callers can still create drafts; never infer email authorization.
    if not policy.get("collection_ready"):
        return issue_link(db, case.case_id), {"enrolled": False, "email_ready": False, "reason": "Collection preview only."}
    recipient = nonce = token = None
    if authorized:
        try:
            nonce = secrets.token_hex(24)
            token = managed_token(SECRET.read_bytes(), case.case_id, nonce)
        except (OSError, ValueError):
            raise HTTPException(409, "Initialize the private agent link key first: python -m scripts.init_agent_secret.") from None
        try:
            recipient = roles.bind(db, case, roles.case_values(case))
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from None
        db.add(ClosureCase(case_id=case.case_id, test_to=roles.case_values(case)["vendor"],
                           test_cc=roles.case_values(case)["recruiter"], items=[]))
    invitation = issue_link(db, case.case_id, token=token)
    enrollment = AgentEnrollment(case_id=case.case_id, enabled=True,
        email_allowed=bool(authorized), gemini_allowed=True,
        approved_recipient=recipient, link_nonce=nonce, reminder_minutes=1)
    db.add(enrollment)
    db.flush()
    control = get_control(db)
    return invitation, {"enrolled": True, "email_ready": email_ready(enrollment, db),
        "automation_enabled": control.enabled, "email_authorized": bool(authorized),
        "reminder_minutes": 1, "reason": "Automatic AI review enabled for synthetic submissions."}


def register_original_automation(db, case, policy, authority, actor):
    """Bind verified case contacts separately from legacy owned test inboxes."""
    from backend.models.original_case_email import OriginalCaseEmailRoute
    from backend.utils import original_case_email_policy as op, original_case_email_service as oe
    from backend.utils import gemini_original_policy as ai
    if not op.enabled() or not policy.get("collection_ready") or not ai.automatic_configured(case.case_id):
        raise HTTPException(409,"Enable the authorized original-case email and automatic Gemini deployment, and use a supported company policy.")
    if not 5 <= len(authority.strip()) <= 200 or not actor:
        raise HTTPException(400,"Record the organization's contact authorization reference.")
    try:
        digest=op.fingerprint(case)
        nonce=secrets.token_hex(24)
        token=managed_token(SECRET.read_bytes(),case.case_id,nonce)
    except (ValueError,OSError) as exc:
        raise HTTPException(409,"Verify three distinct contact addresses and initialize the private agent link key.") from None
    db.add(OriginalCaseEmailRoute(case_id=case.case_id,fingerprint=digest,approved_by=actor[:64],
                                 authority_reference=authority.strip()))
    invitation=issue_link(db,case.case_id,token=token)
    e=AgentEnrollment(case_id=case.case_id,enabled=True,email_allowed=False,gemini_allowed=True,
                      approved_recipient=None,link_nonce=nonce,reminder_minutes=1440)
    db.add(e);db.flush()
    control=get_control(db)
    return invitation, {"enrolled":True,"email_ready":oe.ready(db,case,e),
        "automation_enabled":control.enabled,"email_authorized":True,"routing_mode":"original_case",
        "reminder_minutes":1440,"reason":"Registered-address notifications and automatic document review enabled."}
