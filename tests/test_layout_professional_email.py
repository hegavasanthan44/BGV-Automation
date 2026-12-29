import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch
from backend.utils.advanced_ocr import extract_document, add_diagnostics
from backend.utils.document_review import analyze_document
from backend.utils.field_comparison import compare_review, extract_document_fields
from backend.utils.category_classification import catalog_type
from backend.utils.upload_policy import preflight
from backend.utils.email_content import compose, build_raw_email, email_key
from backend.utils.professional_email import vendor_message, correction_message, completion_message, handoff_draft
from backend.utils import local_document_ai

FORM={"full_name":"Alex Sample","date_of_birth":"2000-03-15","company_data":{
    "schema_id":"dell-v1","education":{"institution":"Example University","qualification":"BSc","graduation_year":2022}}}
QUALITY={"partial":False,"observation":"Native text available / inspect"}
CATEGORIES=["Aadhaar Card","PAN Card","Bachelor's Qualification Certificate"]
PAN="INCOME TAX DEPARTMENT\nGOVT. OF INDIA\nPermanent Account Number\nName\nAlex Sample\nFather's Name\nMorgan Sample\nDate of Birth\n15/03/2000"
A="Government of India\nUnique Identification Authority of India\nAlex Sample\nDOB 15/03/2000"

def review(text,category,quality=QUALITY):
    ex=SimpleNamespace(text=text,quality=quality)
    r=analyze_document(text,"PDF text",[],category,CATEGORIES,FORM)
    return compare_review(r,ex,FORM)

def field(result,key):
    return next(x for x in result["comparisons"] if x["field"]==key)

class LayoutTests(unittest.TestCase):
    def test_pan_layout(self):
        r=review(PAN,"PAN Card")
        self.assertEqual(r["type_observation"],"Same label")
        self.assertEqual(field(r,"full_name")["document_value"],"Alex Sample")
        self.assertEqual(field(r,"full_name")["status"],"Text match")
        self.assertEqual(field(r,"date_of_birth")["status"],"Text match")
    def test_wrong_name(self):
        r=review(PAN.replace("Alex Sample","Jamie Example"),"PAN Card")
        self.assertEqual(field(r,"full_name")["status"],"Text differs")
    def test_parent_not_holder(self):
        self.assertNotIn("full_name",extract_document_fields("Name of father Morgan Sample\nFather's Name: Morgan Sample"))
    def test_aadhaar_unlabelled_name(self):
        r=review(A,"Aadhaar Card")
        self.assertEqual(r["suggested_type"],"Aadhaar Card")
        self.assertEqual(field(r,"full_name")["document_value"],"Alex Sample")
        self.assertEqual(field(r,"full_name")["status"],"Extraction needs review")
        self.assertEqual(field(r,"date_of_birth")["status"],"Text match")
    def test_partial_keeps_value(self):
        r=review(PAN,"PAN Card",{"partial":True,"observation":"Partial extraction / inspect"})
        self.assertEqual(field(r,"full_name")["document_value"],"Alex Sample")
        self.assertEqual(field(r,"full_name")["status"],"Extraction needs review")
    def test_scanned_pdf_and_png(self):
        import io
        from PIL import Image, ImageDraw, ImageFont
        from backend.utils.advanced_ocr import tesseract_executable
        import fitz
        if not tesseract_executable(): self.skipTest("Tesseract not installed")
        # Deliberately ordinary text on a plain synthetic sheet, not an official ID replica.
        try: font=ImageFont.truetype("DejaVuSans.ttf",42)
        except OSError: self.skipTest("Large fixture font unavailable")
        image=Image.new("RGB",(1400,700),"white")
        ImageDraw.Draw(image).multiline_text((45,35),PAN,font=font,fill="black",spacing=15)
        buffer=io.BytesIO();image.save(buffer,format="PNG");data=buffer.getvalue()
        with fitz.open() as pdf:
            page=pdf.new_page(width=700,height=350)
            page.insert_image(page.rect,stream=data)
            scanned=pdf.tobytes()
        for extension,content in ((".png",data),(".pdf",scanned)):
            with self.subTest(extension=extension):
                ex=extract_document(content,extension)
                self.assertIn("Tesseract OCR",ex.method)
                r=analyze_document(ex.text,ex.method,ex.notes,"PAN Card",CATEGORIES,FORM)
                r=compare_review(add_diagnostics(r,ex),ex,FORM)
                self.assertEqual(r["suggested_type"],"PAN Card")
                self.assertEqual(field(r,"full_name")["document_value"],"Alex Sample")

    def test_actual_pdf(self):
        import fitz
        with fitz.open() as pdf:
            page=pdf.new_page()
            page.insert_text((40,40),PAN)
            ex=extract_document(pdf.tobytes(),".pdf")
        r=analyze_document(ex.text,ex.method,ex.notes,"PAN Card",CATEGORIES,FORM)
        r=compare_review(add_diagnostics(r,ex),ex,FORM)
        self.assertEqual(field(r,"full_name")["status"],"Text match")
    def test_education_prose(self):
        r=review("Example University\nDegree Certificate\nThis is to certify that Alex Sample has completed\nBachelor of Science\nYear of Passing 2022","Bachelor's Qualification Certificate")
        self.assertEqual(r["suggested_type"],"Bachelor's Qualification Certificate")
        self.assertEqual(field(r,"full_name")["document_value"],"Alex Sample")
        self.assertEqual(field(r,"institution")["document_value"],"Example University")
        self.assertEqual(field(r,"qualification")["document_value"],"Bachelor of Science")
    def test_school_wrong_category(self):
        result=preflight("PAN Card","PAN.pdf","Secondary School Leaving Certificate\nStudent Name: Alex Sample",QUALITY,CATEGORIES)
        self.assertEqual(result["outcome"],"Mismatch")
    def test_unknown_not_from_filename(self):
        self.assertEqual(catalog_type("Unrelated letter",CATEGORIES),"Unknown")
    def test_ambiguous_categories(self):
        self.assertEqual(catalog_type("PAN Card\nAadhaar Card",CATEGORIES),"Unknown")
    def test_local_opt_in(self):
        with patch.dict("os.environ",{"BGV_LOCAL_AI_ENABLED":"true","BGV_LOCAL_AI_OFFLINE_CONFIRMED":"false"}),patch.object(local_document_ai,"_post") as call:
            self.assertEqual(local_document_ai.suggest(PAN,["full_name"]),{})
            call.assert_not_called()
    def test_local_result_is_tentative(self):
        with patch.dict("os.environ",{"BGV_LOCAL_AI_ENABLED":"true","BGV_LOCAL_AI_OFFLINE_CONFIRMED":"true"}),patch.object(local_document_ai,"_post",return_value={"done":True,"response":'{"fields":[{"field":"full_name","value":"Alex Sample","quote":"Alex Sample"}]}'}) as call:
            r=review("PAN Card\nAlex Sample","PAN Card")
            self.assertEqual(field(r,"full_name")["document_value"],"Alex Sample")
            self.assertEqual(field(r,"full_name")["status"],"Extraction needs review")
            self.assertEqual(call.call_args.args[0],"/api/generate")
            self.assertNotIn(FORM["date_of_birth"],str(call.call_args))
    def test_local_rejects_hallucination(self):
        self.assertEqual(local_document_ai.validate_suggestions(PAN,[{"field":"full_name","value":"Invented Name","quote":"Alex Sample"}],["full_name"]),{})
    def test_local_mode_blocks_external(self):
        with patch.dict("os.environ",{"BGV_LOCAL_AI_ENABLED":"true"}),patch("backend.utils.document_review.gemini_suggestion") as call:
            analyze_document("SYNTHETIC TEST DOCUMENT\nPAN Card\nNo real personal information. Not official.","PDF text",[],"PAN Card",CATEGORIES,FORM,True)
            call.assert_not_called()

