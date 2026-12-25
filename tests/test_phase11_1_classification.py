import unittest
from backend.utils.category_classification import (catalog_type,category_counts,current_review,
    CATEGORY_CLASSIFIER_VERSION,optional_manifest_counts)
from backend.utils.document_review import analyze_document,LABELS
from backend.utils.vendor_handoff import build_manifest,fingerprint

class ClassificationTests(unittest.TestCase):
    def test_out_of_checklist_label_detected(self):
        r=analyze_document("SYNTHETIC TEST DOCUMENT\nForm 16\nNo real personal information. Not official.",
            "PDF text",[],"Letter of Authorization",["Letter of Authorization","PAN Card"],{})
        self.assertEqual(r["suggested_type"],"Form 16")
        self.assertEqual(r["type_observation"],"Different label")
        self.assertTrue(current_review(r))
    def test_unknown_stays_unknown(self):
        r=analyze_document("Fictional vendor response\nNo real personal information. Not official.",
            "PDF text",[],"Aadhaar Card",["Aadhaar Card"],{})
        self.assertEqual(r["suggested_type"],"Unknown")
        self.assertEqual(r["type_observation"],"Unknown")
    def test_category_match(self):
        r=analyze_document("PAN Card","PDF text",[],"PAN Card",["PAN Card"],{})
        self.assertEqual(r["type_observation"],"Same label")
    def test_ambiguous_not_guessed(self):
        self.assertEqual(catalog_type("PAN Card\nAadhaar Card",LABELS),"Unknown")
        self.assertEqual(catalog_type("text PAN Card and Aadhaar Card in same paragraph",LABELS),"Unknown")
    def test_longest_label(self):
        self.assertEqual(catalog_type("Reference: Post-Graduation Certificate",LABELS),"Post-Graduation Certificate")
    def test_counts_for_reported_five(self):
        rows=[
          {"declared_type":"Letter of Authorization","suggested_type":"Form 16","label_differs":True},
          {"declared_type":"Aadhaar Card","suggested_type":"Unknown","label_differs":False},
          *[{"declared_type":x,"suggested_type":x,"label_differs":False} for x in ("PAN Card","BGV Form","UAN Number / PF Service History")]]
        self.assertEqual(category_counts(rows),{"category_match_count":3,"category_mismatch_count":1,
            "category_unknown_count":1,"category_exception_count":2,"field_difference_count":0})
    def test_version_invalidates_old_cache_only_at_run(self):
        self.assertFalse(current_review({"suggested_type":"Unknown"}))
        self.assertTrue(current_review({"category_classifier_version":CATEGORY_CLASSIFIER_VERSION}))
    def test_legacy_manifest_fingerprint_preserved(self):
        report={"total_documents":1,"analyzed_documents":1,"difference_count":0,"inspection_count":1,
                "missing_mandatory":[],"conditional_for_human_review":[]}
        docs=[{"document_id":"d","document_type":"PAN Card","filename":"d.pdf","size_bytes":1,"sha256":"x"}]
        args=("c","Intermittent","Matrix","r",docs,report,["ID Check"])
        original={"case_id":"c","bgv_type":"Intermittent","vendor":"Matrix","workflow_run_id":"r","documents":docs,
              "observations":report,"checks":["ID Check"],"purpose":"Fictional test only; no verification decision."}
        self.assertEqual(fingerprint(build_manifest(*args)),fingerprint(original))
        report_new={**report,"category_unknown_count":1,"category_exception_count":1}
        revised=build_manifest("c","Intermittent","Matrix","r2",docs,report_new,["ID Check"])
        self.assertEqual(revised["observations"]["category_exception_count"],1)
        self.assertEqual(optional_manifest_counts(report),{})

if __name__=="__main__":unittest.main()
