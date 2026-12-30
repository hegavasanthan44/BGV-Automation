"""Offline tests for unsigned report generation. No production or real employee data."""
import ast
import copy
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch
import pymupdf
from fastapi import HTTPException
from backend.utils.closure_policy import make_items
from backend.utils.vendor_handoff import fingerprint
from backend.utils.vendor_report_pdf import report_snapshot, render_pdf
from backend.utils.security_policy import policy

ROOT=Path(__file__).resolve().parents[1]
STAMP=datetime(2026,12,30,12,0,tzinfo=timezone.utc)
MANIFEST={
    "case_id":"DEMO-BGV-001","bgv_type":"Standard","vendor":"Example Vendor",
    "sharing_mode":"authorized_original","reference_form":{"full_name":"Demo Candidate",
        "date_of_birth":"not copied","phone":"not copied","current_address":"secret address"},
    "documents":[{"document_id":"d1","document_type":"PAN Card","filename":"demo_pan.pdf"},
                 {"document_id":"d2","document_type":"Aadhaar Card","filename":"demo_id.pdf"}],
    "checks":["Identity Check","E-Court Verification","Database Check","Education Verification","Employment Verification"],
    "observations":{"difference_count":0,"category_exception_count":0,"inspection_count":2,
                    "conditional_for_human_review":["Bachelor's Qualification Certificate"]}}
REVIEW={"documents":[{"document_id":"d1"},{"document_id":"d2"}]}
ITEMS=[{**i,"state":"Passed","comment":"Reviewed independent evidence for example case."}
       for i in make_items(MANIFEST,REVIEW)]

def snapshot(manifest=None, items=None, **kwargs):
    m=copy.deepcopy(MANIFEST) if manifest is None else manifest
    args={"package_fingerprint":fingerprint(m),"company":"Example Company","candidate_name":"Registration name",
          "generated_at":STAMP,"original":True}
    args.update(kwargs)
    return report_snapshot(m,copy.deepcopy(ITEMS) if items is None else items,**args)

def pdf_text(data):
    with pymupdf.open(stream=data,filetype="pdf") as pdf:
        return "\n".join(p.get_text() for p in pdf), len(pdf)

