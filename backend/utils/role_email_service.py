"""Case routing is explicit, immutable and fail-closed. Legacy test-only cases keep their old policy."""
import os
from fastapi import HTTPException
from sqlalchemy import select
from backend.models.role_email import RoleEmailRoute
from backend.models.db_models import VerificationCase
from backend.models.agent import AgentEnrollment,AgentControl
from backend.models.closure import ClosureCase
from backend.models.candidate_models import CandidateSubmission,CandidateDocument
from backend.models.email_log import EmailLog
from backend.utils.gmail_service import sending_enabled,token_path
from backend.utils.role_email_policy import allowed_addresses,validate_routes,route_digest,select_route,normalized_routes

def allowlist():
    return allowed_addresses(os.getenv("BGV_ROLE_TEST_INBOXES",""))

def dynamic_enabled():
    return os.getenv("BGV_DYNAMIC_TEST_RECIPIENTS", "false").strip().lower() == "true"

def stored_routes(payload):
    values=dict(payload)
    mode=values.pop("_authorization", None)
    if mode is None:
        return validate_routes(values,allowlist())
    if mode != "case_confirmed_test" or not dynamic_enabled():
        raise ValueError("Dynamic test routing disabled or invalid; sending blocked.")
    return normalized_routes(values)

def case_values(case):
    return {key:getattr(case,key+"_email") for key in ("candidate","recruiter","vendor")}

def get_routes(db,cid):
    row=db.get(RoleEmailRoute,cid)
    if row is None:return None
    case=db.get(VerificationCase,cid)
    routes=stored_routes(row.routes)
    if not case or route_digest(routes)!=row.fingerprint or route_digest(case_values(case))!=row.fingerprint:
        raise ValueError("Authorized role inboxes changed; sending blocked. Create a fresh fictional case.")
    return routes

def bind(db,case,expected):
    """Caller holds case lock; only new untouched cases may adopt dynamic routing."""
    cid=case.case_id
    if (db.get(RoleEmailRoute,cid) or db.get(ClosureCase,cid) or db.get(CandidateSubmission,cid)
          or db.scalar(select(CandidateDocument.document_id).where(CandidateDocument.case_id==cid).limit(1))
          or db.scalar(select(EmailLog.email_id).where(EmailLog.case_id==cid).limit(1))):
        raise ValueError("Role routing requires a new untouched case before Phase 10 or any email.")
    dynamic=dynamic_enabled()
    validate=normalized_routes if dynamic else lambda values:validate_routes(values,allowlist())
    routes=validate(case_values(case))
    if routes!=validate(expected):
        raise ValueError("Role addresses changed; reload and explicitly confirm all three.")
    db.add(RoleEmailRoute(case_id=cid,routes={**routes,"_authorization":"case_confirmed_test"} if dynamic else routes,fingerprint=route_digest(routes)))
    return routes["candidate"]

def role_ready(db,e):
    try:
        routes=get_routes(db,e.case_id)
        return bool(routes and e.enabled and e.email_allowed and e.approved_recipient==routes["candidate"]
                    and sending_enabled() and token_path().is_file())
    except ValueError:return False

def expected_recipient(db,e,event):
    routes=get_routes(db,e.case_id)
    return select_route(routes,event)[0] if routes else e.approved_recipient

def vendor_inboxes(db,cid):
    routes=get_routes(db,cid)
    if routes:return select_route(routes,"vendor_invitation")
    from backend.utils.closure_cc import configured_inboxes
    return configured_inboxes()

def enrollment_matches(db,e,row):
    routes=get_routes(db,row.case_id)
    return e.approved_recipient==(routes["candidate"] if routes else row.test_to)

def correction_inboxes(db,row):
    routes=get_routes(db,row.case_id)
    return select_route(routes,"document_correction") if routes else (row.test_to,row.test_cc)

def display_correction_inboxes(db,row):
    try:return correction_inboxes(db,row)
    except ValueError:return ("Routing blocked","Routing blocked")

def authorized_route(db,cid,event):
    """Returns None for legacy cases only. No fallback for an invalid role binding."""
    try:
        routes=get_routes(db,cid)
        if routes is None:return None
        e=db.get(AgentEnrollment,cid);control=db.get(AgentControl,1)
        row=db.get(ClosureCase,cid)
        if not e or not control or not control.enabled or not role_ready(db,e):
            raise ValueError("Role automation is paused or not authorized.")
        if row and (row.revoked or vendor_inboxes(db,cid)!=(row.test_to,row.test_cc)):
            raise ValueError("Vendor authorization is revoked or mismatched.")
        from backend.utils.correction_guard import active_correction
        if active_correction(db,cid):
            raise ValueError("Correction in progress. Ordinary messages are paused.")
        if event!="completion_notice" and row and row.closed_at:
            raise ValueError("Case is closed.")
        return select_route(routes,event)
    except ValueError as exc:raise HTTPException(409,str(exc)) from None

def safe_status(db,cid):
    try:
        routes=get_routes(db,cid)
        return {"mode":"role_test" if routes else "legacy_test","routes":routes}
    except ValueError:return {"mode":"role_test_blocked","routes":None}
# PHASE19_1_DYNAMIC_TEST_ROUTING
