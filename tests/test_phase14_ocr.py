import ast
import io
import time
import unittest
from unittest.mock import patch
from PIL import Image, ImageOps
import fitz

from backend.utils.advanced_ocr import (extract_document,parse_tsv,merge_text,prepare_image,
    ocr_image,add_diagnostics,observed_fields,evidence_summary,tesseract_executable,
    VERSION,MAX_PAGES,MAX_TEXT)
from scripts.make_phase14_ocr_samples import (text_page,scanned_pdf,mixed_pdf,image_of,image_bytes)
from scripts.install_phase14 import patch as integrate

def fake_good(image,exe,deadline):
    return "PAN Card\nFull Name: OCR Test Candidate\nDate of Birth: 2000-01-01", [93,94,95], "Read"

def fake_error(image,exe,deadline):
    return "", [], "Engine unavailable"

class ExtractionTests(unittest.TestCase):
    def test_native_no_ocr(self):
        with text_page("PAN Card") as doc:
            raw=doc.tobytes()
        def should_not_run(*args):raise AssertionError("Native text needs no OCR")
        result=extract_document(raw,".pdf",ocr_runner=should_not_run)
        self.assertEqual(result.method,"PDF text")
        self.assertEqual(result.quality["observation"],"Native text available / inspect")
        self.assertIsNone(result.quality["ocr_mean_confidence"])
        self.assertEqual(result.quality["version"],VERSION)

    def test_scan(self):
        result=extract_document(scanned_pdf("PAN Card"),".pdf",ocr_runner=fake_good)
        self.assertEqual(result.method,"Tesseract OCR")
        self.assertEqual(result.quality["page_details"][0]["mode"],"Scanned PDF")
        self.assertIn("OCR Test Candidate",result.text)

    def test_mixed(self):
        raw=mixed_pdf()
        with fitz.open(stream=raw,filetype="pdf") as doc:
            self.assertNotIn("OCR Test Candidate",doc[0].get_text())
        def fake(*args):return "Bachelor's Qualification Certificate\nFull Name: OCR Test Candidate", [95,90], "Read"
        result=extract_document(raw,".pdf",ocr_runner=fake)
        self.assertEqual(result.method,"PDF text + Tesseract OCR")
        self.assertIn("SYNTHETIC TEST DOCUMENT",result.text)
        self.assertIn("OCR Test Candidate",result.text)
        self.assertEqual(result.quality["page_details"][0]["mode"],"Mixed PDF")

    def test_mixed_engine_unavailable_preserves_native(self):
        result=extract_document(mixed_pdf(),".pdf",ocr_runner=fake_error)
        self.assertTrue(result.quality["partial"])
        self.assertEqual(result.method,"PDF text")
        self.assertIn("SYNTHETIC TEST DOCUMENT",result.text)
        self.assertEqual(result.quality["observation"],"Partial extraction / inspect")

    def test_image_types(self):
        for ext,fmt in ((".png","PNG"),(".jpg","JPEG"),(".jpeg","JPEG")):
            with self.subTest(ext=ext):
                result=extract_document(image_bytes(image_of("PAN Card"),fmt),ext,ocr_runner=fake_good)
                self.assertEqual(result.method,"Tesseract OCR")
                self.assertEqual(result.quality["page_details"][0]["mode"],"Image OCR")

    def test_blank(self):
        raw=image_bytes(Image.new("RGB",(100,100),"white"))
        result=extract_document(raw,".png",ocr_runner=lambda *a:("",[],"No readable OCR text"))
        self.assertEqual(result.quality["observation"],"No readable text")
        self.assertTrue(result.quality["partial"])

    def test_invalid_pdf(self):
        result=extract_document(b"bad pdf",".pdf")
        self.assertTrue(result.quality["partial"])
        self.assertFalse(result.text)

    def test_low_confidence(self):
        result=extract_document(image_bytes(image_of("PAN Card")),".png",
            ocr_runner=lambda *a:("PAN Card",[45,96],"Read"))
        self.assertEqual(result.quality["observation"],"OCR caution / inspect")
        self.assertEqual(result.quality["low_confidence_words"],1)

    def test_page_limit(self):
        with fitz.open() as doc:
            for i in range(MAX_PAGES+1):
                doc.new_page().insert_text((30,40),"PAGE "+str(i+1))
            raw=doc.tobytes()
        result=extract_document(raw,".pdf",ocr_runner=fake_good)
        self.assertEqual(result.quality["units_processed"],MAX_PAGES)
        self.assertEqual(result.quality["units_total"],MAX_PAGES+1)
        self.assertTrue(result.quality["partial"])
        self.assertNotIn("PAGE 11",result.text)

    def test_text_limit(self):
        result=extract_document(image_bytes(Image.new("L",(100,100))),".png",
            ocr_runner=lambda *a:("X"*(MAX_TEXT+10),[99],"Read"))
        self.assertEqual(len(result.text),MAX_TEXT)
        self.assertTrue(result.quality["partial"])

    def test_input_limit(self):
        self.assertFalse(extract_document(b"a"*(10*1024*1024+1),".pdf").text)

    def test_tsv(self):
        header="level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tconf\ttext\n"
        table=header+"5\t1\t1\t1\t1\t1\t95.5\tPAN\n5\t1\t1\t1\t1\t2\t40\tCard\n5\t1\t1\t1\t2\t1\t-1\tName\n"
        text,scores=parse_tsv(table)
        self.assertEqual(text,"PAN Card\nName")
        self.assertEqual(scores,[95.5,40])

    def test_merge_exact_only(self):
        self.assertEqual(merge_text("PAN Card\nDOB: 2000-01-01","pan  CARD\nDOB: 2000-01-02"),
                         "PAN Card\nDOB: 2000-01-01\nDOB: 2000-01-02")

    def test_transparent_image_white_background(self):
        image=prepare_image(Image.new("RGBA",(30,30),(0,0,0,0)))
        self.assertEqual(image.mode,"L")
        self.assertGreater(image.getpixel((0,0)),240)

    def test_missing_engine_and_timeout_budget(self):
        image=Image.new("L",(30,30))
        self.assertEqual(ocr_image(image,None,time.monotonic()+1)[2],"Engine unavailable")
        self.assertEqual(ocr_image(image,"not-called",time.monotonic()-1)[2],"Time budget exhausted")

    def test_fields_and_conflict(self):
        observed=observed_fields("Degree: BSc\nInstitution: Fictional University\nDOB: 2000-01-01\nDOB: 01/01/2000")
        self.assertEqual(next(x for x in observed if x["field"]=="qualification")["values"],["BSc"])
        self.assertEqual(len(next(x for x in observed if x["field"]=="date_of_birth")["values"]),1)
        extraction=extract_document(image_bytes(Image.new("L",(100,100))),".png",
            ocr_runner=lambda *a:("DOB: 2000-01-01\nDOB: 2000-01-02",[90],"Read"))
        result=add_diagnostics({"comparisons":[{"field":"date_of_birth","document_value":"2000-01-01",
                         "observation":"Same text value"}],"notes":[]},extraction)
        self.assertEqual(result["comparisons"][0]["observation"],"Not comparable")
        self.assertEqual(result["extraction_quality"]["version"],VERSION)
        self.assertNotIn("page_details",evidence_summary(extraction.quality))

    def test_real_ocr_if_available(self):
        exe=tesseract_executable()
        if not exe:self.skipTest("Tesseract not installed")
        result=extract_document(mixed_pdf(),".pdf")
        self.assertEqual(result.method,"PDF text + Tesseract OCR")
        self.assertIn("OCR Test Candidate",result.text)
        self.assertIn("Fictional University",result.text)

class IntegrationTests(unittest.TestCase):
    def test_route_patch(self):
        old="def run(doc):\n    text, method, notes = extract_text(bytes(doc.content), doc.extension)\n    result = analyze_document(text, method, notes, declared, allowed, form)\n    return result\n"
        new=integrate("backend/routes/review.py",old)
        self.assertIn("add_diagnostics(result, extracted)",new)
        self.assertEqual(new,integrate("backend/routes/review.py",new))
        ast.parse(new,feature_version=(3,10))

    def test_preflight_rejects_unexpected_code(self):
        with self.assertRaises(ValueError):integrate("backend/routes/workflow.py","def changed(): pass")

    def test_legacy_wrapper(self):
        from backend.utils.document_review import extract_text
        with text_page("PAN Card") as doc:
            text,method,notes=extract_text(doc.tobytes(),".pdf")
        self.assertIn("PAN Card",text)
        self.assertEqual(method,"PDF text")

if __name__=="__main__":unittest.main()
