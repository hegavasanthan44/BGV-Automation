"""Install role-based owned-test communication without changing earlier cases."""
import argparse,ast,shutil
from pathlib import Path
from datetime import datetime,timezone
MARK="# PHASE18_INTEGRATION"

def once(s,a,b):
    if s.count(a)!=1:raise ValueError("Expected one source anchor: "+a[:100])
    return s.replace(a,b,1)

def patch(rel,s):
    if MARK in s:return s
    if rel=="backend/routes/agent.py":
        s=once(s,'from backend.utils.candidate_security import token_digest','from backend.utils.candidate_security import token_digest\nfrom backend.utils import role_email_service as roles')
        s=once(s,'    auto_email: bool = False','    auto_email: bool = False\n    role_routing: bool = False\n    role_inboxes: dict[str,str] | None = None')
        s=once(s,'                  "email_ready":email_ready(e),','                  "routing":roles.safe_status(db,e.case_id), "email_ready":email_ready(e,db),')
        s=once(s,'    if req.auto_email:\n        recipient = configured_recipient()', '''    if req.role_routing and (not req.auto_email or not req.confirm_test_inbox or not req.role_inboxes):
        raise HTTPException(400,"Confirm all three owned test role inboxes and automatic email.")
    if req.auto_email:
        if req.role_routing:
            try:recipient=roles.bind(db,case,req.role_inboxes)
            except ValueError as exc:raise HTTPException(409,str(exc)) from None
        else:recipient = configured_recipient()''')
    elif rel=="backend/utils/agent_service.py":
        s=once(s,'from backend.utils.agent_policy import plan, stable_key, managed_token, can_retry',
            'from backend.utils.agent_policy import plan, stable_key, managed_token, can_retry\nfrom backend.utils import role_email_service as roles\nfrom backend.models.role_email import RoleEmailRoute')
        s=once(s,'def email_ready(enrollment):\n    return',
            'def email_ready(enrollment,db=None):\n    if db is not None and db.get(RoleEmailRoute,enrollment.case_id):\n        return roles.role_ready(db,enrollment)\n    return')
        s=once(s,'    allowed = email_ready(enrollment)','    allowed = email_ready(enrollment,db)')
        s=once(s,'review_key = email_key(cid, "review_notice", recipient, review=latest.report)',
            'review_key = email_key(cid, "review_notice", roles.expected_recipient(db,enrollment,"review_notice"), review=latest.report)')
        s=once(s,'if not email_ready(e):','if not email_ready(e,db):')
        s=once(s,'if p["recipient"] != e.approved_recipient:', 'if p["recipient"] != roles.expected_recipient(db,e,action):')
    elif rel=="backend/routes/email.py":
        if "from backend.utils.closure_cc import cc_for_case, record_cc" not in s:
            s=once(s,'router = APIRouter(','from backend.utils.closure_cc import cc_for_case, record_cc\n\nrouter = APIRouter(')
            s=once(s,'    return {"recipient": recipient, "subject": subject, "body": body,\n            "fingerprint": preview_key(recipient, subject, body),',
                '    cc = cc_for_case(db, case_id, request.event)\n    return {"recipient": recipient, "cc": cc, "subject": subject, "body": body,\n            "fingerprint": preview_key(recipient, subject, body, cc),')
            s=once(s,'raw = build_raw_email(p["recipient"], p["subject"], p["body"])',
                'raw = build_raw_email(p["recipient"], p["subject"], p["body"], cc=p.get("cc"))')
            s=once(s,'        db.add(row)\n        db.commit()','        db.add(row)\n        db.flush()\n        record_cc(db, email_id, p.get("cc"))\n        db.commit()')
        s=once(s,'from backend.utils.closure_cc import cc_for_case, record_cc','from backend.utils.closure_cc import cc_for_case, record_cc\nfrom backend.utils import role_email_service as roles')
        s=once(s,'        recipient = test_recipient()\n        if request.event in','''        role_route=roles.authorized_route(db,case_id,request.event)
        recipient = role_route[0] if role_route else test_recipient()
        if role_route and request.event=="review_notice":
            from backend.routes.vendor import current_manifest
            current_manifest(db,case) # do not notify stale pre-correction review
        if request.event in''')
        s=once(s,'    cc = cc_for_case(db, case_id, request.event)','    cc = role_route[1] if role_route else cc_for_case(db, case_id, request.event)')
        s=once(s,'    try:\n        message_id = deliver(service, raw)', '''    # Recheck a role-bound preview after durable reservation, under the case lock.
    if db.get(roles.RoleEmailRoute,case_id):
        try:
            db.scalar(select(VerificationCase).where(VerificationCase.case_id==case_id).with_for_update())
            current=prepare(db,case_id,request)
            valid=(current["fingerprint"]==p["fingerprint"] and current["dedupe_key"]==p["dedupe_key"]
                   and sending_enabled())
        except Exception:
            db.rollback();valid=False
        if not valid:
            row=db.get(EmailLog,email_id);row.status="Cancelled";row.updated_at=now();db.commit()
            raise HTTPException(409,"Role routing or current case changed. No send attempted.")
    try:
        message_id = deliver(service, raw)''')
        # Block residual manual uncertainty across changed keys for role mode.
        s=once(s,'    # Prepare authorization and MIME before reserving a send;', '''    if db.get(roles.RoleEmailRoute,case_id) and db.scalar(select(EmailLog.email_id).where(
            EmailLog.case_id==case_id,EmailLog.event==request.event,
            EmailLog.status.in_(["Reserved","Uncertain - inspect Sent"])).limit(1)):
        raise HTTPException(409,"Inspect the previous uncertain or reserved send before further messages of this type.")
    # Prepare authorization and MIME before reserving a send;''')
        s=once(s,'    return {"logs": [{"email_id": r.email_id, "event": r.event, "recipient": r.recipient,',
            '    from backend.models.closure import ClosureEmailCC\n    cc_by_id={x.email_id:x.cc for x in db.scalars(select(ClosureEmailCC).where(ClosureEmailCC.email_id.in_([r.email_id for r in rows])))}\n    return {"logs": [{"email_id": r.email_id, "event": r.event, "recipient": r.recipient,"cc":cc_by_id.get(r.email_id),')
    elif rel=="backend/routes/closure.py":
        s=once(s,'from backend.utils.closure_cc import configured_inboxes','from backend.utils.closure_cc import configured_inboxes\nfrom backend.utils import role_email_service as roles')
        s=once(s,'def config():\n    try: to,cc=configured_inboxes()','def config(db,cid):\n    try: to,cc=roles.vendor_inboxes(db,cid)')
        s=once(s,'"config":config(),','"config":config(db,cid),"routing":roles.safe_status(db,cid),')
        s=once(s,'    try: to,cc=configured_inboxes()','    try: to,cc=roles.vendor_inboxes(db,cid)')
    elif rel=="backend/utils/closure_service.py":
        s=once(s,'from backend.utils.closure_cc import configured_inboxes, record_cc','from backend.utils.closure_cc import configured_inboxes, record_cc\nfrom backend.utils import role_email_service as roles')
        s=once(s,' or enrollment.approved_recipient!=row.test_to:', ':')
        s=once(s,'        if configured_inboxes()!=(row.test_to,row.test_cc) or not sending_enabled() or not token_path().is_file():',
            '        if not roles.enrollment_matches(db,enrollment,row) or roles.vendor_inboxes(db,row.case_id)!=(row.test_to,row.test_cc) or not sending_enabled() or not token_path().is_file():')
        s=once(s,'and enrollment.approved_recipient==row.test_to and sending_enabled() and token_path().is_file()','and roles.enrollment_matches(db,enrollment,row) and sending_enabled() and token_path().is_file()')
        s=once(s,'and configured_inboxes()==(row.test_to,row.test_cc))','and roles.vendor_inboxes(db,row.case_id)==(row.test_to,row.test_cc))')
        # no new vendor grants may duplicate an uncertain event from an older grant.
        s=once(s,'    # Prepare MIME and OAuth before persisting external intent.', '''    if db.get(roles.RoleEmailRoute,cid) and db.scalar(select(EmailLog.email_id).where(
            EmailLog.case_id==cid,EmailLog.event==action,EmailLog.status.in_(["Reserved","Uncertain - inspect Sent"])).limit(1)):
        db.rollback();return
    # Prepare MIME and OAuth before persisting external intent.''')
    elif rel=="backend/utils/correction_service.py":
        s=once(s,'from backend.utils.closure_cc import record_cc','from backend.utils.closure_cc import record_cc\nfrom backend.utils import role_email_service as roles')
        s=once(s,'    raw=build_raw_email(row.test_to,subject,body,cc=row.test_cc)',
            '    to,cc=roles.correction_inboxes(db,row)\n    if db.get(roles.RoleEmailRoute,cid) and db.scalar(select(EmailLog.email_id).where(EmailLog.case_id==cid,EmailLog.event==EVENT,EmailLog.status.in_(["Reserved","Uncertain - inspect Sent"])).limit(1)):\n        db.rollback();return False\n    raw=build_raw_email(to,subject,body,cc=cc)')
        s=once(s,'event=EVENT,recipient=row.test_to,','event=EVENT,recipient=to,')
        s=once(s,'db.flush();record_cc(db,eid,row.test_cc)','db.flush();record_cc(db,eid,cc)')
        s=once(s,'or mail_key(r)!=key:', 'or mail_key(r)!=key or roles.correction_inboxes(db,row)!=(to,cc):')
    elif rel=="backend/routes/correction.py":
        s=once(s,'from backend.utils import form_revision_service as fr','from backend.utils import form_revision_service as fr\nfrom backend.utils import role_email_service as roles')
        s=once(s,'    return {"enabled":True,"case_id":cid,"case_status":case.overall_status,',
            '    to,cc=roles.display_correction_inboxes(db,row)\n    return {"enabled":True,"case_id":cid,"case_status":case.overall_status,')
        s=once(s,'"test_to":row.test_to,"test_cc":row.test_cc,','"test_to":to,"test_cc":cc,')
    elif rel=="scripts/run_agent.py":
        # Reconstructed fixture may not include old worker hooks; when present, preserve them.
        if "from backend.utils.closure_service import closure_tick" not in s:
            s=once(s,'from backend.utils.agent_service import tick, get_control','from backend.utils.agent_service import tick, get_control\nfrom backend.utils.closure_service import closure_tick')
            s=once(s,'                        tick(db)','                        tick(db)\n                        closure_tick(db)')
        if "from backend.utils.correction_service import correction_tick" not in s:
            s=once(s,'from backend.utils.closure_service import closure_tick','from backend.utils.closure_service import closure_tick\nfrom backend.utils.correction_service import correction_tick')
            s=once(s,'                        closure_tick(db)','                        closure_tick(db)\n                        correction_tick(db)')
        s=once(s,'from backend.utils.correction_service import correction_tick','from backend.utils.correction_service import correction_tick\nfrom backend.utils.completion_notice import completion_tick')
        s=once(s,'                        correction_tick(db)','                        correction_tick(db)\n                        completion_tick(db)')
    elif rel=="frontend/agent_panel.py":
        s=once(s,'            inbox = rotate = False','            inbox = rotate = role_routing = False\n            role_inboxes=None')
        s=once(s,'                st.write("Configured owned test inbox:",state["recipient"] or "Not configured")',
            '''                role_routing=st.checkbox("Route emails by candidate, recruiter and vendor (three owned test inboxes)",key="p18_mode_"+cid)
                if role_routing:
                    role_inboxes={role:case.get(role+"_email","") for role in ("candidate","recruiter","vendor")}
                    st.dataframe([{"Role":k.title(),"Owned test inbox":v} for k,v in role_inboxes.items()],hide_index=True,use_container_width=True)
                    st.caption("All three must be distinct and listed in BGV_ROLE_TEST_INBOXES. Role routing is only for untouched fictional cases before enabling Vendor Closure.")
                else:
                    st.write("Configured owned test inbox:",state["recipient"] or "Not configured")''')
        s=once(s,'inbox = st.checkbox("This inbox belongs to me; authorize these test messages without further clicks.",key="agent_inbox_"+cid)',
            'inbox = st.checkbox("I control all displayed test inboxes and authorize role-specific test messages." if role_routing else "This inbox belongs to me; authorize these test messages without further clicks.",key="agent_inbox_"+cid+str(role_routing))')
        s=once(s,'"confirm_test_inbox":inbox,"auto_gemini":gemini,','"confirm_test_inbox":inbox,"role_routing":role_routing,"role_inboxes":role_inboxes,"auto_gemini":gemini,')
    elif rel=="frontend/closure_panel.py":
        s=once(s,'        conf=p["config"]','        conf=p["config"]\n        if p.get("routing",{}).get("mode")=="role_test":\n            st.caption("Role-based test routing: vendor To, recruiter CC. Candidate messages go separately to the candidate test inbox.")\n        elif p.get("routing",{}).get("mode")=="role_test_blocked":\n            st.error("Role routing blocked. Check the owned test allowlist; no fallback recipient.")')
        s=once(s,'st.caption("Configure before enrolling a new case. Existing manual handoffs and email history remain unchanged.")',
            'st.caption("For role routing, enroll the untouched case FIRST; then enable Vendor Closure. Legacy test cases retain their old routing.")')
    elif rel=="frontend/email_panel.py":
        # Accept both the original and Phase 10 warning.
        s=s.replace("Messages go exclusively to the configured inbox you control, never the candidate or recruiter addresses in the case.",
            "Legacy cases use the original test inbox. Role-enrolled cases use the immutable owned test role addresses.")
        s=s.replace("Messages go only to approved owned test inboxes. Phase 10 cases may include an approved test CC. Never uses actual case addresses.",
            "Legacy cases use the original test inbox. Role-enrolled cases use the immutable owned test role addresses.")
        if 'st.text("CC: " + p["cc"])' not in s:
            s=once(s,'            st.text("To: " + p["recipient"])','            st.text("To: " + p["recipient"])\n            if p.get("cc"):st.text("CC: " + p["cc"])')
        s=once(s,'Send exactly this preview once to my configured test inbox.','Send exactly this preview once to the displayed owned test recipients.')
        s=once(s,'[["event", "recipient", "status", "gmail_message_id", "created_at"]]','[["event", "recipient", "cc", "status", "gmail_message_id", "created_at"]]')
    else:raise ValueError(rel)
    s=s.rstrip()+"\n"+MARK+"\n";ast.parse(s,feature_version=(3,10));return s

