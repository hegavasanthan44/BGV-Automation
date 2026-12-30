"""Offline tests of deployment-wide scope, not live candidate processing."""
import ast
import io
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from backend.models.candidate_form import CandidateForm
from backend.utils import gemini_original_policy as policy
from backend.utils import visual_document as visual
from backend.utils import review_pipeline as pipeline
from backend.utils.advanced_ocr import Extraction
from test_phase21_2_visual import sdk

CASE_IDS = ("PWC-BGV-DEMO", "ADOBE-BGV-DEMO", "DELL-BGV-DEMO")
ENV = {"AGENT_ALLOW_GEMINI": "true",
       "BGV_LOCAL_AI_ENABLED": "false",
       "BGV_GEMINI_ORIGINAL_APPROVED_PAID": "true",
       "BGV_GEMINI_VISUAL_APPROVED": "true",
       "BGV_GEMINI_ORIGINAL_API_KEY": "mock-paid-key",
       "GEMINI_API_KEY": "mock-free-key",
       "GEMINI_MODEL": "mock-model",
       "BGV_GEMINI_ORIGINAL_ALL_CASES": "true"}
FORM = {"full_name": "Example Person", "date_of_birth": "2000-08-23",
        "phone": "0000000000", "current_address": "Offline reference address", "consent": True,
        "gemini_original_consent": True, "gemini_visual_consent": True}
EMPTY = Extraction("", "OCR unavailable", [], {"partial": True, "observation": "No readable text"})

class AllCasesTests(unittest.TestCase):
    def test_scope_all_companies_without_case_ids(self):
        with patch.dict(os.environ, ENV, clear=True):
            for cid in CASE_IDS:
                self.assertFalse(policy.listed(cid))
                self.assertTrue(policy.in_scope(cid))
                self.assertTrue(policy.configured(cid))
                self.assertTrue(policy.visual_configured(cid))
                self.assertTrue(policy.original_case(cid, {}))
                self.assertTrue(policy.visual_requirements(cid, FORM)["case_authorized"])
                self.assertTrue(visual.enabled(cid, FORM, True))

    def test_default_scope_retains_explicit_allowlist(self):
        settings = {k: v for k, v in ENV.items() if k != "BGV_GEMINI_ORIGINAL_ALL_CASES"}
        with patch.dict(os.environ, {**settings, "BGV_GEMINI_ORIGINAL_CASE_IDS": CASE_IDS[0]}, clear=True):
            self.assertTrue(visual.enabled(CASE_IDS[0], FORM, True))
            self.assertFalse(visual.enabled(CASE_IDS[1], FORM, True))
            self.assertFalse(policy.in_scope(CASE_IDS[2]))
            with patch.dict(os.environ, {"BGV_GEMINI_ORIGINAL_CASE_IDS": "*"}):
                self.assertFalse(policy.in_scope(CASE_IDS[0]))

    def test_invalid_case_identifiers_not_authorized(self):
        with patch.dict(os.environ, ENV, clear=True):
            for cid in (None, "", "*", "/", "../x", "x"*51, 123):
                self.assertFalse(policy.in_scope(cid))
                self.assertFalse(policy.configured(cid))

    def test_no_consent_and_text_only_consent_block_original(self):
        with patch.dict(os.environ, ENV, clear=True):
            for cid in CASE_IDS:
                for form in ({}, {"gemini_original_consent": True}, {"gemini_visual_consent": True}):
                    self.assertFalse(visual.enabled(cid, form, True))
                    self.assertFalse(visual.synthetic_ready(cid, form))
                    with patch.object(visual, "analyze_visual") as transmit:
                        result = visual.apply_visual({"declared_type": "PAN Card"}, b"no bytes sent",
                                                    "png", cid, form, True, mode="original", confirmed=True)
                        self.assertEqual(result["visual_status"], "blocked")
                        transmit.assert_not_called()

    def test_other_cloud_gates_still_mandatory(self):
        for key, value in (
            ("AGENT_ALLOW_GEMINI", "false"), ("BGV_LOCAL_AI_ENABLED", "true"),
            ("BGV_GEMINI_ORIGINAL_APPROVED_PAID", "false"), ("BGV_GEMINI_VISUAL_APPROVED", "false"),
            ("BGV_GEMINI_ORIGINAL_API_KEY", ""), ("GEMINI_MODEL", ""),
        ):
            with self.subTest(key=key), patch.dict(os.environ, {**ENV, key: value}, clear=True):
                self.assertFalse(visual.enabled(CASE_IDS[0], FORM, True))
                self.assertFalse(visual.synthetic_ready(CASE_IDS[0], FORM))

    def test_unlisted_file_original_mode_uses_only_paid_key(self):
        buffer = io.BytesIO()
        Image.new("RGB", (800, 500), "white").save(buffer, "PNG")
        content = buffer.getvalue()
        saved = CandidateForm.model_validate(FORM).model_dump(mode="json")
        for cid in CASE_IDS:
            modules, client, genai = sdk()
            with patch.dict(os.environ, ENV, clear=True), patch.dict(sys.modules, modules), \
                 patch.object(pipeline, "extract_document", return_value=EMPTY):
                result = pipeline.process_review(content, "png", "PAN Card", ["PAN Card"], saved, cid,
                                                 use_gemini=True, engine="visual", pilot=True,
                                                 visual_confirmed=True)
                self.assertEqual(result["visual_status"], "succeeded")
                self.assertEqual(genai.Client.call_args.kwargs["api_key"], "mock-paid-key")
                self.assertEqual(client.models.generate_content.call_args.kwargs["contents"][0]["data"], content)

    def test_staff_confirmation_still_required(self):
        with patch.dict(os.environ, ENV, clear=True), patch.object(visual, "analyze_visual") as transmit:
            result = visual.apply_visual({"declared_type": "PAN Card"}, b"x", "png", CASE_IDS[0],
                                         FORM, True, mode="original", confirmed=False)
            self.assertEqual(result["visual_status"], "blocked")
            transmit.assert_not_called()

    def test_scope_revocation_preserves_original_status(self):
        saved = {**FORM, "original_document_pilot": True}
        with patch.dict(os.environ, {**ENV, "BGV_GEMINI_ORIGINAL_ALL_CASES": "false"}, clear=True):
            self.assertFalse(visual.enabled(CASE_IDS[0], saved, True))
            self.assertTrue(policy.original_case(CASE_IDS[0], saved))
            self.assertFalse(visual.synthetic_ready(CASE_IDS[0], saved))

    def test_candidate_routes_save_scope_and_guard_upload(self):
        root = Path(__file__).resolve().parents[1]
        route = (root/"backend/routes/candidate.py").read_text(encoding="utf-8")
        ast.parse(route, feature_version=(3, 10))
        self.assertIn("original_ai.in_scope(case.case_id)", route)
        self.assertIn('values["original_document_pilot"]=True', route)
        self.assertIn("original_ai.validate_visual_consent", route)
        self.assertIn("ensure_editable(db, case.case_id)", route)

if __name__ == "__main__":
    unittest.main()
