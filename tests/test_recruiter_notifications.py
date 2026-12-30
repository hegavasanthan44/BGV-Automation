"""Recruiter-only notices, one per accepted candidate/vendor primary email."""
import ast
import os
from base64 import urlsafe_b64decode
from datetime import datetime, timezone, timedelta
from email import message_from_bytes
from pathlib import Path
from types import SimpleNamespace, ModuleType
from unittest import TestCase, main
from unittest.mock import Mock, patch
from uuid import uuid4

from backend.utils import original_case_email_policy as p
from backend.utils.agent_policy import stable_key
from backend.utils.closure_policy import vendor_token
from backend.utils.email_content import build_raw_email

ROOT=Path(__file__).resolve().parents[1]
def funcs(rel,names,ns):
    tree=ast.parse((ROOT/rel).read_text(encoding="utf-8-sig"))
    tree=ast.Module(body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names],type_ignores=[])
    assert len(tree.body)==len(names)
    exec(compile(tree,rel,"exec"),ns)
    return ns

def case():
    return SimpleNamespace(case_id="DELL-BGV-FICTIONAL",vendor_name="C-First",bgv_type="Standard",
        candidate_name="Demo Candidate",candidate_email="candidate@example.org",
        recruiter_email="recruiter@example.org",vendor_email="vendor@example.org",overall_status="Awaiting AI",
        document_checklist={"mandatory":["PAN Card"]})

def sent(x,event,ident="source-1",status="Sent"):
    role=p.FOLLOWUP_BY_SOURCE[event][1]
    return SimpleNamespace(event=event,email_id=ident,case_id=x.case_id,status=status,gmail_message_id="gmail-id",
                           recipient=getattr(x,role+"_email"),dedupe_key="primary-"+ident)

