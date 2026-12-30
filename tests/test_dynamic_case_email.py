"""Mocked provider/case routing tests: no real emails, documents or database writes."""
import ast
import os
import unittest
from datetime import datetime, timezone, timedelta
from base64 import urlsafe_b64decode
from email import message_from_bytes
from types import SimpleNamespace, ModuleType
from pathlib import Path
from unittest.mock import Mock, patch
from uuid import uuid4

from backend.utils import original_case_email_policy as p
from backend.utils import original_vendor_policy as vendor
from backend.utils.agent_policy import stable_key
from backend.utils.email_content import build_raw_email

ROOT=Path(__file__).resolve().parents[1]
def source(rel):return (ROOT/rel).read_text(encoding="utf-8-sig")

def funcs(rel, names, scope):
    tree=ast.parse(source(rel))
    tree=ast.Module(body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names],type_ignores=[])
    assert len(tree.body)==len(names)
    exec(compile(tree,rel,"exec"),scope)
    return scope

def case(suffix="1"):
    return SimpleNamespace(case_id="DELL-DEMO-"+suffix,vendor_name="C-First",
        candidate_email="candidate"+suffix+"@example.org", recruiter_email="recruiter"+suffix+"@example.org",
        vendor_email="vendor"+suffix+"@example.org",overall_status="Awaiting HR",document_checklist={"mandatory":["PAN Card"]})

class Policy(unittest.TestCase):
    def test_each_case_has_its_own_three_contacts(self):
        a,b=case("1"),case("2")
        for x in (a,b):
            self.assertEqual(p.message(x,p.INVITE,"http://127.0.0.1:8502/?token=fictional")[0],x.candidate_email)
            for event in (p.REVIEW,p.HANDOFF,p.REPORT,p.CLOSED):
                self.assertEqual(p.message(x,event)[0],x.recruiter_email)
            with patch.dict(os.environ,{"BGV_ORIGINAL_CASE_EMAIL_ENABLED":"true","BGV_ORIGINAL_VENDOR_ENABLED":"true"},clear=True):
                self.assertEqual(vendor.configured_recipient(x.vendor_name,x.vendor_email),x.vendor_email)

    def test_fingerprint_is_case_role_and_vendor_specific(self):
        a=case()
        binding=SimpleNamespace(fingerprint=p.fingerprint(a))
        self.assertTrue(p.matches(a,binding))
        for field in ("candidate_email","recruiter_email","vendor_email","vendor_name","case_id"):
            x=case()
            setattr(x,field,"new@example.org" if field.endswith("email") else "Changed")
            self.assertFalse(p.matches(x,binding))

    def test_bad_or_duplicate_addresses_fail(self):
        for bad in ("one@example.org\nCc:two@example.org","one@example.org,two@example.org","broken","candidate1@example.org"):
            a=case();a.vendor_email=bad
            with self.assertRaises(ValueError):p.fingerprint(a)

    def test_flag_and_optional_admin_restriction(self):
        v=case().vendor_email
        for env,target in [
            ({},None),
            ({"BGV_ORIGINAL_VENDOR_ENABLED":"true"},None),
            ({"BGV_ORIGINAL_CASE_EMAIL_ENABLED":"true"},None),
            ({"BGV_ORIGINAL_VENDOR_ENABLED":"true","BGV_ORIGINAL_CASE_EMAIL_ENABLED":"true"},v),
            ({"BGV_ORIGINAL_VENDOR_ENABLED":"true","BGV_ORIGINAL_CASE_EMAIL_ENABLED":"true","BGV_ORIGINAL_VENDOR_RECIPIENTS":""},None),
            ({"BGV_ORIGINAL_VENDOR_ENABLED":"true","BGV_ORIGINAL_CASE_EMAIL_ENABLED":"true","BGV_ORIGINAL_VENDOR_RECIPIENTS":"{}"},None),
            ({"BGV_ORIGINAL_VENDOR_ENABLED":"true","BGV_ORIGINAL_CASE_EMAIL_ENABLED":"true","BGV_ORIGINAL_VENDOR_RECIPIENTS":'{"C-First":["other@example.org"]}'},None),
        ]:
            with patch.dict(os.environ,env,clear=True):
                self.assertEqual(vendor.configured_recipient("C-First",v),target)

    def test_original_private_links_are_not_sent_to_recruiter(self):
        x=case()
        link="http://127.0.0.1:8502/?token=secret-demo"
        self.assertIn(link,p.message(x,p.INVITE,link)[2])
        for event in (p.REVIEW,p.HANDOFF,p.REPORT,p.CLOSED):
            target,subject,body=p.message(x,event,link)
            self.assertEqual(target,x.recruiter_email)
            self.assertNotIn("token=",body)
            self.assertNotIn(x.candidate_email,body)
            self.assertNotIn(x.vendor_email,body)
            self.assertNotIn("[BGV TEST]",subject)
            self.assertIn("http://127.0.0.1:8501",body)

