import ast
from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from backend.utils.field_comparison import (
    normalized,extract_fields,validated_gemini_fields,compare_review,field_report_summary,VERSION
)
from scripts.install_phase15 import patch as integrate

BASE={"full_name":"Phase15 Test Candidate","date_of_birth":"2000-01-01",
      "current_address":"12 Fictional Current Street","education_details":"",
      "company_data":{"schema_id":"dell-v1","permanent_address":"24 Fictional Permanent Street",
      "education":{"qualification":"BSc","institution":"Fictional University","graduation_year":2022}}}
ADOBE=deepcopy(BASE)
ADOBE["company_data"]={"schema_id":"adobe-v1","education":BASE["company_data"]["education"],
    "jobs":[{"employer":"Fictional Alpha","role":"Analyst","start":"2024-01-01","end":"2025-06-30"},
            {"employer":"Fictional Beta","role":"Intern","start":"2022-01-01","end":"2023-01-01"}]}
NATIVE={"partial":False,"observation":"Native text available / inspect"}
def compare(category,text,form=None,quality=None,kind="Same label",corroborated=None):
    result={"declared_type":category,"type_observation":kind,"notes":[]}
    if corroborated:result["_phase15_gemini_evidence"]=corroborated
    return compare_review(result,SimpleNamespace(text=text,quality=quality if quality is not None else NATIVE),form or BASE)
def get(res,name):return next(row for row in res["comparisons"] if row["field"]==name)

