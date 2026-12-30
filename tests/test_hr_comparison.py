"""Fictional in-memory test data only; no API requests or database mutations."""
import ast
from copy import deepcopy
from pathlib import Path
import unittest
from backend.utils import hr_comparison_policy as p
from backend.utils.visual_comparison import apply_saved_visual_comparison
from backend.utils.security_policy import policy, ALL, REVIEW

ROOT=Path(__file__).resolve().parents[1]
FORM={"full_name":"Demo C","date_of_birth":"2001-03-04"}

def result(fields=None,**kwargs):
    data=dict(document_type="PAN Card",type_confidence="high",readability="good",
              fields=fields if fields is not None else {"name":"DEMO CANDIDATE","dob":"04/03/2001"},
              observations=[],risk_indicators=[],missing_fields=[],page_note=None)
    data.update(kwargs)
    return dict(provider="Gemini multimodal",analysis_status="completed",type_observation="Same label",
                declared_type="PAN Card",suggested_type="PAN Card",multimodal_analysis=data,
                extraction_quality={"units_total":1,"units_processed":1})

def choices(fields=None,form=None,**kwargs):
    form=FORM if form is None else form
    compared=apply_saved_visual_comparison(result(fields,**kwargs),"PAN Card",form)
    return compared,{opt["field"]:opt for opt in p.supported_fields(compared,form)}

