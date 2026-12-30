"""Company-specific messages: synthetic data and mocked DB only."""
import ast
import os
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from backend.utils import original_case_email_policy as op
from backend.utils import original_vendor_policy as vp
from backend.utils.case_email_templates import candidate_message
from backend.utils.candidate_security import missing_documents
from fastapi import HTTPException

ROOT=Path(__file__).resolve().parents[1]
LINK="http://127.0.0.1:8502/?token=fictional-not-a-real-access-token"
EXPIRY=datetime(2027,1,5,18,17,tzinfo=timezone.utc)

def profile(code,typ,mandatory,conditional=(),optional=(),schema=None):
    name,vendor={"PWC":("PwC","Matrix"),"DELL":("Dell","C-First"),"ADOBE":("Adobe","ScoutLogic")}[code]
    case=SimpleNamespace(case_id=code+"-BGV-FICTIONAL",candidate_name="Demo Candidate",
        candidate_email="candidate@example.org",recruiter_email="recruiter@example.org",
        vendor_email="vendor@example.org",vendor_name=vendor,bgv_type=typ,
        document_checklist={"mandatory":list(mandatory),"conditional":list(conditional),"optional":list(optional)})
    meta={"company_code":code,"company_name":name,"form_schema":schema,"collection_ready":True}
    return case,meta
DELL=profile("DELL","Standard",["Aadhaar Card","PAN Card"],["Bachelor's Qualification Certificate"],schema="dell-v1")
ADOBE=profile("ADOBE","Standard",["COI Screenshot","PAN Card","Aadhaar Card","Highest Educational Qualification Certificate"],schema="adobe-v1")
PWC_INTER=profile("PWC","Intermittent",["BGV Form","Letter of Authorization","Aadhaar Card","PAN Card","UAN Number / PF Service History"],optional=["Passport"])
PWC_FULL=profile("PWC","Full",PWC_INTER[0].document_checklist["mandatory"]+["Graduation Certificate"],
                 ["Previous Employment Offer Letter","Last 3 Months Payslips"],["Passport"])

