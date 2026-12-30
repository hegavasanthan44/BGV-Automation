"""Case-scoped routing, with no test mailbox fallback or secret in staff notices."""
import os
from backend.utils.role_email_policy import normalized_routes
from backend.utils.agent_policy import stable_key

INVITE = "original_candidate_invitation"
REMINDER = "original_candidate_reminder"
REVIEW = "original_review_notice"
REPORT = "original_signed_report_notice"
CLOSED = "original_completion_notice"
HANDOFF = "original_vendor_handoff_notice"
INVITE_NOTICE = "original_invitation_recruiter_notice"
REMINDER_NOTICE = "original_reminder_recruiter_notice"
SIGNED_REQUEST_NOTICE = "original_signed_request_notice"
FOLLOWUP_BY_SOURCE = {
    INVITE: (INVITE_NOTICE, "candidate"),
    REMINDER: (REMINDER_NOTICE, "candidate"),
    "signed_report_request": (SIGNED_REQUEST_NOTICE, "vendor"),
}
FOLLOWUP_EVENTS = tuple(event for event,role in FOLLOWUP_BY_SOURCE.values())
EVENTS = (INVITE, REMINDER, REVIEW, HANDOFF, REPORT, CLOSED) + FOLLOWUP_EVENTS

def enabled():
    return os.getenv("BGV_ORIGINAL_CASE_EMAIL_ENABLED", "").strip().lower() == "true"

def contacts(case):
    try:
        return normalized_routes({k:getattr(case,k+"_email") for k in ("candidate","recruiter","vendor")})
    except (ValueError, AttributeError):
        raise ValueError("Enter three distinct, valid and verified single email addresses.") from None

def fingerprint(case):
    return stable_key(case.case_id, "original_case_email", [case.vendor_name, contacts(case)])

def matches(case, binding):
    try:
        return bool(binding and binding.fingerprint == fingerprint(case))
    except ValueError:
        return False

def followup_context(case, binding, source):
    """One link-free recruiter notice per actually accepted primary message."""
    route = FOLLOWUP_BY_SOURCE.get(getattr(source,"event",None))
    if not route or not matches(case,binding):
        return None
    if (getattr(source,"case_id",None)!=case.case_id or
        getattr(source,"status",None)!="Sent" or not getattr(source,"gmail_message_id",None)
        or not getattr(source,"email_id",None)):
        return None
    event,role=route
    if source.recipient!=contacts(case)[role]:
        return None
    return event,[binding.fingerprint,source.email_id]

def message(case, event, link=None, *, metadata=None, missing=None, expiry=None):
    """Render after authorization, preserving the original event-to-role routing."""
    from backend.utils.case_email_templates import candidate_message, recruiter_message
    routes = contacts(case)
    if event in (INVITE, REMINDER):
        subject, body = candidate_message(case,event,link,metadata,missing,expiry)
        return routes["candidate"], subject, body
    subject,body=recruiter_message(case,event,metadata)
    return routes["recruiter"],subject,body
