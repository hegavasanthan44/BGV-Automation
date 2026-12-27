import copy,unittest
from datetime import datetime,timezone,timedelta
from pathlib import Path
from backend.utils.case_workspace_policy import make_progress,current_review,document_view,correction_view,overview_summary,safe_text
from backend.utils.case_workspace_pdf import pdf_bytes
from backend.utils.security_policy import policy,OPS
from scripts.install_phase19 import FILES,MARK,patch
from backend.utils.email_content import compose,email_key

T=datetime(2026,1,1,tzinfo=timezone.utc)
def fixtures():
    case={"case_id":"DELL-BGV-TEST","overall_status":"Awaiting AI Review","document_checklist":{"mandatory":["PAN Card"]}}
    sub={"submitted_at":T,"updated_at":T}
    docs=[{"document_id":"d","document_type":"PAN Card","filename":"private-name.pdf","uploaded_at":T}]
    review=[{"document_id":"d","reviewed_at":T+timedelta(seconds=1)}]
    run={"run_id":"run","created_at":T+timedelta(seconds=2),"report":{"documents":[{"document_id":"d"}],"analyzed_documents":1}}
    h={"stage":"Prepared","run_id":"run","fingerprint":"finger"}
    closure={"grant_id":"g","fingerprint":"finger","revoked":False,"items":[
        {"kind":"Document","state":"Passed","comment":"Inspected"},{"kind":"Verification check","state":"Passed","comment":"Confirmed"}]}
    return case,sub,docs,review,run,h,closure
def report_fixture():
    c,s,d,r,w,h,cl=fixtures()
    h["stage"]="Handoff recorded";cl.update(signed_report_id="signed",closed_at=T+timedelta(seconds=4));c["overall_status"]="Completed"
    p=make_progress(c,s,d,r,w,h,cl,[],True,True)
    p.update(case_id=c["case_id"],candidate="Private Candidate Sample",company="Dell",bgv_type="Standard",
             vendor="C-First",registered="2026-01-01T05:30:00+05:30")
    result={"provider":"Local rules","declared_type":"PAN Card","suggested_type":"PAN Card","type_observation":"Same label","extraction_method":"PDF text",
        "field_comparison_version":"15.0","comparisons":[{"field":"full_name","form_value":"Private Candidate Sample",
            "document_value":"Private Candidate Sample","status":"Text match","reason":"Literal match"}]}
    view=document_view(d[0],{"result":result,"reviewed_at":T},{"state":"Passed"})
    correction={"field":"Institution","state":"Replaced","type":"Form field","original":"Old private university","revised":"New private university",
                "requested_at":"2026-01-01","completed_at":"2026-01-01","comparisons":[{"document":"Education","field":"Institution","before":"Text differs","after":"Text match"}]}
    return {"case":p,"generated_at":"2026-01-01T05:30:03+05:30","routing_mode":"role_test","documents":[view],"corrections":[correction],
        "vendor_items":[{"kind":"Document","label":"PAN Card — private-name.pdf","status":"Passed","comment":"Private comment admin@example.com http://localhost:8504/?token=private"}],
        "messages":[{"event":"completion_notice","subject":"[BGV TEST] Background Verification Completed","status":"Sent","to":"recipient@example.com","cc":None,"updated_at":"2026-01-01"}],
        "signed_report":{"filename":"private-signed.pdf","sha256":"a"*64,"stored_at":"2026-01-01"},
        "closed_at":"2026-01-01","timeline":[{"time":"2026-01-01","module":"Recruiter","event":"Final closure recorded","status":"Recorded"}],
        "limits":{"timeline_is_partial":True}}
def pdf_text(raw):
    try:import pymupdf as fitz
    except ImportError:import fitz
    with fitz.open(stream=raw,filetype="pdf") as d:return "\n".join(p.get_text() for p in d),len(d)
