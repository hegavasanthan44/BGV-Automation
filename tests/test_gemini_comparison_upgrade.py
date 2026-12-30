"""No live API, actual candidate records, network or database writes."""
from copy import deepcopy
import io
import os
import unittest
from unittest.mock import patch
from backend.utils.visual_comparison import apply_saved_visual_comparison as compare, VERSION
from backend.utils.ai_review_colours import document_first_look
from backend.utils.discrepancy_policy import summarize_review, compare_snapshots
from backend.utils import visual_document as visual
from backend.utils.review_pipeline import process_review

FORM={"full_name":"Demo Candidate","date_of_birth":"2001-03-04"}
def result(fields=None,**changes):
    data=dict(document_type="PAN Card",type_confidence="high",readability="good",
              fields=fields if fields is not None else {"name":"demo candidate","dob":"2001-03-04"},
              observations=[],risk_indicators=[],missing_fields=[],page_note=None,
              summary="Fictional sample")
    data.update(changes)
    return dict(provider="Gemini multimodal",analysis_status="completed",type_observation="Same label",
                declared_type="PAN Card",suggested_type="PAN Card",multimodal_analysis=data,
                extraction_quality={"units_total":1,"units_processed":1,"partial":True},text_length=0)

def row_for(out,field):
    return next(r for r in out["comparisons"] if r["field"]==field)

def view(out):
    x=summarize_review(out,"PAN Card")
    return {"has_review":True,"quality":x["quality"],"review_version":x["version"],
            "category_observation":x["category"],"provider":out["provider"],
            "matches":x["text_matches"],"differences":x["text_differences"],
            "not_comparable":x["not_comparable"],"upload_check":"Review required",
            "fields":[{"observation":r["status"],"form":r["form_value"],"document":r["document_value"]}
                      for r in out["comparisons"]]}

