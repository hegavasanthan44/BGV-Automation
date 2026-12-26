import unittest
import ast
import copy
from backend.utils.discrepancy_policy import (
    review_digest,summarize_review,make_draft,document_discrepancy,compare_snapshots,attach_first_review
)
from frontend.discrepancy_panel import csv_report
from scripts.install_phase16 import patch as integrate

def review(status="Text differs",category="Same label",suggested="PAN Card"):
    return {"field_comparison_version":"15.0","type_observation":category,"suggested_type":suggested,
            "extraction_quality":{"observation":"Native text available / inspect","partial":False},
            "comparisons":[{"field":"full_name","status":"Text match","form_value":"Sensitive Fictional Name"},
                {"field":"date_of_birth","status":status,"form_value":"2000-01-01","document_value":"2001-01-01"}]}

class DiscrepancyTests(unittest.TestCase):
    def test_difference_draft(self):
        d=document_discrepancy(review(),"PAN Card")
        self.assertEqual(d["kind"],"Replacement candidate")
        self.assertIn("Date of birth",d["draft"])
        self.assertIn("If the form is incorrect",d["draft"])
        self.assertNotIn("2000-01-01",str(d))
        self.assertNotIn("Sensitive Fictional Name",str(d))
    def test_clean_no_automatic_request(self):
        d=document_discrepancy(review("Text match"),"PAN Card")
        self.assertEqual(d["kind"],"No reported text difference")
        self.assertEqual(d["draft"],"")
    def test_missing_field_inspection(self):
        d=document_discrepancy(review("Missing in document"),"PAN Card")
        self.assertEqual(d["kind"],"Review first")
        self.assertIn("Date of birth",d["draft"])
    def test_unknown_category(self):
        d=document_discrepancy(review(suggested="Unknown"),"PAN Card")
        self.assertEqual(d["kind"],"Review first")
    def test_category_mismatch(self):
        d=document_discrepancy(review(category="Different label",suggested="Form 16"),"PAN Card")
        self.assertEqual(d["kind"],"Replacement candidate")
    def test_caution_before_category_mismatch(self):
        r=review(category="Different label",suggested="Form 16")
        r["extraction_quality"]["partial"]=True
        self.assertEqual(document_discrepancy(r,"PAN Card")["kind"],"Review first")
    def test_no_reference(self):
        self.assertEqual(document_discrepancy(review("No saved reference"),"PAN Card")["kind"],"Review first")
    def test_not_analyzed(self):
        self.assertEqual(document_discrepancy(None,"PAN Card")["kind"],"Review first")
    def test_legacy(self):
        r={"suggested_type":"PAN Card","comparisons":[{"field":"full_name","observation":"Value differs"}]}
        s=summarize_review(r,"PAN Card")
        self.assertEqual(s["version"],"legacy")
        self.assertEqual(s["text_differences"],1)
    def test_digest_order_and_staleness(self):
        r=review();same=dict(reversed(list(r.items())))
        self.assertEqual(review_digest(r),review_digest(same))
        self.assertNotEqual(review_digest(r),review_digest(review("Text match")))
        self.assertEqual(len(review_digest(r)),64)
    def test_snapshot_changed(self):
        before=summarize_review(review(),"PAN Card")
        after=summarize_review(review("Text match"),"PAN Card")
        c=compare_snapshots(before,after)
        self.assertEqual(c["now_match"],1)
        self.assertEqual(c["remaining_differences"],0)
        self.assertEqual(c["new_differences"],0)
    def test_snapshot_new_difference(self):
        before=summarize_review(review("Text match"),"PAN Card")
        after=summarize_review(review(),"PAN Card")
        self.assertEqual(compare_snapshots(before,after)["new_differences"],1)
    def test_snapshot_historical_version(self):
        before=summarize_review(review(),"PAN Card");before["version"]="legacy"
        after=summarize_review(review("Text match"),"PAN Card")
        c=compare_snapshots(before,after)
        self.assertIsNone(c["now_match"])
    def test_snapshot_pending(self):
        self.assertEqual(compare_snapshots(summarize_review(review(),"PAN Card"),None)["rows"],[])
    def test_first_snapshot_immutable(self):
        prior={"grant_id":"test","manifest":{"x":1},"fingerprint":"fixture","phase16":{"version":"16.0","before":{"test":True}}}
        original=copy.deepcopy(prior)
        before=summarize_review(review(),"PAN Card")
        after=summarize_review(review("Text match"),"PAN Card")
        updated,changed=attach_first_review(prior,before,after,"2026-12-27T00:00:00+05:30","LangGraph")
        self.assertTrue(changed);self.assertEqual(prior,original)
        self.assertEqual(updated["manifest"],original["manifest"])
        newer,changed=attach_first_review(updated,before,before,"later","Individual review")
        self.assertFalse(changed);self.assertEqual(newer,updated)
    def test_old_request_capture(self):
        result,changed=attach_first_review({"grant_id":None},summarize_review(review(),"PAN Card"),
            summarize_review(review("Text match"),"PAN Card"),"now","LangGraph")
        self.assertTrue(changed);self.assertTrue(result["phase16"]["captured_after_upgrade"])
    def test_csv_formula_and_no_values(self):
        doc={"type":"PAN Card","filename":"=fictional.pdf","discrepancy":document_discrepancy(review(),"PAN Card")}
        data=csv_report("DELL-BGV-TEST",[doc]).decode("utf-8-sig")
        self.assertIn("'=fictional.pdf",data)
        self.assertIn("Text differs",data)
        self.assertNotIn("2001-01-01",data)
    def test_uncertain_value_not_match(self):
        d=document_discrepancy(review("Conflicting document values"),"PAN Card")
        self.assertEqual(d["kind"],"Review first")
        self.assertEqual(d["not_comparable"],1)

class InstallerTests(unittest.TestCase):
    def test_route_patch(self):
        s='def f():\n    row.reviewed_at = now()\n    return result\n# PHASE15_INTEGRATION\n'
        updated=integrate("backend/routes/workflow.py",s)
        self.assertIn("capture_replacement_review(db,case_id,doc,result,row.reviewed_at",updated)
        self.assertEqual(integrate("backend/routes/workflow.py",updated),updated)
        ast.parse(updated,feature_version=(3,10))
    def test_missing_anchor(self):
        with self.assertRaises(ValueError):integrate("backend/routes/workflow.py","def changed():pass")

if __name__=="__main__":unittest.main()