class FieldTests(unittest.TestCase):
    def test_case_and_space(self):
        self.assertEqual(normalized("full_name"," Alice   Demo "),normalized("full_name","alice demo"))
        self.assertNotEqual(normalized("full_name","A Demo"),normalized("full_name","Alice Demo"))
    def test_dates(self):
        self.assertEqual(normalized("date_of_birth","31/01/2000"),"2000-01-31")
        self.assertEqual(normalized("date_of_birth","1 January 2000"),"2000-01-01")
        self.assertIsNone(normalized("date_of_birth","04/05/2000"))
        self.assertIsNone(normalized("date_of_birth","2000-02-30"))
    def test_education_strict(self):
        self.assertNotEqual(normalized("qualification","BSc"),normalized("qualification","B Tech"))
    def test_literal_lines_only(self):
        self.assertEqual(extract_fields("Instructions: name: fake\nFull Name: A Demo"),{"full_name":["A Demo"]})
    def test_dell_name_dob(self):
        r=compare("PAN Card","Full Name: Phase15 Test Candidate\nDOB: 2001-01-01\nDegree: BSc")
        self.assertEqual(get(r,"full_name")["status"],"Text match")
        self.assertEqual(get(r,"date_of_birth")["observation"],"Value differs")
        self.assertNotIn("qualification",[row["field"] for row in r["comparisons"]])
    def test_dell_degree_and_university(self):
        r=compare("Bachelor's Qualification Certificate","Full Name: Phase15 Test Candidate\nDegree: BSc\nInstitution: Other University\nGraduation Year: 2022")
        self.assertEqual(get(r,"qualification")["status"],"Text match")
        self.assertEqual(get(r,"institution")["status"],"Text differs")
        self.assertEqual(get(r,"graduation_year")["status"],"Text match")
        self.assertEqual(r["field_comparison_profile"],"Dell")
    def test_dell_typed_address(self):
        r=compare("Aadhaar Card","Current Address: 12 Fictional Current Street\nPermanent Address: 99 Other Street")
        self.assertEqual(get(r,"current_address")["status"],"Text match")
        self.assertEqual(get(r,"permanent_address")["status"],"Text differs")
    def test_address_untyped(self):
        r=compare("Aadhaar Card","Address: 12 Fictional Current Street")
        self.assertEqual(get(r,"address_unspecified")["status"],"Ambiguous address")
    def test_adobe_slot1(self):
        r=compare("Employment 1 - Offer Letter","Employer: Fictional Alpha\nRole: Analyst\nJoining Date: 2024-01-01",ADOBE)
        self.assertEqual(get(r,"employer")["status"],"Text match")
        self.assertEqual(get(r,"employment_start")["status"],"Text match")
    def test_adobe_slot2_wrong_employer(self):
        r=compare("Employment 2 - Offer Letter","Employer: Fictional Alpha",ADOBE)
        self.assertEqual(get(r,"employer")["form_value"],"Fictional Beta")
        self.assertEqual(get(r,"employer")["status"],"Text differs")
    def test_adobe_service_missing_role(self):
        r=compare("Employment 1 - Service Letter","Employer: Fictional Alpha\nEmployment End Date: 2025-06-30",ADOBE)
        self.assertEqual(get(r,"role")["status"],"Missing in document")
        self.assertEqual(get(r,"employment_end")["status"],"Text match")
    def test_current_job(self):
        form=deepcopy(ADOBE);form["company_data"]["jobs"][0]["end"]=None
        r=compare("Employment 1 - Service Letter","Employment End Date: Current",form)
        self.assertEqual(get(r,"employment_end")["status"],"Text match")
    def test_adobe_coi(self):
        self.assertEqual(compare("COI Screenshot","Full Name: X",ADOBE)["comparisons"],[])
    def test_missing_saved_reference(self):
        legacy={"full_name":"Demo","education_details":"BSc; Institution: Fictional University; Graduation year: 2022"}
        r=compare("Graduation Certificate","Degree: BSc\nInstitution: Fictional University\nGraduation Year: 2022",legacy)
        self.assertEqual(get(r,"qualification")["status"],"No saved reference")
        self.assertEqual(get(r,"institution")["status"],"Text match")
    def test_pg_not_mapped_to_generic_degree(self):
        legacy={"education_details":"Degree: BSc\nInstitution: Demo University\nGraduation Year: 2022"}
        r=compare("Post-Graduation Certificate","Degree: MSc",legacy)
        self.assertEqual(get(r,"qualification")["status"],"No saved reference")
    def test_pwC_job_explicit(self):
        legacy={"employment_details":"Previous Employer: Fictional Alpha\nPrevious designation: Analyst\nPrevious employment start date: 2024-01-01"}
        r=compare("Previous Employment Offer Letter","Employer: Fictional Alpha\nRole: Analyst",legacy)
        self.assertEqual(get(r,"employer")["status"],"Text match")
        self.assertEqual(get(r,"role")["status"],"Text match")
    def test_pwC_conflicting_previous_jobs(self):
        legacy={"employment_details":"Previous Employer: Alpha\nPrevious Employer: Beta\nPrevious designation: Analyst"}
        r=compare("Previous Employment Offer Letter","Employer: Alpha\nRole: Analyst",legacy)
        self.assertEqual(get(r,"role")["status"],"No saved reference")
    def test_conflict(self):
        r=compare("PAN Card","DOB: 2000-01-01\nDOB: 2001-01-01")
        self.assertEqual(get(r,"date_of_birth")["status"],"Conflicting document values")
        self.assertEqual(get(r,"date_of_birth")["observation"],"Not comparable")
    def test_quality_blocks_mismatch(self):
        r=compare("PAN Card","DOB: 2001-01-01",quality={"partial":False,"observation":"OCR caution / inspect"})
        self.assertEqual(get(r,"date_of_birth")["status"],"Extraction needs review")
    def test_category_blocks_match(self):
        r=compare("PAN Card","DOB: 2000-01-01",kind="Different label")
        self.assertEqual(get(r,"date_of_birth")["status"],"Category needs review")
    def test_gemini_exact_evidence(self):
        text="Employer: Fictional Alpha\nName: Demo"
        entries=[dict(field="employer",value="Fictional Alpha",quote="Employer: Fictional Alpha"),
                 dict(field="role",value="Fictional Alpha",quote="Employer: Fictional Alpha"),
                 dict(field="full_name",value="Fake",quote="Name: Fake")]
        self.assertEqual(validated_gemini_fields(text,entries),{"employer":["Fictional Alpha"]})
        r=compare("Employment 1 - Offer Letter",text,ADOBE,corroborated={"employer":["Fictional Alpha"]})
        self.assertIn("Gemini",get(r,"employer")["evidence_source"])
        self.assertNotIn("_phase15_gemini_evidence",r)
    def test_summary_no_values(self):
        r=compare("PAN Card","DOB: 2001-01-01")
        s=field_report_summary([r,{}])["field_comparison_summary"]
        self.assertEqual(s["documents_without_phase15"],1)
        self.assertEqual(s["counts"]["Text differs"],1)
        self.assertNotIn("2001",str(s))
    def test_integrated_native_review(self):
        from backend.utils.document_review import analyze_document
        from backend.utils.advanced_ocr import add_diagnostics,extract_document
        import fitz
        with fitz.open() as doc:
            p=doc.new_page()
            p.insert_text((30,30),"PAN Card\nFull Name: Phase15 Test Candidate\nDOB: 2001-01-01")
            ex=extract_document(doc.tobytes(),".pdf")
        r=analyze_document(ex.text,ex.method,ex.notes,"PAN Card",["PAN Card"],BASE)
        r=compare_review(add_diagnostics(r,ex),ex,BASE)
        self.assertEqual(r["field_comparison_version"],VERSION)
        self.assertEqual(get(r,"date_of_birth")["observation"],"Value differs")
    def test_guarded_gemini_mock_single_call(self):
        import json
        import sys
        import types
        from unittest.mock import Mock
        from backend.utils.document_review import analyze_document
        text="SYNTHETIC TEST DOCUMENT\nPAN Card\nFull Name: Phase15 Test Candidate\nDOB: 2000-01-01\nNo real personal information. Not official."
        response={"document_type":"PAN Card","classification_evidence":"PAN Card",
                  "full_name":"Phase15 Test Candidate","date_of_birth":"2000-01-01",
                  "field_evidence":[{"field":"full_name","value":"Phase15 Test Candidate","quote":"Full Name: Phase15 Test Candidate"},
                                    {"field":"date_of_birth","value":"2001-01-01","quote":"DOB: 2001-01-01"}]}
        client=Mock();client.models.generate_content.return_value=SimpleNamespace(text=json.dumps(response))
        google=types.ModuleType("google");genai=types.ModuleType("google.genai");genai.Client=Mock(return_value=client);google.genai=genai
        with patch.dict(sys.modules,{"google":google,"google.genai":genai}),patch.dict("os.environ",{"GEMINI_API_KEY":"not-a-real-key","GEMINI_MODEL":"test-model"}):
            r=analyze_document(text,"PDF text",[],"PAN Card",["PAN Card"],BASE,True)
        client.models.generate_content.assert_called_once()
        self.assertNotIn(BASE["current_address"],client.models.generate_content.call_args.kwargs["contents"])
        r=compare_review(r,SimpleNamespace(text=text,quality=NATIVE),BASE)
        self.assertIn("Gemini",get(r,"full_name")["evidence_source"])
        self.assertNotIn("Gemini",get(r,"date_of_birth")["evidence_source"])
        self.assertEqual(get(r,"date_of_birth")["status"],"Text match")
    def test_no_gemini_without_markers(self):
        from backend.utils.document_review import analyze_document
        with patch("backend.utils.document_review.gemini_suggestion") as request:
            analyze_document("PAN Card","PDF text",[],"PAN Card",["PAN Card"],BASE,True)
            request.assert_not_called()

class InstallerTests(unittest.TestCase):
    def test_route_patch(self):
        old='def f():\n    result = add_diagnostics(result, extracted)\n    return result\n# PHASE14_INTEGRATION\n'
        new=integrate("backend/routes/review.py",old)
        self.assertIn("compare_review(result, extracted, form.form_data)",new)
        self.assertEqual(new,integrate("backend/routes/review.py",new))
        ast.parse(new,feature_version=(3,10))
    def test_rejects_old_route(self):
        with self.assertRaises(ValueError):integrate("backend/routes/workflow.py","def f():pass")

if __name__=="__main__":unittest.main()
