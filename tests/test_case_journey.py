"""Pure presentation/compatibility tests: synthetic values; no provider calls."""
import ast
from copy import deepcopy
from pathlib import Path
import importlib.util
import unittest
from backend.utils.case_journey import journey, hr_evidence_context, hr_annotation_summary
from backend.utils.visual_comparison import apply_saved_visual_comparison
from backend.utils.ai_review_colours import checklist_rows, colour_counts

ROOT=Path(__file__).resolve().parents[1]
def load_frontend(name):
    spec=importlib.util.spec_from_file_location(name,ROOT/"frontend"/(name+".py"))
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module

rail=load_frontend("journey_panel")
checklist=load_frontend("ai_review_panel")
BASE=dict(submitted=True,missing=[],workflow_current=True,package_current=True,
          signed_report_recorded=False,closed=False,correction_pending=False)

def stage(label,**kwargs):
    return journey({**BASE,"stage":label,**kwargs})

FORM={"full_name":"Demo C","date_of_birth":"2001-03-04"}
DOC={"document_id":"demo-doc","sha256":"a"*64}
def saved_review():
    res={"provider":"Gemini multimodal","analysis_status":"completed","type_observation":"Same label",
         "declared_type":"PAN Card","suggested_type":"PAN Card",
         "multimodal_analysis":{"document_type":"PAN Card","type_confidence":"high","readability":"good",
             "fields":{"name":"Demo Candidate","dob":"04/03/2001"},"missing_fields":[],"observations":[],
             "risk_indicators":[],"page_note":None},"extraction_quality":{}}
    return {"result":apply_saved_visual_comparison(res,"PAN Card",FORM),"reviewed_at":"2026-12-01T00:00:00+00:00"}

def event(context,field,outcome):
    return {"document_id":context["document_id"],"evidence_key":context["evidence_key"],
            "field":field,"outcome":outcome}

