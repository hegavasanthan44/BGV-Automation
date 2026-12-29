import unittest
from datetime import datetime, timedelta, timezone
from backend.utils.upload_policy import preflight
from backend.utils.agent_policy import plan
from backend.utils.advanced_ocr import extract_document
from scripts.make_dummy_documents import pdf_bytes

LABELS=["BGV Form","Aadhaar Card","PAN Card","Letter of Authorization","Bachelor's Qualification Certificate","Employment 1 - Offer Letter"]
NATIVE={"observation":"Native text available / inspect"}

class UploadPolicyTests(unittest.TestCase):
    def check(self,expected,filename,text,quality=NATIVE):
        return preflight(expected,filename,text,quality,LABELS)
    def test_renamed_bad_document(self):
        r=self.check("BGV Form","BGV_Form.pdf","SYNTHETIC TEST DOCUMENT\nAadhaar Card\nName: Example")
        self.assertEqual(r["outcome"],"Mismatch")
        self.assertEqual(r["detected"],"Aadhaar Card")
    def test_wrong_filename_right_content(self):
        r=self.check("PAN Card","Aadhaar_Card.pdf","PAN Card\nName: Example")
        self.assertEqual(r["outcome"],"Filename warning")
    def test_correct_content_generic_filename(self):
        self.assertEqual(self.check("PAN Card","scan.pdf","Permanent Account Number Card\nName: Example")["outcome"],"Category match")
    def test_unreadable(self):
        self.assertEqual(self.check("PAN Card","PAN.pdf","")["outcome"],"Unreadable")
    def test_unknown_not_pass(self):
        self.assertEqual(self.check("PAN Card","PAN_Card.pdf","Random content")["outcome"],"Review required")
    def test_ambiguous(self):
        self.assertEqual(self.check("BGV Form","scan.pdf","Aadhaar Card\nPAN Card")["outcome"],"Review required")
    def test_low_confidence(self):
        self.assertEqual(self.check("BGV Form","scan.png","Aadhaar Card",{"observation":"OCR caution / inspect"})["outcome"],"Review required")
    def test_repeat_slot(self):
        self.assertEqual(self.check("Employment 1 - Offer Letter","Offer_Letter.pdf","Previous Employment Offer Letter")["outcome"],"Category match")
    def test_wrong_school_document(self):
        self.assertEqual(self.check("PAN Card","10th_mark_sheet.jpeg","Secondary School Certificate")["outcome"],"Mismatch")
    def test_pdf_actual_bytes(self):
        e=extract_document(pdf_bytes("Aadhaar Card"),".pdf")
        self.assertEqual(self.check("BGV Form","BGV_Form.pdf",e.text,e.quality)["outcome"],"Mismatch")
    def test_heading_prefix(self):
        self.assertEqual(self.check("Aadhaar Card","scan.pdf","Document type: Aadhaar Card")["outcome"],"Category match")
    def test_generic_degree_needs_review(self):
        self.assertEqual(self.check("Bachelor's Qualification Certificate","scan.pdf","Graduation Certificate")["outcome"],"Review required")

class AutomationPolicyTests(unittest.TestCase):
    def state(self,**kwargs):
        t=datetime.now(timezone.utc)
        return {"enabled":True,"handed_off":False,"submitted":False,"current_run":None,
            "workflow_context":["submission"],"vendor_current":False,"email_allowed":True,"managed_link_valid":True,
            "invitation_key":"invite","review_key":"review","reminder_key":"missing","invitation_sent_at":t-timedelta(seconds=61),
            "last_reminder_at":None,"missing":["PAN Card"],"reminder_minutes":1,"now":t,"reminder_limit":3,"reminder_count":0,**kwargs}
    def test_automatic_invite(self):
        self.assertIn(("invitation","invite"),plan(self.state(invitation_sent_at=None)))
    def test_one_minute(self):
        self.assertIn(("missing_reminder","missing"),plan(self.state()))
    def test_cap(self):
        self.assertNotIn(("missing_reminder","missing"),plan(self.state(reminder_count=3)))
    def test_submission(self):
        self.assertEqual(plan(self.state(submitted=True)),[("workflow",["submission"])])
    def test_review_and_vendor(self):
        self.assertEqual(plan(self.state(submitted=True,current_run="run")),[("review_notice","review"),("vendor_prepare","run")])
    def test_no_auth_email(self):
        self.assertEqual(plan(self.state(email_allowed=False)),[])
        self.assertEqual(plan(self.state(email_allowed=False,submitted=True)),[("workflow",["submission"])])
    def test_pause(self):
        self.assertEqual(plan(self.state(enabled=False)),[])

if __name__=="__main__":unittest.main()
