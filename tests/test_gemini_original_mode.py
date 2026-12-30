import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from backend.utils import gemini_original_policy as policy
from backend.utils.document_review import analyze_document
from backend.utils.field_comparison import compare_review

CASE="DELL-BGV-EXAMPLE"
FLAGS={"BGV_GEMINI_ORIGINAL_CASE_IDS":CASE,"BGV_GEMINI_ORIGINAL_APPROVED_PAID":"true","AGENT_ALLOW_GEMINI":"true","BGV_LOCAL_AI_ENABLED":"false","BGV_GEMINI_ORIGINAL_API_KEY":"mock-paid-key","GEMINI_MODEL":"mock-model","GEMINI_API_KEY":"mock-free-key"}
TEXT="Income Tax Department\nPermanent Account Number\nName\nAlex Example\nDate of Birth\n15/03/2000"
FORM={"full_name":"Alex Example","date_of_birth":"2000-03-15","gemini_original_consent":True,"original_document_pilot":True}
def analyze(text=TEXT,form=FORM,cid=CASE,requested=True):
    return analyze_document(text,"PDF text",[],"PAN Card",["PAN Card"],form,requested,case_id=cid)

class OriginalGeminiTests(unittest.TestCase):
    def test_default_is_safe(self):
        with patch.dict(os.environ,{},clear=True),patch("backend.utils.document_review.gemini_suggestion") as g:
            r=analyze()
            g.assert_not_called()
            self.assertEqual(r["provider"],"Local rules")
    def test_no_paid_confirmation(self):
        with patch.dict(os.environ,{**FLAGS,"BGV_GEMINI_ORIGINAL_APPROVED_PAID":"false"},clear=True),patch("backend.utils.document_review.gemini_suggestion") as g:
            analyze();g.assert_not_called()
    def test_no_separate_approved_key(self):
        with patch.dict(os.environ,{**FLAGS,"BGV_GEMINI_ORIGINAL_API_KEY":""},clear=True),patch("backend.utils.document_review.gemini_suggestion") as g:
            analyze();g.assert_not_called()
    def test_sdk_uses_approved_key_and_minimized_text(self):
        import sys,types,json
        from unittest.mock import Mock
        response={"document_type":"PAN Card","classification_evidence":"Permanent Account Number","field_evidence":[{"field":"full_name","value":"Alex Example","quote":"Name\nAlex Example"}]}
        client=Mock();client.models.generate_content.return_value=SimpleNamespace(text=json.dumps(response))
        google=types.ModuleType("google");genai=types.ModuleType("google.genai")
        genai.Client=Mock(return_value=client);google.genai=genai
        with patch.dict(os.environ,FLAGS,clear=True),patch.dict(sys.modules,{"google":google,"google.genai":genai}):
            r=analyze(TEXT+"\nPAN: ABCDE0000F",form={**FORM,"current_address":"REFERENCE ONLY SECRET"})
        genai.Client.assert_called_once_with(api_key="mock-paid-key",vertexai=False)
        prompt=client.models.generate_content.call_args.kwargs["contents"]
        self.assertNotIn("ABCDE0000F",prompt)
        self.assertNotIn("REFERENCE ONLY SECRET",prompt)
        self.assertIn("Alex Example",prompt)
        self.assertEqual(r["gemini_mode"],"authorized original text")
        client.close.assert_called_once()
    def test_no_consent(self):
        with patch.dict(os.environ,FLAGS,clear=True),patch("backend.utils.document_review.gemini_suggestion") as g:
            analyze(form={"full_name":"Alex Example","original_document_pilot":True});g.assert_not_called()
    def test_approved_original_without_markers(self):
        with patch.dict(os.environ,FLAGS,clear=True),patch("backend.utils.document_review.gemini_suggestion",return_value=("PAN Card",{})) as g:
            r=analyze()
            self.assertEqual(r["gemini_mode"],"authorized original text")
            self.assertEqual(r["provider"],"Gemini + local comparison")
            g.assert_called_once()
            self.assertTrue(g.call_args.kwargs["ordinary"])
    def test_global_off(self):
        with patch.dict(os.environ,{**FLAGS,"AGENT_ALLOW_GEMINI":"false"},clear=True),patch("backend.utils.document_review.gemini_suggestion") as g:
            analyze();g.assert_not_called()
    def test_no_unrequested_transmission(self):
        with patch.dict(os.environ,FLAGS,clear=True),patch("backend.utils.document_review.gemini_suggestion") as g:
            analyze(requested=False);g.assert_not_called()
    def test_unlisted_case_blocks_cloud(self):
        with patch.dict(os.environ,FLAGS,clear=True),patch("backend.utils.document_review.gemini_suggestion") as g:
            analyze(cid="DELL-BGV-OTHER");g.assert_not_called()
    def test_no_wildcard_approval(self):
        with patch.dict(os.environ,{**FLAGS,"BGV_GEMINI_ORIGINAL_CASE_IDS":"*"},clear=True):
            self.assertFalse(policy.approved(CASE,FORM))
    def test_tentative_original_fields(self):
        text="PAN Card\nAlex Example\nDOB: 15/03/2000"
        with patch.dict(os.environ,FLAGS,clear=True),patch("backend.utils.document_review.gemini_suggestion",return_value=("PAN Card",{"_original_gemini_evidence":{"full_name":["Alex Example","Invented"]}})):
            r=analyze(text)
            r=compare_review(r,SimpleNamespace(text=text,quality={"partial":False,"observation":"Native text available / inspect"}),FORM)
            row=next(x for x in r["comparisons"] if x["field"]=="full_name")
            self.assertEqual(row["document_value"],"Alex Example")
            self.assertEqual(row["status"],"Extraction needs review")
            self.assertNotIn("_original_gemini_evidence",r)
    def test_category_hint_not_clearance(self):
        with patch.dict(os.environ,FLAGS,clear=True),patch("backend.utils.document_review.gemini_suggestion",return_value=("PAN Card",{})):
            r=analyze("Unclear visible text")
            self.assertEqual(r["gemini_category_hint"],"PAN Card")
            self.assertEqual(r["suggested_type"],"Unknown")
    def test_minimizes_common_identifiers(self):
        source="Name: Alex Example\nPAN: ABCDE0000F\n1234 0000 5678\n987654321000\nEmail: x@example.invalid\nDate of Birth: 15/03/2000"
        safe=policy.minimize(source)
        for bad in ["ABCDE0000F","1234 0000 5678","987654321000","x@example.invalid"]:
            self.assertNotIn(bad,safe)
        self.assertIn("15/03/2000",safe)
    def test_failed_provider_fallback(self):
        with patch.dict(os.environ,FLAGS,clear=True),patch("backend.utils.document_review.gemini_suggestion",side_effect=RuntimeError("private secret")):
            r=analyze()
            self.assertEqual(r["provider"],"Local rules")
            self.assertNotIn("private secret",str(r))
    def test_limit(self):
        with patch.dict(os.environ,{**FLAGS,"BGV_GEMINI_ORIGINAL_MAX_DOCUMENTS":"30"},clear=True):
            self.assertEqual(policy.limit(CASE,FORM),20)
            self.assertEqual(policy.limit("OTHER",FORM),3)
    def test_pilot_flag_persists(self):
        with patch.dict(os.environ,{},clear=True):
            self.assertTrue(policy.original_case(CASE,{"original_document_pilot":True}))
            self.assertFalse(policy.approved(CASE,{"original_document_pilot":True}))
if __name__=="__main__":unittest.main()
