"""Offline regression tests. No genuine identity document, API key or network call is used."""
import ast
import io
import os
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
import pymupdf
from pydantic import ValidationError
from backend.models.candidate_form import CandidateForm
from backend.utils import gemini_original_policy as policy
from backend.utils import visual_document as visual
from backend.utils import review_pipeline as pipeline
from backend.utils.advanced_ocr import Extraction
from test_phase21_2_visual import sdk

CASE = "DELL-BGV-AUTHORIZED-DEMO"
PAID = {
    "AGENT_ALLOW_GEMINI": "true",
    "BGV_LOCAL_AI_ENABLED": "false",
    "BGV_GEMINI_ORIGINAL_APPROVED_PAID": "true",
    "BGV_GEMINI_VISUAL_APPROVED": "true",
    "BGV_GEMINI_ORIGINAL_CASE_IDS": CASE,
    "BGV_GEMINI_ORIGINAL_API_KEY": "mock-original-key",
    "GEMINI_API_KEY": "mock-free-key",
    "GEMINI_MODEL": "mock-model",
}
RAW = {"full_name": "Demo Candidate", "date_of_birth": "2000-08-23",
       "phone": "0000000000", "current_address": "Local reference address",
       "consent": True}
APPROVED = {**RAW, "gemini_original_consent": True, "gemini_visual_consent": True}
EMPTY = Extraction("", "OCR unavailable", [], {"partial": True, "observation": "No readable text"})


def apply(data, extension, form=APPROVED, pilot=True, confirm=True):
    return pipeline.process_review(data, extension, "PAN Card", ["PAN Card"],
                                   form, CASE, use_gemini=True, engine="visual",
                                   pilot=pilot, visual_confirmed=confirm)