class Tests(unittest.TestCase):
    def test_exact_normalized_name_and_date_green(self):
        out=compare(result({"name":" DEMO  candidate ","dob":"4 March 2001"}),"PAN Card",FORM)
        self.assertEqual(out["field_comparison_version"],VERSION)
        self.assertEqual(out["field_status_counts"]["Text match"],2)
        self.assertEqual(document_first_look(view(out),True)[0],"GREEN")
        self.assertEqual(document_first_look(view(out),False)[0],"ORANGE")

    def test_initial_variation_is_not_exact(self):
        out=compare(result({"name":"Demo Candidate","dob":"2001-03-04"}),"PAN Card",
                    {**FORM,"full_name":"Demo C"})
        r=row_for(out,"full_name")
        self.assertEqual(r["observation"],"Not comparable")
        self.assertIn("Possible initial",r["reason"])
        self.assertEqual(document_first_look(view(out),True)[0],"ORANGE")

    def test_real_text_difference_red(self):
        out=compare(result({"name":"Another Person","dob":"2001-03-04"}),"PAN Card",FORM)
        self.assertEqual(row_for(out,"full_name")["status"],"Text differs")
        self.assertEqual(document_first_look(view(out),True)[0],"RED")

    def test_date_ambiguous_no_assumption(self):
        out=compare(result({"name":"Demo Candidate","dob":"04/03/2001"}),"PAN Card",FORM)
        r=row_for(out,"date_of_birth")
        self.assertEqual(r["status"],"Unclear format")
        self.assertIn("DD/MM/YYYY",r["reason"])
        self.assertEqual(r["document_value"],"04/03/2001")
        self.assertEqual(document_first_look(view(out),True)[0],"ORANGE")

    def test_printed_format_match_and_mismatch(self):
        for fmt,expected in [("DD/MM/YYYY","Text match"),("MM/DD/YYYY","Text differs")]:
            fields={"name":"Demo Candidate","dob":"04/03/2001","date_of_birth_format":fmt,
                    "date_of_birth_format_evidence":"DOB ("+fmt+")"}
            out=compare(result(fields),"PAN Card",FORM)
            self.assertEqual(row_for(out,"date_of_birth")["status"],expected)
            self.assertEqual(row_for(out,"date_of_birth")["document_value"],"04/03/2001")
        fields.pop("date_of_birth_format_evidence")
        self.assertEqual(row_for(compare(result(fields),"PAN Card",FORM),"date_of_birth")["status"],"Unclear format")

    def test_unambiguous_numeric_both_orders(self):
        for raw in ["20/03/2001","03/20/2001"]:
            out=compare(result({"name":"Demo Candidate","dob":raw}),"PAN Card",{**FORM,"date_of_birth":"2001-03-20"})
            self.assertEqual(row_for(out,"date_of_birth")["status"],"Text match")

    def test_missing_risk_and_category_mismatch(self):
        for kwargs in [{"readability":"poor"},{"risk_indicators":["uncertain text"]},{"missing_fields":["dob"]},{"type_confidence":"low"}]:
            out=compare(result(**kwargs),"PAN Card",FORM)
            self.assertEqual(out["field_status_counts"]["Text match"],0)
            self.assertEqual(document_first_look(view(out),True)[0],"ORANGE")
        wrong=result();wrong.update(type_observation="Different label",suggested_type="Aadhaar Card")
        out=compare(wrong,"PAN Card",FORM)
        self.assertEqual(document_first_look(view(out),True)[0],"RED")
        self.assertEqual(out["field_status_counts"]["Text match"],0)

    def test_empty_scope_and_missing_values_are_not_green(self):
        out=compare(result({"other":"read"}),"PAN Card",FORM)
        self.assertEqual(document_first_look(view(out),True)[0],"ORANGE")
        self.assertEqual(out["field_status_counts"]["Text match"],0)

    def test_recomparison_no_network_and_no_mutation(self):
        old=result()
        old["field_comparison_version"]="15.0"
        old["notes"]=["old Gemini observations"]
        before=deepcopy(old)
        with patch.object(visual,"analyze_visual") as api:
            out=compare(old,"PAN Card",FORM)
            api.assert_not_called()
        self.assertEqual(old,before)
        self.assertEqual(out["multimodal_analysis"],old["multimodal_analysis"])
        self.assertEqual(out["notes"],old["notes"])
        self.assertNotEqual(out["field_comparison_version"],old["field_comparison_version"])
        a=summarize_review(old,"PAN Card")
        b=summarize_review(out,"PAN Card")
        self.assertIsNone(compare_snapshots(a,b)["now_match"])

    def test_live_adapter_mocked_preserves_paid_gate(self):
        from PIL import Image
        b=io.BytesIO();Image.new("RGB",(50,50),"white").save(b,"PNG")
        obj=visual.Analysis(document_type="PAN Card",type_confidence="high",summary="Fixture",
             readability="good",fields={"name":"Demo Candidate","dob":"2001-03-04"},employment_history=[],
             expected_fields=["name","dob"],missing_fields=[],observations=[],risk_indicators=[],page_note=None)
        env={"BGV_GEMINI_ORIGINAL_ALL_CASES":"true","AGENT_ALLOW_GEMINI":"true",
             "BGV_GEMINI_ORIGINAL_APPROVED_PAID":"true","BGV_GEMINI_VISUAL_APPROVED":"true",
             "GEMINI_MODEL":"mock","BGV_GEMINI_ORIGINAL_API_KEY":"mock-paid",
             "BGV_GEMINI_AUTOMATIC_ORIGINAL":"true","BGV_GEMINI_ORGANIZATION_AUTHORIZED":"true"}
        form={**FORM,"gemini_automatic_notice_version":"automatic-gemini-original-v1"}
        with patch.dict(os.environ,env,clear=True),patch.object(visual,"analyze_visual",return_value=obj) as api:
            kwargs=dict(use_gemini=True,engine="visual",pilot=True,visual_confirmed=True)
            out=process_review(b.getvalue(),"png","PAN Card",["PAN Card"],form,"DELL-BGV-MOCK",**kwargs)
            self.assertEqual(out["field_status_counts"]["Text match"],2)
            self.assertEqual(api.call_args.kwargs["api_key"],"mock-paid")
            api.reset_mock()
            denied=process_review(b.getvalue(),"png","PAN Card",["PAN Card"],FORM,"DELL-BGV-MOCK",**kwargs)
            api.assert_not_called()
            self.assertEqual(denied["analysis_status"],"unavailable")
            self.assertEqual(denied["field_status_counts"]["Text match"],0)

if __name__=="__main__":
    unittest.main()