class EmailTests(unittest.TestCase):
    def test_professional_events(self):
        link="http://127.0.0.1:8502/?token="+"X"*43
        with patch.dict("os.environ",{"BGV_EMAIL_STYLE":"professional","BGV_MAIL_ORGANIZATION":"Example Operations","BGV_MAIL_SUPPORT_EMAIL":"support@example.invalid"}):
            subject,body=compose("invitation","DELL-BGV-demo","Standard",CATEGORIES,[],link,name="Alex Sample",expiry=datetime(2027,1,3,tzinfo=timezone.utc))
            self.assertNotIn("[BGV TEST]",subject)
            self.assertIn("Dear Alex Sample",body)
            self.assertIn("1. Aadhaar Card",body)
            self.assertIn("03 Jan 2027",body)
            self.assertIn("Example Operations",body)
            self.assertIn("support@example.invalid",body)
            self.assertIn(link,body)
            self.assertNotIn("14 days",body)
            self.assertNotIn("one-time code",body)
            _,reminder=compose("missing_reminder","DELL-BGV-demo","Standard",CATEGORIES,["PAN Card"],link)
            self.assertIn("1. PAN Card",reminder)
            self.assertNotIn("Aadhaar Card",reminder)
            _,notice=compose("review_notice","DELL-BGV-demo","Standard",[],[],review={"analyzed_documents":3,"total_documents":3,"difference_count":1,"missing_mandatory":[]})
            self.assertIn("Documents analyzed: 3/3",notice)
            self.assertNotIn("token=",notice)
            messages=[vendor_message("DELL-BGV-demo","vendor_invitation",link),vendor_message("DELL-BGV-demo","signed_report_request",link),correction_message("DELL-BGV-demo",False,link),correction_message("DELL-BGV-demo",True,link),completion_message("DELL-BGV-demo")]
            for s,b in messages:
                self.assertNotIn("[BGV TEST]",s)
                self.assertIn("Regards,",b)
    def test_legacy_default_and_duplicate_key(self):
        with patch.dict("os.environ",{"BGV_EMAIL_STYLE":""}):
            subject,_=compose("invitation","D","Full",["PAN Card"],[],link="private")
            self.assertIn("[BGV TEST]",subject)
            before=email_key("D","invitation","a@example.invalid","token")
        with patch.dict("os.environ",{"BGV_EMAIL_STYLE":"professional"}):
            self.assertEqual(before,email_key("D","invitation","a@example.invalid","token"))

if __name__=="__main__":
    unittest.main()