class TestRecruiterNotices(TestCase):
    def test_three_followups_and_source_bound_dedupe(self):
        x=case();b=SimpleNamespace(fingerprint=p.fingerprint(x))
        keys=set()
        for primary,(notice,role) in p.FOLLOWUP_BY_SOURCE.items():
            event,ctx=p.followup_context(x,b,sent(x,primary))
            self.assertEqual(event,notice)
            self.assertEqual(ctx,[b.fingerprint,"source-1"])
            keys.add(stable_key(x.case_id,event,ctx))
            second=p.followup_context(x,b,sent(x,primary,"source-2"))
            self.assertNotEqual(stable_key(x.case_id,event,ctx),stable_key(x.case_id,*second))
        self.assertEqual(len(keys),3)
        self.assertTrue(all(len(event)<=40 for event in p.EVENTS))

    def test_failed_uncertain_wrong_case_wrong_recipient_never_queue(self):
        x=case();b=SimpleNamespace(fingerprint=p.fingerprint(x))
        for state in ("Reserved","Cancelled","Uncertain - inspect Sent","Failed"):
            self.assertIsNone(p.followup_context(x,b,sent(x,p.INVITE,status=state)))
        for field,value in (("gmail_message_id",None),("case_id","other"),("recipient","other@example.org"),("email_id",None)):
            s=sent(x,p.INVITE);setattr(s,field,value)
            self.assertIsNone(p.followup_context(x,b,s))
        self.assertIsNone(p.followup_context(x,None,sent(x,p.INVITE)))
        x.recruiter_email="changed@example.org"
        self.assertIsNone(p.followup_context(x,b,sent(x,p.INVITE)))

    def test_only_recruiter_receives_link_free_status(self):
        x=case()
        for event in p.FOLLOWUP_EVENTS+(p.HANDOFF,p.REVIEW,p.REPORT,p.CLOSED):
            to,subject,body=p.message(x,event,"http://127.0.0.1:8502/?token=do-not-copy",
                                      metadata={"company_name":"Dell"})
            self.assertEqual(to,x.recruiter_email)
            self.assertIn(x.case_id,body)
            self.assertIn("Dell",subject)
            self.assertNotIn("token=",body)
            self.assertNotIn("do-not-copy",body)
            self.assertNotIn(x.candidate_name,body)
            self.assertNotIn(x.candidate_email,body)
            self.assertNotIn(x.vendor_email,body)
            msg=message_from_bytes(urlsafe_b64decode(build_raw_email(to,subject,body)))
            self.assertIsNone(msg["Cc"])

    def test_enqueue_only_for_authorized_new_primary_acceptance(self):
        import backend.utils
        x=case();binding=SimpleNamespace(fingerprint=p.fingerprint(x));db=Mock()
        agent=ModuleType("backend.utils.agent_service");agent.enqueue=Mock(return_value="job-key")
        f=funcs("backend/utils/original_case_email_service.py",["queue_followup"],
                {"policy":p,"registered":Mock(return_value=binding)})["queue_followup"]
        with patch.dict("sys.modules",{agent.__name__:agent}),patch.object(backend.utils,"agent_service",agent,create=True):
            with patch.dict(os.environ,{"BGV_ORIGINAL_CASE_EMAIL_ENABLED":"true"},clear=True):
                for source,(event,_) in p.FOLLOWUP_BY_SOURCE.items():
                    self.assertEqual(f(db,x,sent(x,source)),"job-key")
                    agent.enqueue.assert_called_with(db,x.case_id,event,[binding.fingerprint,"source-1"])
                calls=agent.enqueue.call_count
                self.assertIsNone(f(db,x,sent(x,p.INVITE,status="Reserved")))
                self.assertEqual(agent.enqueue.call_count,calls)
            with patch.dict(os.environ,{},clear=True):
                self.assertIsNone(f(db,x,sent(x,p.INVITE)))
                self.assertEqual(agent.enqueue.call_count,calls)

    def test_no_historical_backfill_and_current_job_only(self):
        x=case();b=SimpleNamespace(fingerprint=p.fingerprint(x));a=sent(x,p.INVITE);r=sent(x,p.REMINDER,"r2")
        class Col:
            def __eq__(self,other):return None
            def in_(self,other):return None
        class Query:
            def where(self,*a):return self
        db=Mock();db.scalars.return_value=[]
        job=SimpleNamespace(dedupe_key=Col(),case_id=Col(),action=Col(),state=Col())
        f=funcs("backend/utils/original_case_email_service.py",["planned_followups"],
                {"policy":p,"AgentJob":job,"select":lambda *a:Query(),"stable_key":stable_key})["planned_followups"]
        self.assertEqual(f(db,x,b,[a,r]),[])
        ctx=p.followup_context(x,b,r)
        db.scalars.return_value=[stable_key(x.case_id,*ctx)]
        self.assertEqual(f(db,x,b,[a,r]),[ctx])
        r.status="Uncertain - inspect Sent"
        self.assertEqual(f(db,x,b,[a,r]),[])

    def test_primary_candidate_send_enqueues_after_acceptance_not_after_failure(self):
        import backend.utils
        x=case()
        agent=ModuleType("backend.utils.agent_service");agent.link_for=Mock(return_value="http://127.0.0.1:8502/?token=fictional")
        closure=ModuleType("backend.utils.closure_service");closure.lock_case=Mock(return_value=x)
        for primary in (p.INVITE,p.REMINDER):
            for failure in (False,True):
                with self.subTest(primary=primary,failure=failure):
                    class Email(SimpleNamespace):pass
                    ctx=[p.fingerprint(x),"current-primary"];key=stable_key(x.case_id,primary,ctx)
                    job=SimpleNamespace(case_id=x.case_id,action=primary,dedupe_key=key)
                    db=Mock();store={}
                    db.add.side_effect=lambda row:store.update(mail=row)
                    db.get.side_effect=lambda model,key:store["mail"] if model==Email else SimpleNamespace(enabled=True)
                    def queue(db,case,source):
                        self.assertEqual(source.status,"Sent")
                        self.assertEqual(source.gmail_message_id,"accepted")
                        self.assertEqual(source.recipient,x.candidate_email)
                    q=Mock(side_effect=queue)
                    provider=Mock(side_effect=RuntimeError("timeout") if failure else None,return_value="accepted")
                    def deliver(service,raw):
                        self.assertEqual(store["mail"].status,"Reserved")
                        self.assertEqual(message_from_bytes(urlsafe_b64decode(raw))["To"],x.candidate_email)
                        return provider()
                    f=funcs("backend/utils/original_case_email_service.py",["send"],{
                        "policy":p,"stable_key":stable_key,"AgentEnrollment":"enrollment","EmailLog":Email,
                        "actions":lambda *a,**kw:[(primary,ctx)],
                        "render_message":lambda db,case,event,link:p.message(case,event,link,missing=["PAN Card"]),
                        "queue_followup":q,"uuid4":uuid4,"now":lambda:datetime.now(timezone.utc),
                        "get_service":Mock(),"deliver":deliver,"build_raw_email":build_raw_email})["send"]
                    with patch.dict("sys.modules",{agent.__name__:agent,closure.__name__:closure}),patch.object(backend.utils,"agent_service",agent,create=True),patch.object(backend.utils,"closure_service",closure,create=True):
                        status=f(db,job)
                    self.assertEqual(q.call_count,0 if failure else 1)
                    self.assertEqual(status[0],"Needs review" if failure else "Succeeded")

    def test_vendor_signed_request_enqueues_only_when_accepted(self):
        import backend.utils
        class Grant:pass
        class Email(SimpleNamespace):pass
        class Job(SimpleNamespace):pass
        x=case()
        model=ModuleType("backend.models.original_vendor");model.OriginalVendorGrant=Grant
        ov=ModuleType("backend.utils.original_vendor_service")
        oe=ModuleType("backend.utils.original_case_email_service")
        for failure in (True,False):
            stamp=datetime.now(timezone.utc)
            row=SimpleNamespace(case_id=x.case_id,grant_id="grant",fingerprint="hash",revoked=False,closed_at=None,
                expires_at=stamp+timedelta(days=1),items=[],signed_report_id=None)
            h=SimpleNamespace(stage="Handoff recorded",manifest={"case_id":x.case_id,"checks":["ID Check"]})
            ov.ready=Mock(return_value=True);ov.bound_grant=Mock(return_value=SimpleNamespace(recipient=x.vendor_email))
            ov.fresh=Mock(return_value=h)
            def queue(db,case,source):
                self.assertEqual(source.status,"Sent");self.assertEqual(source.event,"signed_report_request")
                self.assertEqual(source.recipient,x.vendor_email);self.assertEqual(source.gmail_message_id,"accepted")
            oe.queue_followup=Mock(side_effect=queue)
            db=Mock();records={}
            db.add.side_effect=lambda item:records.update({(type(item),getattr(item,"email_id",None) or item.job_id):item})
            db.get.side_effect=lambda cls,ident:Grant() if cls is Grant else h if cls=="handoff" else records.get((cls,ident))
            def deliver(service,raw):
                msg=message_from_bytes(urlsafe_b64decode(raw));self.assertEqual(msg["To"],x.vendor_email)
                self.assertIsNone(msg["Cc"])
                if failure:raise RuntimeError("timeout")
                return "accepted"
            ns={"lock_case":lambda *a:x,"row_for":lambda *a:row,"next_event":lambda *a:"signed_report_request",
                "eligible":Mock(return_value=False),"fresh":Mock(),"VendorHandoff":"handoff",
                "INVITE":"vendor_invitation","SIGNED":"signed_report_request","roles":SimpleNamespace(RoleEmailRoute="route"),
                "message":Mock(),"case_metadata":lambda *_:{"company_name":"Dell"},
                "token_for":lambda *_:vendor_token(b"x"*32,x.case_id,"grant"),
                "get_service":Mock(),"build_raw_email":build_raw_email,"email_key":lambda *a:"dedupe","uuid4":uuid4,
                "EmailLog":Email,"AgentJob":Job,"record_cc":Mock(),"now":lambda:stamp,"all_passed":lambda *_:True,
                "accepted":lambda *_:True,"deliver":deliver,"vendor":SimpleNamespace(event=Mock())}
            f=funcs("backend/utils/closure_service.py",["send_one"],ns)["send_one"]
            mods={m.__name__:m for m in (model,ov,oe)}
            with patch.dict("sys.modules",mods),patch.object(backend.utils,"original_vendor_service",ov,create=True),patch.object(backend.utils,"original_case_email_service",oe,create=True):
                f(db,x.case_id)
            self.assertEqual(oe.queue_followup.call_count,0 if failure else 1)
            self.assertEqual(next(z.status for z in records.values() if isinstance(z,Email)),"Uncertain - inspect Sent" if failure else "Sent")

    def test_followup_planning_remains_available_after_submission_and_respects_pause(self):
        import backend.utils
        from fastapi import HTTPException
        x=case();b=SimpleNamespace(fingerprint=p.fingerprint(x));source=sent(x,p.INVITE)
        pending=p.followup_context(x,b,source)
        class Col:
            def __eq__(self,other):return None
            def in_(self,other):return None
        class Query:
            def where(self,*a):return self
        a=ModuleType("backend.utils.agent_service");a.link_for=Mock(return_value=None)
        ov=ModuleType("backend.utils.original_vendor_service");ov.current_manifest=Mock(side_effect=HTTPException(409,"not ready"))
        control=SimpleNamespace(enabled=True);sub=SimpleNamespace(submitted_at=datetime.now(timezone.utc))
        db=Mock();db.get.side_effect=lambda model,cid:{"ctrl":control,"sub":sub,"closure":None}[model]
        db.scalars.return_value=[source]
        ready=Mock(return_value=True)
        f=funcs("backend/utils/original_case_email_service.py",["actions"],{
            "policy":p,"ready":ready,"registered":lambda *a:b,"active_correction":Mock(return_value=False),
            "AgentControl":"ctrl","CandidateSubmission":"sub","ClosureCase":"closure",
            "EmailLog":SimpleNamespace(case_id=Col(),event=Col()),"select":lambda *a:Query(),
            "planned_followups":lambda *a:[pending],"stable_key":stable_key,"HTTPException":HTTPException})["actions"]
        with patch.dict("sys.modules",{a.__name__:a,ov.__name__:ov}),patch.object(backend.utils,"agent_service",a,create=True),patch.object(backend.utils,"original_vendor_service",ov,create=True):
            self.assertEqual(f(db,x,SimpleNamespace(enabled=True)),[pending])
            control.enabled=False
            self.assertEqual(f(db,x,SimpleNamespace(enabled=True)),[])

if __name__=="__main__":main()
