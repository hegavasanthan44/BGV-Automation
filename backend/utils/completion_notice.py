"""One synthetic completion notification, only after explicit recruiter closure."""
from uuid import uuid4
from sqlalchemy import select
from backend.models.closure import ClosureCase
from backend.models.role_email import RoleEmailRoute
from backend.models.agent import AgentControl,AgentJob
from backend.models.email_log import EmailLog
from backend.models.vendor_handoff import now
from backend.utils import closure_service as cl
from backend.utils.role_email_service import authorized_route
from backend.utils.agent_policy import stable_key
from backend.utils.email_content import build_raw_email
from backend.utils.gmail_service import get_service,deliver

EVENT="completion_notice"
def eligible(db,case,row):
    if not (row and row.grant_id and row.closed_at and not row.revoked and row.signed_report_id
            and case.overall_status=="Completed" and cl.eligible(db,row)):
        return None
    return authorized_route(db,case.case_id,EVENT)

def send_one(db,cid):
    case=cl.lock_case(db,cid);row=db.get(ClosureCase,cid)
    route=eligible(db,case,row)
    if not route:db.rollback();return False
    key=stable_key(cid,EVENT,row.grant_id)
    if db.scalar(select(EmailLog.email_id).where(EmailLog.dedupe_key==key)):
        db.rollback();return False
    to,cc=route
    subject="[BGV TEST] Background Verification Completed"
    body=("Fictional local test only. No actual employment or verification decision.\n"
          +"Case: "+cid+"\nRecruiter closure has been recorded following inspection of the test vendor results and signed report. "
          +"Open the local staff portal to view the recorded case: http://127.0.0.1:8501")
    from backend.utils.professional_email import professional_enabled,completion_message
    if professional_enabled():
        subject,body=completion_message(cid,case.bgv_type)
    service=get_service();raw=build_raw_email(to,subject,body,cc=cc)
    eid,jid=str(uuid4()),str(uuid4())
    db.add(EmailLog(email_id=eid,case_id=cid,event=EVENT,recipient=to,subject=subject,dedupe_key=key,status="Reserved"))
    db.add(AgentJob(job_id=jid,case_id=cid,action=EVENT,dedupe_key=key,state="Running",attempts=1,
                    detail="Completion test email reserved; no automatic replay."))
    db.commit()
    case=cl.lock_case(db,cid);row=db.get(ClosureCase,cid)
    m=db.get(EmailLog,eid);j=db.get(AgentJob,jid)
    try:valid=eligible(db,case,row)==route and stable_key(cid,EVENT,row.grant_id)==key
    except Exception:valid=False
    if not valid:
        m.status="Cancelled";m.updated_at=now();j.state="Needs review";j.detail="Authorization changed; no send attempted.";j.updated_at=now();db.commit();return True
    try:mid=deliver(service,raw)
    except Exception:
        m.status="Uncertain - inspect Sent";m.updated_at=now();j.state="Needs review";j.detail="Gmail outcome uncertain; inspect Sent.";j.updated_at=now();db.commit();return True
    m.status="Sent";m.gmail_message_id=mid;m.updated_at=now()
    j.state="Succeeded";j.detail="Gmail accepted fictional completion notice.";j.updated_at=now();db.commit();return True

def completion_tick(db):
    control=db.get(AgentControl,1)
    if not control or not control.enabled:db.rollback();return
    cids=list(db.scalars(select(ClosureCase.case_id).join(RoleEmailRoute,RoleEmailRoute.case_id==ClosureCase.case_id)
                        .where(ClosureCase.closed_at.is_not(None),ClosureCase.revoked.is_(False))))
    db.rollback()
    for cid in cids:
        try:
            if send_one(db,cid):return
        except Exception as exc:
            db.rollback();print("Completion notice blocked:",type(exc).__name__,"(inspect email log)")
# PHASE19_INTEGRATION