class WorkspaceTests(unittest.TestCase):
    def test_current(self):
        c,s,d,r,w,h,cl=fixtures();self.assertTrue(current_review(w,s,d,r))
    def test_form_revision_stale(self):
        c,s,d,r,w,h,cl=fixtures();s["updated_at"]=T+timedelta(seconds=3);self.assertFalse(current_review(w,s,d,r))
    def test_missing_review(self):
        c,s,d,r,w,h,cl=fixtures();self.assertFalse(current_review(w,s,d,[]))
    def test_wrong_inventory(self):
        c,s,d,r,w,h,cl=fixtures();w["report"]["documents"]=[{"document_id":"old"}];self.assertFalse(current_review(w,s,d,r))
    def test_new_review_stale(self):
        c,s,d,r,w,h,cl=fixtures();r[0]["reviewed_at"]=T+timedelta(seconds=3);self.assertFalse(current_review(w,s,d,r))
    def test_collection(self):
        c,s,d,r,w,h,cl=fixtures();self.assertEqual(make_progress(c,None,[],[],None,None,None,[],True)["stage"],"Collecting documents")
    def test_pending_correction(self):
        c,s,d,r,w,h,cl=fixtures();self.assertEqual(make_progress(c,s,d,r,w,h,cl,[{"state":"Requested"}],True)["stage"],"Correction requested")
    def test_stale_package(self):
        c,s,d,r,w,h,cl=fixtures();self.assertFalse(make_progress(c,s,d,r,w,h,cl,[],True,False)["package_current"])
    def test_await_vendor(self):
        c,s,d,r,w,h,cl=fixtures();self.assertEqual(make_progress(c,s,d,r,w,h,None,[],True)["stage"],"Awaiting vendor approval")
    def test_invitation(self):
        c,s,d,r,w,h,cl=fixtures();h["stage"]="Approved";self.assertEqual(make_progress(c,s,d,r,w,h,cl,[],True)["stage"],"Awaiting vendor invitation")
    def test_signed_report(self):
        c,s,d,r,w,h,cl=fixtures();h["stage"]="Handoff recorded";self.assertEqual(make_progress(c,s,d,r,w,h,cl,[],True)["stage"],"Awaiting signed report")
        cl["signed_report_id"]="signed";self.assertEqual(make_progress(c,s,d,r,w,h,cl,[],True)["stage"],"Awaiting recruiter closure")
    def test_completion(self):
        self.assertTrue(report_fixture()["case"]["closed"])
    def test_inconsistent_completion(self):
        c,s,d,r,w,h,cl=fixtures();c["overall_status"]="Completed";self.assertEqual(make_progress(c,s,d,r,w,h,cl,[],True)["stage"],"Closure record needs review")
    def test_legacy(self):
        c,s,d,r,w,h,cl=fixtures();h["stage"]="Handoff recorded";self.assertEqual(make_progress(c,s,d,r,w,h,None,[],True)["stage"],"Legacy vendor handoff")
    def test_revision_history(self):
        x=correction_view({"request_id":"r","state":"Replaced","created_at":T,"replaced_at":T,
          "prior_snapshot":{"phase17":{"field":"institution","old_value":"frictional university","new_value":"Fictional University",
          "first_run_at":T.isoformat(),"comparisons":[{"document":"Degree","rows":[{"field":"Institution","before":"Text differs","after":"Text match"}]}]}}})
        self.assertEqual(x["comparisons"][0]["after"],"Text match");self.assertEqual(x["revised"],"Fictional University")
    def test_token_strip(self):
        self.assertNotIn("a"*30,safe_text("vendor_"+"a"*30+" http://127.0.0.1:8504/?token=abc"))
    def test_pdf_default(self):
        text,pages=pdf_text(pdf_bytes(report_fixture()))
        self.assertGreater(pages,0);self.assertIn("TEST ENVIRONMENT",text);self.assertIn("Case Summary",text)
        for secret in ("Private Candidate Sample","Old private university","private-name.pdf","Private comment","recipient@example.com","admin@example.com","private-signed.pdf"):
            self.assertNotIn(secret,text)
    def test_pdf_detailed(self):
        text,pages=pdf_text(pdf_bytes(report_fixture(),True))
        self.assertGreater(pages,0);self.assertIn("Private Candidate Sample",text);self.assertIn("New private university",text);self.assertIn("Private comment",text)
        for secret in ("recipient@example.com","admin@example.com","http://localhost"):
            self.assertNotIn(secret,text)
    def test_pdf_long_fields(self):
        data=report_fixture()
        data["documents"][0]["fields"][0]["form"]="LONG"*250
        data["documents"][0]["fields"][0]["document"]="LONG"*250
        data["vendor_items"][0]["comment"]="COMMENT "*100
        self.assertGreater(pdf_text(pdf_bytes(data,True))[1],1)
    def test_staff_only_policy(self):
        for route in ("/case-workspace/overview","/case-workspace/cases/CASE","/case-workspace/cases/CASE/pdf"):
            self.assertEqual(policy("GET",route)[0],OPS);self.assertIsNone(policy("POST",route)[0])
    def test_email_subject_keeps_test_tag(self):
        subject,body=compose("invitation","DEMO","Full",["PAN Card"],[],link="http://127.0.0.1:8502/?token="+"a"*43)
        self.assertTrue(subject.startswith("[BGV TEST]"));self.assertIn("Document Submission Required",subject)
        self.assertIn("synthetic data only",body)
    def test_overview_counts(self):
        c=report_fixture()["case"]
        summary=overview_summary([c,{**c,"closed":False,"stage":"Correction requested","correction_pending":True}])
        self.assertEqual((summary["total"],summary["completed"],summary["corrections"]),(2,1,1))
    def test_install_idempotent(self):
        for rel in FILES:
            s = Path(rel).read_text(encoding="utf-8-sig")
            if MARK in s:self.assertEqual(s,patch(rel,s))
if __name__=="__main__":unittest.main()