FILES=["backend/routes/agent.py","backend/utils/agent_service.py","backend/routes/email.py",
       "backend/routes/closure.py","backend/utils/closure_service.py","backend/utils/correction_service.py",
       "backend/routes/correction.py","scripts/run_agent.py","frontend/agent_panel.py","frontend/closure_panel.py","frontend/email_panel.py"]
def plan(root):
    for rel in ("backend/models/role_email.py","backend/utils/role_email_policy.py","backend/utils/role_email_service.py","backend/utils/completion_notice.py"):
        if not (root/rel).is_file():raise ValueError("Merge archive first: "+rel)
    if "# PHASE17_INTEGRATION" not in (root/"backend/routes/correction.py").read_text(encoding="utf-8-sig"):raise ValueError("Install Phase 17 first.")
    changes={}
    for rel in FILES:
        try:old=(root/rel).read_text(encoding="utf-8-sig");new=patch(rel,old)
        except (OSError,ValueError,SyntaxError) as exc:raise ValueError(rel+": "+str(exc)) from exc
        if old!=new:changes[rel]=new
    p=root/".gitignore";old=p.read_text(encoding="utf-8-sig") if p.exists() else ""
    if ".phase18_backups/" not in old.splitlines():changes[".gitignore"]=old.rstrip()+"\n.phase18_backups/\n"
    return changes
def main():
    parser=argparse.ArgumentParser();parser.add_argument("--check",action="store_true");a=parser.parse_args();root=Path.cwd()
    try:changes=plan(root)
    except (OSError,ValueError) as e:raise SystemExit(str(e)+"\nNo integration edits applied.")
    if a.check:print("Phase 18 preflight passed; planned edits:",len(changes));return
    if not changes:print("Phase 18 already integrated.");return
    backup=root/".phase18_backups"/datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    for rel in changes:
        p=root/rel
        if p.exists():
            dst=backup/rel;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,dst)
    written=[]
    try:
        for rel,new in changes.items():
            p=root/rel;temp=p.with_name(p.name+".phase18.tmp");temp.write_text(new,encoding="utf-8");temp.replace(p);written.append(rel)
    except OSError:
        for rel in reversed(written):
            original=backup/rel
            if original.exists():shutil.copy2(original,root/rel)
            else:(root/rel).unlink(missing_ok=True)
        raise
    print("Phase 18 integrated; private backup:",backup.relative_to(root))
if __name__=="__main__":main()