class CompanyEmailTests(unittest.TestCase):
    def test_invitation_varies_by_saved_company(self):
        for case,meta in (DELL,ADOBE,PWC_INTER,PWC_FULL):
            with self.subTest(case=meta["company_name"],typ=case.bgv_type):
                to,subject,body=op.message(case,op.INVITE,LINK,metadata=meta,expiry=EXPIRY)
                self.assertEqual(to,case.candidate_email)
                for field in (meta["company_name"],case.bgv_type,case.vendor_name,case.case_id):
                    self.assertIn(field,body)
                self.assertIn(meta["company_name"],subject)
                self.assertIn("Dear Demo Candidate",body)
                for doc in case.document_checklist["mandatory"]:
                    self.assertIn(doc,body)
                self.assertIn("05 Jan 2027, 18:17 UTC",body)
                self.assertIn("computer hosting the application",body)
                self.assertIn(LINK,body)

    def test_dell_conditional_education_and_history(self):
        case,meta=DELL
        _,_,body=op.message(case,op.INVITE,LINK,metadata=meta)
        self.assertIn("five-year",body)
        self.assertIn("permanent addresses",body)
        self.assertIn("Conditional documents — upload only if applicable/requested:\n1. Bachelor's Qualification Certificate",body)
        self.assertNotIn("COI Screenshot",body)

    def test_adobe_dynamic_employment_slots(self):
        case,meta=ADOBE
        _,_,body=op.message(case,op.INVITE,LINK,metadata=meta)
        self.assertIn("COI Screenshot",body)
        self.assertIn("up to four",body)
        self.assertIn("offer letter, payslip and service letter",body)
        self.assertIn("reference email",body)
        self.assertNotIn("five-year",body)
        x=SimpleNamespace(**vars(case))
        x.document_checklist={**case.document_checklist,
                              "mandatory":case.document_checklist["mandatory"]+["Employment 1 - Service Letter"]}
        _,_,saved=op.message(x,op.INVITE,LINK,metadata=meta)
        self.assertIn("Employment 1 - Service Letter",saved)

    def test_pwc_full_vs_intermittent(self):
        a,m=PWC_INTER;b,n=PWC_FULL
        _,_,basic=op.message(a,op.INVITE,LINK,metadata=m)
        _,_,full=op.message(b,op.INVITE,LINK,metadata=n)
        self.assertNotIn("Graduation Certificate",basic)
        self.assertIn("Graduation Certificate",full)
        self.assertIn("Letter of Authorization",both:=basic+full)
        self.assertIn("UAN Number / PF Service History",both)
        self.assertIn("Optional documents:\n1. Passport",basic)

    def test_reminder_only_missing_mandatory(self):
        case,meta=DELL
        _,subject,body=op.message(case,op.REMINDER,LINK,metadata=meta,missing=["PAN Card"])
        self.assertIn("Pending Documents Reminder",subject)
        self.assertIn("Pending mandatory documents:\n1. PAN Card",body)
        self.assertNotIn("Aadhaar Card",body)
        self.assertNotIn("Bachelor's Qualification Certificate",body)
        with self.assertRaises(ValueError):op.message(case,op.REMINDER,LINK,metadata=meta,missing=[])

    def test_recruiter_role_and_no_candidate_secrets(self):
        for case,meta in (DELL,ADOBE,PWC_INTER,PWC_FULL):
            for event in (op.REVIEW,op.HANDOFF,op.REPORT,op.CLOSED):
                to,subject,body=op.message(case,event,LINK,metadata=meta)
                self.assertEqual(to,case.recruiter_email)
                self.assertIn(meta["company_name"],subject)
                self.assertIn(case.case_id,body)
                self.assertNotIn(case.candidate_name,body)
                self.assertNotIn("token=",body)
                self.assertNotIn(case.candidate_email,body)

    def test_vendor_uses_exact_manifest_checks_and_no_code(self):
        for case,meta in (DELL,ADOBE,PWC_FULL):
            manifest={"case_id":case.case_id,"bgv_type":case.bgv_type,"vendor":case.vendor_name,
                      "checks":["Identity Check","Saved custom verification category"],
                      "reference_form":{"full_name":"Never include this candidate value"}}
            for event in ("vendor_invitation","signed_report_request"):
                subject,body=vp.message(event,"fictional-vendor-token",case=case,metadata=meta,
                                       manifest=manifest,expiry=EXPIRY)
                self.assertIn(meta["company_name"],subject)
                self.assertIn(case.vendor_name,body)
                self.assertIn(case.case_id,body)
                self.assertIn("separate access code",body)
                self.assertNotIn("Never include this candidate value",body)
                self.assertNotIn(case.candidate_email,body)
                if event=="vendor_invitation":self.assertIn("Saved custom verification category",body)
                else:self.assertIn("signed background verification report",body)

    def test_branding_and_support_reused_without_hardcoded_company_sender(self):
        case,meta=DELL
        with patch.dict(os.environ,{"BGV_MAIL_ORGANIZATION":"Example HR Operations",
                                    "BGV_MAIL_SUPPORT_EMAIL":"support@example.org"},clear=True):
            _,_,body=op.message(case,op.INVITE,LINK,metadata=meta)
            self.assertIn("Example HR Operations",body)
            self.assertIn("support@example.org",body)
            self.assertIn("recruiter@example.org",body)
            self.assertTrue(body.endswith("BGV Operations Team\nExample HR Operations"))

    def test_runtime_renderer_fetches_saved_case_metadata_and_missing_list(self):
        # The real production function is executed with only its DB access mocked.
        tree=ast.parse((ROOT/"backend/utils/original_case_email_service.py").read_text(encoding="utf-8"))
        fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=="render_message")
        case,meta=DELL
        class Query:
            def where(self,*a):return self
        db=Mock();db.get.return_value=SimpleNamespace(expires_at=EXPIRY)
        db.scalars.return_value=["Aadhaar Card"]
        ns={"case_metadata":Mock(return_value=meta),"policy":op,"CandidateAccess":object(),
            "CandidateDocument":SimpleNamespace(document_type=object(),case_id=object()),
            "select":lambda *a:Query(),"missing_documents":missing_documents,"HTTPException":HTTPException}
        exec(compile(ast.Module(body=[fn],type_ignores=[]),"render_message","exec"),ns)
        r=ns["render_message"](db,case,op.REMINDER,LINK)
        self.assertIn("PAN Card",r[2]);self.assertNotIn("Aadhaar Card",r[2])
        self.assertIn("05 Jan 2027",r[2])
        ns["case_metadata"].return_value={"collection_ready":False}
        with self.assertRaises(HTTPException):ns["render_message"](db,case,op.INVITE,LINK)

if __name__=="__main__":unittest.main()
