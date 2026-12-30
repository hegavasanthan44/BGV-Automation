"""Original vendor workflow: no real personal data, live email, Gemini calls or live DB writes."""
import ast
import hashlib
import io
import json
import os
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace, ModuleType
from unittest.mock import Mock, patch
from fastapi import HTTPException
from backend.utils import original_vendor_policy as p
from backend.utils.closure_policy import vendor_token, digest_token
from backend.utils.vendor_handoff import fingerprint
from backend.utils.security_policy import policy, OPS

ROOT=Path(__file__).resolve().parents[1]
CID="DELL-DEMO-123"
TO="vendor@example.org"
ENV={"BGV_ORIGINAL_VENDOR_ENABLED":"true","BGV_ORIGINAL_VENDOR_RECIPIENTS":json.dumps({"C-First":[TO]})}
BYTES=b"fictional sample"
DOC={"document_id":"d1","document_type":"PAN Card","filename":"../sample.pdf",
     "size_bytes":len(BYTES),"sha256":hashlib.sha256(BYTES).hexdigest()}
RESULT={"provider":"Gemini multimodal","analysis_status":"completed"}
RUN={"documents":[{"document_id":"d1",**RESULT}],"analyzed_documents":1,"total_documents":1,"missing_mandatory":[]}
MANIFEST={"sharing_mode":p.MODE,"documents":[DOC],"reference_form":{"full_name":"Demo Candidate"},
          "form_digest":"internal","hr_review":[{"document_id":"d1","field":"full_name","outcome":"HR-reviewed text match","event_id":"internal"}]}

def source(rel):
    return (ROOT/rel).read_text(encoding="utf-8-sig")

def load_functions(rel,names,env):
    # Exercise actual function bodies with a lightweight dependency namespace.
    # The repository's production modules require PostgreSQL/SQLAlchemy, which
    # are intentionally not needed for these mock tests.
    tree=ast.parse(source(rel))
    only=ast.Module(body=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names],type_ignores=[])
    assert len(only.body)==len(names)
    exec(compile(only,rel,"exec"),env)
    return env