class TestHRComparison(unittest.TestCase):
    def test_actual_comparison_contract(self):
        review,opts=choices()
        self.assertEqual(set(opts),{"full_name","date_of_birth"})
        self.assertEqual(opts["full_name"]["ai_observation"],"Extraction needs review")
        self.assertEqual(opts["date_of_birth"]["ai_observation"],"Unclear format")
        self.assertEqual(sum(r["observation"]=="Not comparable" for r in review["comparisons"]),2)

    def test_initial_expansion_does_not_modify_ai(self):
        review,opts=choices()
        before=deepcopy(review)
        self.assertEqual(p.interpret(opts["full_name"],"initial_expansion"),"HR-reviewed name variation consistent")
        self.assertEqual(review,before)
        self.assertEqual(p.interpret(opts["full_name"],"difference"),"HR-reviewed text differs")
        self.assertEqual(p.interpret(opts["full_name"],"unclear"),"HR review unresolved")

    def test_date_format_computes_match_or_difference(self):
        _,opts=choices()
        self.assertEqual(p.interpret(opts["date_of_birth"],"date_dmy"),"HR-reviewed text match")
        self.assertEqual(p.interpret(opts["date_of_birth"],"date_mdy"),"HR-reviewed text differs")
        self.assertEqual(p.interpret(opts["date_of_birth"],"unclear"),"HR review unresolved")
        with self.assertRaises(ValueError):p.interpret(opts["date_of_birth"],"initial_expansion")

    def test_only_supported_initials(self):
        self.assertTrue(p.initial_variant("Demo C.","DEMO Candidate"))
        self.assertTrue(p.initial_variant("DEMO Candidate","Demo C"))
        for a,b in [("Demo C","Other Candidate"),("D C","Demo Candidate"),
                    ("Demo C","Demo Other"),("Candidate Demo","Demo C"),("Demo 3 C","Demo 4 Candidate"),
                    ("Demo Candidate","Demo Candidate"),("Demo Canditate","Demo Candidate")]:
            self.assertFalse(p.initial_variant(a,b),(a,b))

    def test_cannot_confirm_arbitrary_difference(self):
        _,opts=choices({"name":"Different Person","dob":"2001-03-04"})
        self.assertEqual(set(opts),{"full_name"})
        with self.assertRaises(ValueError):p.interpret(opts["full_name"],"initial_expansion")
        self.assertEqual(p.interpret(opts["full_name"],"difference"),"HR-reviewed text differs")

    def test_exact_matches_are_not_review_candidates(self):
        _,opts=choices({"name":"DEMO C","dob":"2001-03-04"})
        self.assertEqual(opts,{})

    def test_incomplete_and_uncertain_results(self):
        for kw in [{"readability":"partial"},{"type_confidence":"medium"},{"missing_fields":["dob"]},
                   {"observations":[{"description":"Unclear text"}]},{"risk_indicators":["Crop"]},
                   {"page_note":"A page may be missing"}]:
            _,opts=choices(**kw)
            self.assertEqual(opts,{},kw)
        review,_=choices()
        for change in [{"analysis_status":"unavailable"},{"type_observation":"Different label"},
                       {"provider":"Local rules"},{"field_comparison_version":"15.0"}]:
            self.assertFalse(p.supported_fields({**review,**change},FORM))

    def test_stale_form_and_conflicting_rows(self):
        review,_=choices()
        self.assertFalse(p.supported_fields(review,{"full_name":"Other Candidate","date_of_birth":"2002-05-06"}))
        duplicated=deepcopy(review);duplicated["comparisons"]+=duplicated["comparisons"]
        self.assertFalse(p.supported_fields(duplicated,FORM))
        invalid=deepcopy(review);invalid["comparisons"][0]["document_value"]="DEMO CANDIDATE | Other"
        self.assertNotIn("full_name",{x["field"] for x in p.supported_fields(invalid,FORM)})

    def test_missing_unreadable_value_not_overridden(self):
        _,opts=choices({"name":None,"dob":"unreadable"})
        self.assertEqual(opts,{})

    def test_evidence_key_detects_all_changes(self):
        review,_=choices()
        parts=["CASE-DEMO","doc-demo","a"*64,FORM,review,"2026-12-01T00:00:00+00:00"]
        key=p.evidence_key(*parts)
        self.assertEqual(key,p.evidence_key(*deepcopy(parts)))
        updates=["OTHER","other-doc","b"*64,{**FORM,"full_name":"Demo X"},
                 {**review,"notes":["new review"]},"2026-12-02T00:00:00+00:00"]
        for i,value in enumerate(updates):
            newer=list(parts);newer[i]=value
            self.assertNotEqual(key,p.evidence_key(*newer))

    def test_comment_validation(self):
        self.assertEqual(p.clean_comment("  Reviewed document and form.  "),"Reviewed document and form.")
        for comment in ["", "hi","x"*1001,"bad\x00comment",None]:
            with self.assertRaises(ValueError):p.clean_comment(comment)

    def test_staff_policy_and_existing_review_role(self):
        base="/review/cases/DEMO/documents/123"
        for method,suffix in [("GET","/hr-comparison"),("POST","/hr-comparison"),("GET","/original")]:
            roles,action=policy(method,base+suffix)
            self.assertEqual(roles,ALL)
            self.assertNotIn("candidate",roles)
            self.assertNotIn("vendor",roles)
        self.assertEqual(policy("POST",base)[0],REVIEW)
        self.assertIsNone(policy("DELETE",base+"/hr-comparison")[0])
        self.assertIsNone(policy("POST",base+"/original")[0])

    def test_wiring_and_python310_syntax(self):
        paths=["backend/main.py","backend/models/hr_comparison.py","backend/routes/hr_comparison.py",
               "backend/utils/hr_comparison_policy.py","backend/utils/security_policy.py",
               "frontend/review_app.py","frontend/case_workspace.py","frontend/hr_comparison_panel.py"]
        contents={name:(ROOT/name).read_text(encoding="utf-8-sig") for name in paths}
        for name,source in contents.items():ast.parse(source,filename=name,feature_version=(3,10))
        self.assertIn("app.include_router(hr_comparison.router)",contents["backend/main.py"])
        self.assertIn("render_hr_comparison(st, cid, selected",contents["frontend/review_app.py"])
        self.assertIn("render_hr_comparison(st,cid,key",contents["frontend/case_workspace.py"])
        self.assertIn('db.add(event);db.commit()',contents["backend/routes/hr_comparison.py"])
        self.assertNotIn('review.result=',contents["backend/routes/hr_comparison.py"])
        self.assertNotIn('review.reviewed_at=',contents["backend/routes/hr_comparison.py"])

if __name__=="__main__":unittest.main()