class JourneyTests(unittest.TestCase):
    def test_collecting(self):
        out=stage("Collecting documents",submitted=False,missing=["PAN Card"])
        self.assertEqual(out["active_index"],0)
        self.assertEqual([x["state"] for x in out["steps"]],["current"]+["pending"]*5)

    def test_hr_review(self):
        for status in ("Awaiting document review","Awaiting package preparation","Awaiting vendor approval","Awaiting vendor invitation"):
            out=stage(status)
            self.assertEqual(out["active_index"],1,status)
            self.assertEqual(out["steps"][2]["state"],"pending")

    def test_vendor_and_results(self):
        self.assertEqual(stage("Vendor verification")["active_index"],2)
        self.assertEqual(stage("Legacy vendor handoff")["active_index"],2)
        self.assertEqual(stage("Awaiting signed report")["active_index"],3)
        self.assertEqual(stage("Awaiting signed report")["steps"][4]["state"],"pending")

    def test_signed_report_current_and_closed(self):
        report={"filename":"Demo.pdf"}
        for label,closed,idx in [("Awaiting recruiter closure",False,4),("Background verification completed",True,5)]:
            case={**BASE,"stage":label,"signed_report_recorded":True,"closed":closed}
            out=journey(case,report)
            self.assertEqual(out["active_index"],idx)
            if closed:self.assertTrue(all(x["state"]=="reached" for x in out["steps"]))
            else:self.assertEqual(out["steps"][-1]["state"],"pending")

    def test_inconsistency_missing_and_policy(self):
        for label in ("Closure record needs review","Policy review required","Unknown stage"):
            self.assertIsNone(stage(label)["active_index"])
        case={**BASE,"stage":"Background verification completed","signed_report_recorded":True,"closed":True}
        self.assertIsNone(journey(case,None,True)["active_index"])
        self.assertIsNone(journey(case,None)["active_index"])
        self.assertIsNone(journey({**case,"closed":False},{"filename":"Demo.pdf"})["active_index"])

    def test_rework_not_current(self):
        self.assertEqual(stage("Vendor verification",package_current=False)["active_index"],1)
        self.assertEqual(stage("Vendor verification",workflow_current=False)["active_index"],1)
        self.assertEqual(stage("Correction requested",correction_pending=True)["active_index"],0)
        self.assertEqual(stage("Vendor verification",missing=["PAN Card"])["active_index"],0)
        self.assertEqual(stage("Vendor access revoked")["active_index"],1)

    def test_hr_empty_partial_and_complete(self):
        ctx=hr_evidence_context("demo-case",DOC,saved_review(),FORM)
        self.assertEqual(ctx["fields"],{"full_name","date_of_birth"})
        a=event(ctx,"full_name","HR-reviewed name variation consistent")
        b=event(ctx,"date_of_birth","HR-reviewed text match")
        self.assertEqual(hr_annotation_summary(ctx,[])["status"],"Not reviewed")
        self.assertEqual(hr_annotation_summary(ctx,[a]),{"status":"Some field notes","recorded":1,"eligible":2})
        self.assertEqual(hr_annotation_summary(ctx,[a,b]),{"status":"Field notes recorded","recorded":2,"eligible":2})

    def test_hr_difference_and_unresolved(self):
        ctx=hr_evidence_context("demo-case",DOC,saved_review(),FORM)
        d=event(ctx,"date_of_birth","HR-reviewed text differs")
        u=event(ctx,"full_name","HR review unresolved")
        self.assertEqual(hr_annotation_summary(ctx,[u])["status"],"Clarification noted")
        self.assertEqual(hr_annotation_summary(ctx,[d,u])["status"],"Difference noted")

    def test_hr_stale_ref_or_new_evidence(self):
        r=saved_review()
        old=hr_evidence_context("demo-case",DOC,r,FORM)
        e=event(old,"full_name","HR-reviewed name variation consistent")
        new=hr_evidence_context("demo-case",{**DOC,"sha256":"b"*64},r,FORM)
        self.assertEqual(hr_annotation_summary(new,[e])["recorded"],0)
        form={**FORM,"full_name":"Other Person"}
        ctx=hr_evidence_context("demo-case",DOC,r,form)
        self.assertNotIn("full_name",ctx["fields"])
        self.assertEqual(hr_annotation_summary(ctx,[e])["recorded"],0)
        new=hr_evidence_context("demo-case",DOC,{**r,"reviewed_at":"2026-12-02"},FORM)
        self.assertEqual(hr_annotation_summary(new,[e])["recorded"],0)

    def test_hr_no_duplicate_old_event_and_wrong_doc(self):
        ctx=hr_evidence_context("demo-case",DOC,saved_review(),FORM)
        a=event(ctx,"full_name","HR review unresolved")
        b=event(ctx,"full_name","HR-reviewed text differs")
        c={**event(ctx,"date_of_birth","HR-reviewed text match"),"document_id":"different-doc"}
        self.assertEqual(hr_annotation_summary(ctx,[a,b,c]),{"status":"Clarification noted","recorded":1,"eligible":2})

    def test_ai_colours_unchanged(self):
        docs=[{"document_id":"demo-doc","category":"PAN Card","filename":"Demo.pdf","has_review":True,
          "quality":"Text available / inspect","review_version":"15.1-gemini","category_observation":"Match — category only",
          "matches":0,"differences":0,"not_comparable":2,"provider":"Gemini multimodal",
          "hr_review":{"status":"Field notes recorded","eligible":2,"recorded":2}}]
        rows=checklist_rows({"mandatory":["PAN Card"],"conditional":["Certificate"]},docs,True)
        before=colour_counts(rows)
        self.assertEqual(before["ORANGE"],2)
        rows[0]["hr_review"]=docs[0]["hr_review"]
        self.assertEqual(colour_counts(rows),before)
        self.assertIn("Field notes recorded",checklist.checklist_html(rows))

    def test_html_escapes_user_values(self):
        out=checklist.checklist_html([{"checklist_item":"<script>danger</script>","file":"<img>",
            "reason":"<b>bad</b>","status":"Needs review","ai_review":"ORANGE",
            "hr_review":{"status":"<form>","eligible":2,"recorded":1}}])
        for raw in ("<script>","<img>","<form>","<b>bad</b>"):self.assertNotIn(raw,out)
        self.assertIn("&lt;script&gt;",out)
        self.assertIn("&lt;form&gt;",out)
        out=rail.journey_html([{"label":"<script>","state":"other"}])
        self.assertIn("&lt;script&gt;",out)
        self.assertNotIn("<script>",out)

    def test_wiring_and_auth_preserved(self):
        paths=["frontend/case_workspace.py","frontend/closure_panel.py","frontend/hr_comparison_panel.py",
               "frontend/ai_review_panel.py","frontend/journey_panel.py","backend/utils/case_workspace_service.py",
               "backend/utils/case_journey.py"]
        sources={rel:(ROOT/rel).read_text(encoding="utf-8-sig") for rel in paths}
        for rel,s in sources.items():ast.parse(s,filename=rel,feature_version=(3,10))
        workspace=sources["frontend/case_workspace.py"]
        for tab in ("Documents","Case details","Vendor","Discrepancies","Reports & closure","Email","Audit history"):
            self.assertIn('"'+tab+'"',workspace)
        self.assertIn('render_closure_panel(case_id=cid,section="vendor")',workspace)
        self.assertIn('render_closure_panel(case_id=cid,section="reports")',workspace)
        self.assertIn('render_correction_panel(case_id=cid)',workspace)
        self.assertIn('render_email_panel(case_id=cid)',workspace)
        self.assertIn('render_hr_comparison(st,cid,key',workspace)
        self.assertIn('read_only(db)',(ROOT/"backend/routes/case_workspace.py").read_text(encoding="utf-8-sig"))
        self.assertNotIn("Doc.content",sources["backend/utils/case_workspace_service.py"])
        self.assertNotIn("db.commit",sources["backend/utils/case_workspace_service.py"])
        self.assertIn('action(path+"/approve",{"synthetic_only":True,"human_reviewed":True',sources["frontend/closure_panel.py"])
        self.assertIn('action(path+"/close",{"synthetic_only":True,"inspected_signed_pdf":True',sources["frontend/closure_panel.py"])

if __name__=="__main__":unittest.main()