class PolicyTests(unittest.TestCase):
    def test_disabled_by_default(self):
        with patch.dict(os.environ,{},clear=True):
            self.assertIsNone(p.configured_recipient("C-First",TO))

    def test_exact_vendor_recipient_and_no_wildcards(self):
        with patch.dict(os.environ,ENV,clear=True):
            self.assertEqual(p.configured_recipient("C-First",TO),TO)
            self.assertIsNone(p.configured_recipient("Matrix",TO))
            self.assertIsNone(p.configured_recipient("C-First","other@example.org"))
            self.assertIsNone(p.configured_recipient("C-First",TO+"\nCc:other@example.org"))

    def test_invalid_configuration_fails_closed(self):
        for raw in ["invalid","[]",'{"C-First":"vendor@example.org"}','{"C-First":["*"]}',
                    '{"C-First":["vendor@example.org"], "Other":[null]}']:
            with patch.dict(os.environ,{**ENV,"BGV_ORIGINAL_VENDOR_RECIPIENTS":raw},clear=True):
                self.assertIsNone(p.configured_recipient("C-First",TO))

    def test_independent_code_and_token(self):
        secret=b"x"*32;token=vendor_token(secret,CID,"grant")
        code=p.access_code(secret,CID,"grant")
        self.assertNotEqual(token.removeprefix("vendor_"),code)
        self.assertTrue(p.code_matches(code,p.code_digest(code)))
        for incorrect in ["",token,p.access_code(secret,CID,"other"),p.access_code(secret,"other","grant")]:
            self.assertFalse(p.code_matches(incorrect,p.code_digest(code)))

    def test_message_has_only_link_not_code_or_candidate_data(self):
        secret=b"x"*32;token=vendor_token(secret,CID,"grant")
        for event in ["vendor_invitation","signed_report_request"]:
            subject,body=p.message(event,token)
            self.assertIn("mode=original&token="+token,body)
            self.assertNotIn(p.access_code(secret,CID,"grant"),body)
            self.assertNotIn("Demo Candidate",body)
            self.assertNotIn("[BGV TEST]",subject)
            self.assertNotIn(CID,body)

    def test_current_successful_inventory(self):
        p.verify_reviews([DOC],RUN,{"d1":RESULT})
        for bad in [
            {**RUN,"missing_mandatory":["PAN Card"]},
            {**RUN,"documents":[{"document_id":"other",**RESULT}]},
            {**RUN,"analyzed_documents":0},
            {**RUN,"documents":[{"document_id":"d1","provider":"Unavailable","analysis_status":"unavailable"}]},
        ]:
            with self.assertRaises(ValueError):p.verify_reviews([DOC],bad,{"d1":RESULT})
        with self.assertRaises(ValueError):p.verify_reviews([DOC],RUN,{})
        with self.assertRaises(ValueError):p.verify_reviews([DOC],RUN,{"d1":{"provider":"Local rules","analysis_status":"completed"}})

    def test_package_exact_bytes_and_private_references(self):
        buf=p.package(MANIFEST,lambda _:BYTES)
        with zipfile.ZipFile(io.BytesIO(buf)) as z:
            self.assertEqual(z.read("documents/001__sample.pdf"),BYTES)
            self.assertEqual(json.loads(z.read("candidate_reference_form.json")),MANIFEST["reference_form"])
            m=json.loads(z.read("manifest.json"))
            self.assertNotIn("form_digest",m)
            self.assertNotIn("event_id",m["hr_review"][0])
            self.assertNotIn("email_draft.txt",z.namelist())
            self.assertNotIn("..", " ".join(z.namelist()))
        with self.assertRaises(ValueError):p.package(MANIFEST,lambda _:BYTES+b"x")
        with self.assertRaises(ValueError):p.package({**MANIFEST,"sharing_mode":"test"},lambda _:BYTES)

    def test_reference_whitelist(self):
        form={"full_name":"Demo","phone":"not exported","uan":"not exported","gemini_visual_consent":True,
              "company_data":{"education":{"qualification":"Demo"},"periods":[],"hidden":"private"}}
        result=p.reference_form(form)
        self.assertEqual(result,{"full_name":"Demo","company_data":{"education":{"qualification":"Demo"},"periods":[]}})

    def test_security_route_coverage(self):
        for suffix in ("","/access-code","/report"):
            self.assertEqual(policy("GET","/original-vendor/cases/demo"+suffix)[0],OPS)
        for suffix in ("prepare","approve","revoke","close"):
            self.assertEqual(policy("POST","/original-vendor/cases/demo/"+suffix)[0],OPS)
        self.assertEqual(policy("GET","/vendor-portal/package")[0],"vendor")
        self.assertIsNone(policy("GET","/original-vendor/admin")[0])