class ReportTests(TestCase):
    def test_pdf_contains_results_and_blank_signature(self):
        s=snapshot()
        content=render_pdf(s)
        self.assertTrue(content.startswith(b"%PDF-"))
        output,pages=pdf_text(content)
        for term in ("Background verification report","Demo Candidate","DEMO-BGV-001","Example Company",
                     "Example Vendor","PAN Card","Aadhaar Card","Identity Check","Employment Verification",
                     "7/7 items recorded as Passed","Reviewed independent evidence","Vendor authorization and signature",
                     "Actual verification completion date","Signature:","Generated unsigned","Bachelor's Qualification Certificate",
                     "30 Dec 2026, 17:30:00 IST"):
            self.assertIn(term,output)
        for private in ("secret address","Registration name","not copied","FICTIONAL TEST ONLY"):
            self.assertNotIn(private,output)
        self.assertGreater(pages,0)

    def test_only_actual_recorded_results_and_exact_inventory(self):
        for state in ("Pending","Failed","Needs clarification"):
            items=copy.deepcopy(ITEMS);items[0]["state"]=state
            with self.assertRaises(ValueError):snapshot(items=items)
        items=copy.deepcopy(ITEMS);items[1]["comment"]=""
        with self.assertRaises(ValueError):snapshot(items=items)
        with self.assertRaises(ValueError):snapshot(items=ITEMS[:-1])
        items=copy.deepcopy(ITEMS);items[0]["label"]="Unapproved document"
        with self.assertRaises(ValueError):snapshot(items=items)
        with self.assertRaises(ValueError):snapshot(package_fingerprint="changed")
        with self.assertRaises(ValueError):snapshot(original=False)

    def test_result_fingerprint_changes_when_remarks_change(self):
        first=snapshot()
        edited=copy.deepcopy(ITEMS);edited[0]["comment"]="Updated independently verified observation."
        second=snapshot(items=edited)
        self.assertNotEqual(first["result_fingerprint"],second["result_fingerprint"])
        self.assertEqual(first["package_fingerprint"],second["package_fingerprint"])

    def test_fictional_report_visibly_marked(self):
        m=copy.deepcopy(MANIFEST);m.pop("sharing_mode");m.pop("reference_form")
        m["fictional_candidate_form"]={"full_name":"Fictional Candidate"}
        output,_=pdf_text(render_pdf(snapshot(m,original=False)))
        self.assertIn("FICTIONAL TEST ONLY",output)
        self.assertIn("Fictional Candidate",output)

    def test_markup_escaped_and_multipage_remarks(self):
        items=copy.deepcopy(ITEMS)
        for i in items:i["comment"]="<check> & literal " + "All record details retained for review. "*11
        output,pages=pdf_text(render_pdf(snapshot(items=items)))
        self.assertGreaterEqual(pages,2)
        self.assertIn("<check> & literal",output)
        self.assertIn("Vendor authorization and signature",output)
        self.assertIn("Page "+str(pages),output)
        self.assertNotIn("secret address",output)

    def test_restricted_pdf_route_and_existing_upload(self):
        self.assertEqual(policy("GET","/vendor-portal/generated-report")[0],"vendor")
        self.assertEqual(policy("POST","/vendor-portal/generated-report")[0],None)
        self.assertEqual(policy("POST","/vendor-portal/signed-report")[0],"vendor")
        route=(ROOT/"backend/routes/closure.py").read_text(encoding="utf-8")
        parsed=ast.parse(route)
        funcs={n.name:ast.unparse(n) for n in parsed.body if isinstance(n,ast.FunctionDef)}
        self.assertIn("access(db, bearer(authorization), code)",funcs["generated_report"])
        self.assertIn("not all_passed(row.items)",funcs["generated_report"])
        self.assertIn("row.signed_report_id",funcs["generated_report"])
        self.assertIn("Cache-Control",funcs["generated_report"])
        self.assertNotIn("row.signed_report_id =",funcs["generated_report"])
        self.assertIn("not accepted(db, row, SIGNED)",funcs["upload"])
        self.assertIn("signed_attestation",funcs["upload"])
        ui=(ROOT/"frontend/vendor_app.py").read_text(encoding="utf-8")
        self.assertIn('call("GET","/generated-report")',ui)
        self.assertIn('cached.get("key")!=draft_key',ui)

    def test_signed_request_gate_remains_in_place(self):
        # Compare key existing upload and recruiter close functions at source level.
        route=(ROOT/"backend/routes/closure.py").read_text(encoding="utf-8")
        tree=ast.parse(route)
        funcs={n.name:ast.unparse(n) for n in tree.body if isinstance(n,ast.FunctionDef)}
        self.assertIn("row.signed_report_id",funcs["upload"])
        self.assertIn("not all_passed(row.items)",funcs["upload"])
        self.assertIn("not signed_attestation",funcs["upload"])
        self.assertNotIn("generated_report",funcs["upload"])

    def test_generation_denied_on_invalid_session_or_already_signed(self):
        # Execute the actual endpoint body with mock auth and DB; no actual records.
        route=(ROOT/"backend/routes/closure.py").read_text(encoding="utf-8")
        f=next(n for n in ast.parse(route).body if isinstance(n,ast.FunctionDef) and n.name=="generated_report")
        f.decorator_list=[];f.returns=None
        for arg in f.args.args:arg.annotation=None
        f.args.defaults=[]
        env={"access":Mock(side_effect=HTTPException(401,"Private vendor access required")),
             "bearer":lambda token:token,"HTTPException":HTTPException,"all_passed":lambda _:True}
        exec(compile(ast.fix_missing_locations(ast.Module(body=[f],type_ignores=[])),"closure.py","exec"),env)
        with self.assertRaises(HTTPException) as ctx:env["generated_report"]("invalid",Mock(),"")
        self.assertEqual(ctx.exception.status_code,401)
        env["access"]=Mock(return_value=(Mock(),SimpleNamespace(signed_report_id="stored",items=ITEMS),Mock()))
        with self.assertRaises(HTTPException) as ctx:env["generated_report"]("private",Mock(),"valid")
        self.assertEqual(ctx.exception.status_code,409)
        env["access"]=Mock(return_value=(Mock(),SimpleNamespace(signed_report_id=None,items=[]),Mock()))
        env["all_passed"]=lambda _:False
        with self.assertRaises(HTTPException) as ctx:env["generated_report"]("private",Mock(),"valid")
        self.assertEqual(ctx.exception.status_code,409)