class Service(unittest.TestCase):
    def test_ready_requires_enablement_binding_and_gmail(self):
        x=case(); e=SimpleNamespace(enabled=True); db=Mock()
        ready=funcs("backend/utils/original_case_email_service.py",["ready","valid","registered"],
                    {"OriginalCaseEmailRoute":"binding","policy":p,"sending_enabled":Mock(return_value=True),
                     "token_path":Mock(return_value=SimpleNamespace(is_file=lambda:True))})
        db.get.return_value=SimpleNamespace(fingerprint=p.fingerprint(x))
        with patch.dict(os.environ,{"BGV_ORIGINAL_CASE_EMAIL_ENABLED":"true"},clear=True):
            self.assertTrue(ready["ready"](db,x,e))
            changed=case();changed.recruiter_email="changed@example.org"
            self.assertFalse(ready["ready"](db,changed,e))
            db.get.return_value=None
            self.assertFalse(ready["ready"](db,x,e))
        with patch.dict(os.environ,{},clear=True):
            self.assertFalse(ready["ready"](db,x,e))

    def test_planning_and_no_automatic_replay(self):
        import backend.utils
        from fastapi import HTTPException
        # The action planner uses column predicates only as query selectors; all
        # state and Gmail behavior are fake, and the actual function body runs.
        class Col:
            def __eq__(self,other):return None
            def in_(self,other):return None
        class Q:
            def where(self,*a):return self
        email=SimpleNamespace(case_id=Col(),event=Col())
        doc=SimpleNamespace(case_id=Col(),document_type=Col())
        report=SimpleNamespace(case_id=Col(),report_id=Col())
        x=case();e=SimpleNamespace(enabled=True,reminder_minutes=1440);t=datetime.now(timezone.utc)
        sub=SimpleNamespace(submitted_at=None);binding=SimpleNamespace(fingerprint=p.fingerprint(x))
        a=ModuleType("backend.utils.agent_service");a.link_for=Mock(return_value="http://127.0.0.1:8502/?token=sample")
        ov=ModuleType("backend.utils.original_vendor_service");ov.current_manifest=Mock(return_value={})
        ov.bound_grant=Mock();ov.fresh=Mock()
        cl=ModuleType("backend.utils.closure_service");cl.INVITE="vendor_invitation";cl.SIGNED="signed_report_request";cl.accepted=Mock(return_value=True)
        db=Mock();log=[];state={"control":SimpleNamespace(enabled=True),"sub":sub,"closure":None,"access":SimpleNamespace(token_hash="hash"),"grant":None,"handoff":None}
        def scalars(q):
            return log if q.tag=="mail" else []
        def select(v):
            q=Q();q.tag="mail" if v is email else "other";return q
        db.get.side_effect=lambda model,cid:state[model]
        db.scalars.side_effect=scalars
        db.scalar.return_value="stored-report"
        ns=funcs("backend/utils/original_case_email_service.py",["actions"],dict(policy=p,ready=Mock(return_value=True),registered=lambda *a:binding,planned_followups=lambda *a:[],active_correction=Mock(return_value=False),AgentControl="control",CandidateSubmission="sub",ClosureCase="closure",CandidateAccess="access",OriginalVendorGrant="grant",VendorHandoff="handoff",EmailLog=email,CandidateDocument=doc,VendorReport=report,select=select,stable_key=stable_key,now=lambda:t,timedelta=timedelta,HTTPException=HTTPException,missing_documents=lambda *a:["PAN Card"]))
        mods={v.__name__:v for v in (a,ov,cl)}
        with patch.dict("sys.modules",mods),patch.object(backend.utils,"agent_service",a,create=True),patch.object(backend.utils,"original_vendor_service",ov,create=True),patch.object(backend.utils,"closure_service",cl,create=True):
            planned=ns["actions"](db,x,e);self.assertEqual([i[0] for i in planned],[p.INVITE])
            evt,ctx=planned[0];log.append(SimpleNamespace(event=evt,dedupe_key=stable_key(x.case_id,evt,ctx),status="Reserved",email_id="reserved",created_at=t-timedelta(days=2)))
            self.assertEqual(ns["actions"](db,x,e),[])
            self.assertEqual(ns["actions"](db,x,e,reservation="reserved"),planned)
            log[0].status="Sent"
            self.assertEqual([i[0] for i in ns["actions"](db,x,e)],[p.REMINDER])
            sub.submitted_at=t
            self.assertEqual([i[0] for i in ns["actions"](db,x,e)],[p.REVIEW])
            ov.current_manifest.side_effect=HTTPException(409,"stale")
            self.assertEqual(ns["actions"](db,x,e),[])
            state["closure"]=SimpleNamespace(revoked=False,grant_id="g",signed_report_id="r",fingerprint="f",closed_at=None,closed_by=None)
            state["grant"]=SimpleNamespace(grant_id="g");state["handoff"]=SimpleNamespace()
            self.assertEqual([i[0] for i in ns["actions"](db,x,e)],[p.HANDOFF,p.REPORT])
            state["closure"].closed_at=t;state["closure"].closed_by="hr";x.overall_status="Completed"
            self.assertEqual([i[0] for i in ns["actions"](db,x,e)],[p.HANDOFF,p.REPORT,p.CLOSED])
            state["control"].enabled=False
            self.assertEqual(ns["actions"](db,x,e),[])

    def test_send_reservation_recheck_and_uncertain_no_replay(self):
        x=case();binding=p.fingerprint(x)
        event=p.REVIEW;ctx=[binding,"initial-review"];key=stable_key(x.case_id,event,ctx)
        job=SimpleNamespace(case_id=x.case_id,action=event,dedupe_key=key)
        import backend.utils
        a=ModuleType("backend.utils.agent_service");a.link_for=Mock()
        c=ModuleType("backend.utils.closure_service");c.lock_case=Mock(return_value=x)
        class Email(SimpleNamespace):pass
        for allowed, failure, expected in [(True,False,"Sent"),(False,False,"Cancelled"),(True,True,"Uncertain - inspect Sent")]:
            with self.subTest(expected=expected):
                db=Mock();store={}
                db.add.side_effect=lambda row:store.update(row=row)
                db.get.side_effect=lambda model,key:store["row"] if model==Email else SimpleNamespace(enabled=True)
                provider=Mock(side_effect=RuntimeError("fake failure") if failure else None,return_value="message-id")
                def deliver(service,raw):
                    msg=message_from_bytes(urlsafe_b64decode(raw))
                    self.assertEqual(msg["To"],x.recruiter_email);self.assertIsNone(msg["Cc"])
                    self.assertEqual(store["row"].status,"Reserved")
                    self.assertGreaterEqual(db.commit.call_count,1)
                    return provider()
                def actions(db,case,e,reservation=None):
                    return [(event,ctx)] if not reservation or allowed else []
                f=funcs("backend/utils/original_case_email_service.py",["send"],
                    dict(policy=p,stable_key=stable_key,AgentEnrollment="e",EmailLog=Email,
                         actions=actions,render_message=lambda db,case,event,link:p.message(case,event,link),uuid4=uuid4,now=lambda:datetime.now(timezone.utc),
                         get_service=Mock(),deliver=deliver,build_raw_email=build_raw_email))
                with patch.dict("sys.modules",{a.__name__:a,c.__name__:c}),patch.object(backend.utils,"agent_service",a,create=True),patch.object(backend.utils,"closure_service",c,create=True):
                    result=f["send"](db,job)
                self.assertEqual(store["row"].status,expected)
                self.assertEqual(provider.call_count,1 if allowed else 0)
                self.assertEqual(result[0],"Succeeded" if expected=="Sent" else "Needs review")

    def test_legacy_separation_and_new_case_wiring(self):
        agent=source("backend/utils/agent_service.py")
        self.assertIn("if oe.registered(db,cid):",agent)
        self.assertIn("return oe.send(db,job)",agent)
        self.assertIn("email_allowed=False,gemini_allowed=True",source("backend/utils/auto_registration.py"))
        self.assertIn("original_email_authority",source("frontend/company_panel.py"))
        self.assertIn("register_original_automation(db, case",source("backend/routes/company.py"))
        self.assertIn("manual test email is disabled",source("backend/routes/email.py"))
        self.assertIn("OriginalCaseEmailRoute",source("backend/routes/candidate.py"))

if __name__=="__main__":unittest.main()