class ServiceTests(unittest.TestCase):
    def test_freshness_and_local_planning(self):
        service=load_functions("backend/utils/original_vendor_service.py",["fresh","actions"],
                  {"policy":p,"fingerprint":fingerprint,"HTTPException":HTTPException,
                   "blocked_prior":Mock(return_value=False),"current_manifest":Mock(return_value=MANIFEST),
                   "VendorHandoff":"handoff"})
        db=Mock();case=SimpleNamespace(case_id=CID)
        d=fingerprint(MANIFEST);h=SimpleNamespace(manifest=MANIFEST,fingerprint=d,stage="Prepared")
        db.get.return_value=None
        self.assertEqual(service["actions"](db,case),[(p.ACTION,d)])
        db.get.return_value=h
        self.assertEqual(service["actions"](db,case),[])
        self.assertIs(service["fresh"](db,case,h,d),h)
        service["current_manifest"].return_value={**MANIFEST,"form_digest":"changed"}
        self.assertNotEqual(service["actions"](db,case)[0][1],d)
        with self.assertRaises(HTTPException):service["fresh"](db,case,h,d)
        service["blocked_prior"].return_value=True
        self.assertEqual(service["actions"](db,case),[])

    def test_recipient_bound_to_grant_and_pause(self):
        case=SimpleNamespace(case_id=CID,vendor_name="C-First",vendor_email=TO)
        row=SimpleNamespace(case_id=CID,grant_id="g",fingerprint="hash")
        grant=SimpleNamespace(grant_id="g",fingerprint="hash",recipient=TO,vendor="C-First")
        control=SimpleNamespace(enabled=True);enrollment=SimpleNamespace(enabled=True,email_allowed=False)
        models={"case":case,"grant":grant,"control":control,"enrollment":enrollment}
        db=Mock();db.get.side_effect=lambda cls,key:models[cls]
        e=load_functions("backend/utils/original_vendor_service.py",["bound_grant","ready"],
            {"OriginalVendorGrant":"grant","AgentControl":"control","AgentEnrollment":"enrollment",
             "VerificationCase":"case","HTTPException":HTTPException,"policy":p,
             "sending_enabled":Mock(return_value=True),"token_path":Mock(return_value=SimpleNamespace(is_file=lambda:True))})
        with patch.dict(os.environ,ENV,clear=True):
            self.assertIs(e["bound_grant"](db,case,row),grant)
            self.assertTrue(e["ready"](db,row))
            control.enabled=False
            self.assertFalse(e["ready"](db,row))
            control.enabled=True;case.vendor_email="other@example.org"
            self.assertFalse(e["ready"](db,row))
            case.vendor_email=TO;row.fingerprint="changed"
            self.assertFalse(e["ready"](db,row))
        row.fingerprint="hash"
        with patch.dict(os.environ,{},clear=True):self.assertFalse(e["ready"](db,row))

    def test_original_portal_blocks_missing_wrong_code(self):
        from datetime import datetime,timezone,timedelta
        token=vendor_token(b"x"*32,CID,"g");code=p.access_code(b"x"*32,CID,"g")
        row=SimpleNamespace(token_hash=digest_token(token),revoked=False,closed_at=None,expires_at=datetime.now(timezone.utc)+timedelta(days=1),fingerprint="hash")
        case=SimpleNamespace(case_id=CID)
        grant=SimpleNamespace(code_hash=p.code_digest(code))
        ov=ModuleType("backend.utils.original_vendor_service")
        ov.is_original_case=Mock(return_value=True)
        ov.bound_grant=Mock(return_value=grant)
        ov.fresh=Mock(return_value="original-handoff")
        fake_query=Mock();fake_query.where.return_value=fake_query
        db=Mock();db.scalar.return_value=CID
        model=SimpleNamespace(case_id="case_id",token_hash="token_hash")
        env={"digest_token":digest_token,"HTTPException":HTTPException,"select":lambda *args:fake_query,
             "ClosureCase":model,"VendorHandoff":"handoff","lock_case":lambda *a:case,
             "row_for":lambda *a:row,"now":lambda:datetime.now(timezone.utc),
             "accepted":lambda *a:True,"INVITE":"vendor_invitation","fresh":Mock(return_value="test")}
        ns=load_functions("backend/utils/closure_service.py",["access"],env)
        import backend.utils
        with patch.dict("sys.modules",{"backend.utils.original_vendor_service":ov}), patch.object(backend.utils,"original_vendor_service",ov,create=True):
            for bad in ("",token,p.access_code(b"x"*32,CID,"other")):
                with self.assertRaises(HTTPException):ns["access"](db,token,bad)
            ov.fresh.assert_not_called()
            self.assertEqual(ns["access"](db,token,code),(case,row,"original-handoff"))
            row.revoked=True
            with self.assertRaises(HTTPException):ns["access"](db,token,code)
            row.revoked=False;ov.is_original_case.return_value=False
            self.assertEqual(ns["access"](db,token),(case,row,"test"))

    def test_worker_reserves_and_rechecks_original_email(self):
        from datetime import datetime,timezone,timedelta
        from uuid import uuid4
        from backend.utils.email_content import build_raw_email
        from base64 import urlsafe_b64decode
        from email import message_from_bytes
        import backend.utils
        class Grant:pass
        class Email(SimpleNamespace):pass
        class Job(SimpleNamespace):pass
        model=ModuleType("backend.models.original_vendor");model.OriginalVendorGrant=Grant
        ov=ModuleType("backend.utils.original_vendor_service")
        for outcomes,expected in (([False],"no reservation"),([True,False],"Cancelled"),([True,True],"Sent")):
            with self.subTest(outcomes=outcomes):
                stamp=datetime.now(timezone.utc)
                case=SimpleNamespace(case_id=CID)
                row=SimpleNamespace(case_id=CID,grant_id="g",fingerprint="hash",revoked=False,closed_at=None,
                                    expires_at=stamp+timedelta(days=1),items=[],signed_report_id=None)
                h=SimpleNamespace(stage="Approved",checks=[{"check_name":"ID","state":"Pending"}],manifest={"case_id":CID,"bgv_type":"Standard","vendor":"C-First","checks":["ID"]})
                ov.ready=Mock(side_effect=outcomes)
                ov.bound_grant=Mock(return_value=SimpleNamespace(recipient=TO))
                ov.fresh=Mock(return_value=h)
                db=Mock();recorded={}
                def add(item):
                    recorded[(type(item),getattr(item,"email_id",None) or item.job_id)]=item
                def get(cls,ident):
                    if cls is Grant:return Grant()
                    if cls=="handoff":return h
                    return recorded.get((cls,ident))
                db.add.side_effect=add;db.get.side_effect=get
                deliver=Mock(return_value="provider-message")
                cc=Mock()
                env={"lock_case":lambda *a:case,"row_for":lambda *a:row,"next_event":lambda *a:"vendor_invitation",
                     "eligible":Mock(return_value=False),"fresh":Mock(),"VendorHandoff":"handoff",
                     "INVITE":"vendor_invitation","SIGNED":"signed_report_request","roles":SimpleNamespace(RoleEmailRoute="route"),
                     "message":Mock(),"case_metadata":lambda *_:{"company_name":"Dell"},"token_for":lambda *_:vendor_token(b"x"*32,CID,"g"),
                     "get_service":Mock(return_value="mock"),"build_raw_email":build_raw_email,"email_key":lambda *a:"dedupe",
                     "uuid4":uuid4,"EmailLog":Email,"AgentJob":Job,"record_cc":cc,"now":lambda:stamp,
                     "all_passed":lambda *_:False,"accepted":lambda *_:False,"deliver":deliver,"vendor":SimpleNamespace(event=Mock())}
                f=load_functions("backend/utils/closure_service.py",["send_one"],env)["send_one"]
                with patch.dict("sys.modules",{"backend.models.original_vendor":model,"backend.utils.original_vendor_service":ov}), patch.object(backend.utils,"original_vendor_service",ov,create=True):
                    f(db,CID)
                cc.assert_not_called()
                emails=[x for x in recorded.values() if isinstance(x,Email)]
                if expected=="no reservation":
                    self.assertEqual(emails,[]);deliver.assert_not_called()
                else:
                    self.assertEqual(len(emails),1);self.assertEqual(emails[0].status,expected)
                    self.assertEqual(emails[0].recipient,TO)
                    if expected=="Cancelled":deliver.assert_not_called()
                    else:
                        deliver.assert_called_once()
                        msg=message_from_bytes(urlsafe_b64decode(deliver.call_args.args[1]))
                        self.assertEqual(msg["To"],TO);self.assertIsNone(msg["Cc"])
                        self.assertEqual(h.stage,"Handoff recorded")

    def test_legacy_and_worker_wiring(self):
        source_map={rel:source(rel) for rel in [
            "backend/utils/agent_service.py","backend/utils/closure_service.py","backend/routes/vendor.py",
            "backend/routes/original_vendor.py","backend/routes/closure.py","backend/main.py",
            "frontend/vendor_app.py","frontend/original_vendor_panel.py","frontend/closure_panel.py",
            "backend/utils/case_workspace_service.py","backend/utils/original_vendor_service.py"]}
        for rel,code in source_map.items():ast.parse(code,filename=rel,feature_version=(3,10))
        self.assertIn("ov.actions(db,case,enrollment.enabled)",source_map["backend/utils/agent_service.py"])
        self.assertIn("ov.prepare(db,cid,expected=context)",source_map["backend/utils/agent_service.py"])
        self.assertIn("if is_original_case(db,row.case_id):return False",source_map["backend/utils/closure_service.py"])
        self.assertIn("eligible_for_send(db,row)",source_map["backend/utils/closure_service.py"])
        self.assertIn("target=ov.bound_grant(db,case,row).recipient",source_map["backend/utils/closure_service.py"])
        self.assertIn("cc=None",source_map["backend/utils/closure_service.py"])
        self.assertIn("deny_original(db,cid)",source_map["backend/routes/vendor.py"])
        self.assertIn("ov.deny_original(db,cid)",source_map["backend/routes/closure.py"])
        self.assertIn("app.include_router(original_vendor.router)",source_map["backend/main.py"])
        self.assertIn('original_authorized":str(original).lower()',source_map["frontend/vendor_app.py"])
        self.assertIn("render(cid,section)",source_map["frontend/closure_panel.py"])
        self.assertNotIn("deliver(",source_map["backend/utils/original_vendor_service.py"])
        self.assertNotIn("analyze_visual(",source_map["backend/utils/original_vendor_service.py"])

if __name__=="__main__":unittest.main()
