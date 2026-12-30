import os, unittest
from unittest.mock import patch
from backend.utils.visual_document import enabled

class PaidEligibility(unittest.TestCase):
    def test_paid_case(self):
        env = dict(AGENT_ALLOW_GEMINI='true', BGV_LOCAL_AI_ENABLED='false', BGV_GEMINI_ORIGINAL_APPROVED_PAID='true', BGV_GEMINI_ORIGINAL_CASE_IDS='CASE', BGV_GEMINI_ORIGINAL_API_KEY='test', GEMINI_MODEL='test', BGV_SYNTHETIC_DOCUMENT_ALLOWLIST='')
        with patch.dict(os.environ, env, clear=True):
            self.assertTrue(enabled('CASE', {'gemini_original_consent':True}, True, b'file'))
            self.assertFalse(enabled('CASE', {}, True, b'file'))
            self.assertFalse(enabled('OTHER', {'gemini_original_consent':True}, True, b'file'))
            self.assertFalse(enabled('CASE', {'gemini_original_consent':True}, False, b'file'))
            with patch.dict(os.environ, {'BGV_GEMINI_ORIGINAL_APPROVED_PAID':'false'}):
                self.assertFalse(enabled('CASE', {'gemini_original_consent':True}, True, b'file'))
