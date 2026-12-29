import unittest
from pathlib import Path
import sys
from datetime import datetime, timezone
from backend.utils.ai_review_colours import document_first_look, checklist_rows, colour_counts
from backend.utils.case_workspace_policy import document_view

def good(**changes):
    row={"document_id":"doc","category":"PAN Card","filename":"PAN.pdf","has_review":True,
         "quality":"Text available / inspect","review_version":"15.0",
         "category_observation":"Match — category only","matches":2,"differences":0,
         "not_comparable":0,"fields":[{"observation":"Text match","form":"Fictional Name","document":"Fictional Name"},
                                       {"observation":"Text match","form":"2000-01-01","document":"2000-01-01"}],
         "upload_check":"Category match","vendor_state":"Not assigned"}
    row.update(changes)
    return row

class ReviewColourTests(unittest.TestCase):
    def assert_colour(self, colour, row, current=True):
        self.assertEqual(document_first_look(row,current)[0],colour)

    def test_complete_current_comparisons(self):
        self.assert_colour("GREEN",good())

    def test_field_difference_is_red(self):
        self.assert_colour("RED",good(matches=1,differences=1))

    def test_content_category_mismatch_is_red(self):
        self.assert_colour("RED",good(category_observation="Mismatch"))

    def test_category_unknown_is_orange(self):
        self.assert_colour("ORANGE",good(category_observation="Unknown — manual inspection required"))

    def test_pending_analysis_is_orange(self):
        self.assert_colour("ORANGE",good(has_review=False))

    def test_stale_review_is_orange_even_if_old_difference(self):
        self.assert_colour("ORANGE",good(differences=1),False)

    def test_uncertain_ocr_is_orange_even_with_mismatch(self):
        self.assert_colour("ORANGE",good(quality="Extraction needs review",category_observation="Mismatch"))

    def test_legacy_is_orange(self):
        self.assert_colour("ORANGE",good(review_version="legacy"))

    def test_missing_or_unclear_field_is_orange(self):
        self.assert_colour("ORANGE",good(not_comparable=1))

    def test_zero_differences_not_positive_evidence(self):
        self.assert_colour("ORANGE",good(matches=0,fields=[]))

    def test_blank_value_not_green(self):
        self.assert_colour("ORANGE",good(matches=1,fields=[{"observation":"Text match","form":"","document":""}]))

    def test_filename_warning_not_green(self):
        self.assert_colour("ORANGE",good(upload_check="Filename warning"))

    def test_vendor_approval_does_not_change_ai(self):
        self.assert_colour("RED",good(differences=1,vendor_state="Passed"))
        self.assert_colour("GREEN",good(vendor_state="Failed"))

    def test_missing_optional_and_conditional(self):
        rows=checklist_rows({"mandatory":["PAN Card"],"optional":["Passport"],"conditional":["Bank Statement"]},[],False)
        self.assertEqual([r["ai_review"] for r in rows],["ORANGE","ORANGE","—"])
        self.assertEqual(rows[0]["status"],"Missing")
        self.assertEqual(rows[1]["status"],"Check applicability")
        self.assertEqual(colour_counts(rows),{"GREEN":0,"ORANGE":2,"RED":0,"—":1})

    def test_rejected_attempt_stays_missing(self):
        rows=checklist_rows({"mandatory":["PAN Card"]},[],False,False,
                            [{"expected":"PAN Card","outcome":"Mismatch"}])
        self.assertEqual(rows[0]["ai_review"],"ORANGE")
        self.assertIn("Last upload rejected",rows[0]["reason"])
        self.assertEqual(rows[0]["file"],"—")

    def test_two_uploads_do_not_hide_difference(self):
        rows=checklist_rows({"mandatory":["PAN Card"]},[good(),good(document_id="doc2",differences=1)],True)
        self.assertEqual([r["ai_review"] for r in rows],["GREEN","RED"])

    def test_historical_vendor_entry(self):
        rows=checklist_rows({"mandatory":["PAN Card"]},[good(vendor_state="Passed")],True,False)
        self.assertEqual(rows[0]["vendor_result"],"Passed (historical)")

    def test_saved_company_checklist_no_hardcoded_pwc(self):
        rows=checklist_rows({"mandatory":["COI Screenshot","Employment 1 - Offer Letter"]},[good()],True)
        self.assertEqual(rows[0]["checklist_item"],"COI Screenshot")
        self.assertEqual(rows[1]["checklist_item"],"Employment 1 - Offer Letter")
        self.assertEqual(rows[2]["requirement"],"Outside current checklist")
        self.assertEqual(rows[2]["ai_review"],"ORANGE")

    def test_actual_document_view_to_green(self):
        now=datetime.now(timezone.utc)
        result={"provider":"Local rules","suggested_type":"PAN Card","type_observation":"Same label",
                "field_comparison_version":"15.0","extraction_quality":{"observation":"Native text available","partial":False},
                "comparisons":[{"field":"full_name","status":"Text match","form_value":"Fictional Name","document_value":"Fictional Name"},
                               {"field":"date_of_birth","status":"Text match","form_value":"2000-01-01","document_value":"2000-01-01"}]}
        view=document_view({"document_id":"d","document_type":"PAN Card","filename":"PAN.pdf","uploaded_at":now},
                           {"result":result,"reviewed_at":now},None)
        self.assert_colour("GREEN",view)

    def test_html_escapes_untrusted_file_name(self):
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"frontend"))
        try:
            from ai_review_panel import checklist_html
            html=checklist_html(checklist_rows({"mandatory":["PAN Card"]},[good(filename="<script>alert(1)</script>")],True))
            self.assertNotIn("<script>",html)
            self.assertIn("&lt;script&gt;",html)
            self.assertIn("GREEN",html)
        finally:
            sys.path.pop(0)

if __name__=="__main__":
    unittest.main()