class OriginalDocumentTests(unittest.TestCase):
    def test_candidate_model_records_separate_true_values(self):
        saved = CandidateForm.model_validate(APPROVED).model_dump(mode="json")
        self.assertIs(saved["gemini_original_consent"], True)
        self.assertIs(saved["gemini_visual_consent"], True)
        self.assertFalse(CandidateForm.model_validate(RAW).gemini_visual_consent)
        with self.assertRaises(ValidationError):
            CandidateForm.model_validate({**RAW, "gemini_visual_consent": "true"})

    def test_legacy_text_consent_is_not_whole_file_consent(self):
        with patch.dict(os.environ, PAID, clear=True):
            self.assertTrue(policy.visual_configured(CASE))
            self.assertFalse(visual.enabled(CASE, {**RAW, "gemini_original_consent": True}, True))
            self.assertTrue(visual.enabled(CASE, APPROVED, True))
            self.assertTrue(all(policy.visual_requirements(CASE, APPROVED).values()))

    def test_validation_before_candidate_save(self):
        with patch.dict(os.environ, PAID, clear=True):
            policy.validate_visual_consent(CASE, True, True)
            policy.validate_visual_consent(CASE, False, False)
            for cid, text_consent in [(CASE, False), ("OTHER", True)]:
                with self.assertRaises(ValueError):
                    policy.validate_visual_consent(cid, text_consent, True)
            with patch.dict(os.environ, {"BGV_GEMINI_VISUAL_APPROVED": "false"}):
                with self.assertRaises(ValueError):
                    policy.validate_visual_consent(CASE, True, True)

    def test_every_configuration_gate_is_fail_closed(self):
        for key, value in [
            ("AGENT_ALLOW_GEMINI", "false"), ("BGV_LOCAL_AI_ENABLED", "true"),
            ("BGV_GEMINI_VISUAL_APPROVED", "false"),
            ("BGV_GEMINI_ORIGINAL_APPROVED_PAID", "false"),
            ("BGV_GEMINI_ORIGINAL_CASE_IDS", ""), ("BGV_GEMINI_ORIGINAL_API_KEY", ""),
            ("GEMINI_MODEL", ""),
        ]:
            with self.subTest(key=key), patch.dict(os.environ, {**PAID, key: value}, clear=True):
                self.assertFalse(visual.enabled(CASE, APPROVED, True))
                with patch.object(visual, "analyze_visual") as send:
                    self.assertEqual(visual.apply_visual({"declared_type": "PAN Card"}, b"x",
                                      "png", CASE, APPROVED, True, mode="original", confirmed=True)
                                     ["visual_status"], "blocked")
                    send.assert_not_called()

    def test_actual_mode_accepts_unlisted_file_hash_pdf_and_images_with_empty_ocr(self):
        # Files generated in memory are unrelated to the known sample hashes.
        with pymupdf.open() as doc:
            for _ in range(2):
                doc.new_page().insert_text((50, 50), "Offline regression document")
            pdf = doc.tobytes()
        formats = [(pdf, "pdf", "application/pdf")]
        for fmt, extension, mime in [("PNG", "png", "image/png"), ("JPEG", "jpg", "image/jpeg")]:
            buf = io.BytesIO()
            Image.new("RGB", (800, 500), "white").save(buf, fmt)
            formats.append((buf.getvalue(), extension, mime))
        for data, extension, mime in formats:
            with self.subTest(extension=extension):
                modules, client, genai = sdk()
                with patch.dict(os.environ, PAID, clear=True), patch.dict(__import__("sys").modules, modules), \
                     patch.object(pipeline, "extract_document", return_value=EMPTY):
                    saved = CandidateForm.model_validate(APPROVED).model_dump(mode="json")
                    self.assertIsNone(visual.visual_permission(CASE, saved, data, "original", True))
                    result = apply(data, extension, saved)
                    self.assertEqual(result["visual_status"], "succeeded")
                    self.assertEqual(result["gemini_mode"], "authorized original multimodal")
                    self.assertEqual(client.models.generate_content.call_args.kwargs["contents"][0],
                                     {"data": data, "mime_type": mime})
                    self.assertEqual(genai.Client.call_args.kwargs["api_key"], "mock-original-key")

    def test_free_key_never_used_for_original_even_if_visual_consent(self):
        with patch.dict(os.environ, {"AGENT_ALLOW_GEMINI": "true",
                 "GEMINI_API_KEY": "mock-free-key", "GEMINI_MODEL": "mock-model"}, clear=True):
            self.assertFalse(visual.enabled(CASE, APPROVED, True))
            self.assertTrue(policy.original_case(CASE, APPROVED))
            self.assertFalse(visual.synthetic_ready(CASE, APPROVED))

    def test_prior_original_case_does_not_become_synthetic_on_revocation(self):
        with patch.dict(os.environ, {}, clear=True):
            form = {"original_document_pilot": True, "gemini_visual_consent": False}
            self.assertTrue(policy.original_case(CASE, form))
            self.assertFalse(visual.enabled(CASE, form, True))
            self.assertFalse(visual.synthetic_ready(CASE, form))

    def test_candidate_and_staff_wiring_is_present(self):
        root = Path(__file__).resolve().parents[1]
        paths = ["backend/models/candidate_form.py", "backend/routes/candidate.py",
                 "backend/utils/gemini_original_policy.py", "backend/utils/visual_document.py",
                 "frontend/candidate_app.py", "backend/routes/review.py", "frontend/review_app.py",
                 "frontend/visual_panel.py"]
        for path in paths:
            ast.parse((root/path).read_text(encoding="utf-8"), feature_version=(3, 10))
        candidate = (root/paths[1]).read_text()
        self.assertIn("ensure_editable(db, case.case_id)", candidate)
        self.assertIn("original_ai.validate_visual_consent", candidate)
        self.assertLess(candidate.index("original_ai.validate_visual_consent"), candidate.index("values = save_company_data"))
        self.assertIn('"gemini_visual_available": original_ai.visual_configured', candidate)
        self.assertIn('"gemini_visual_consent": visual_consent', (root/paths[4]).read_text())
        self.assertIn('"visual_requirements":original_ai.visual_requirements', (root/paths[5]).read_text())


if __name__ == "__main__":
    unittest.main()
