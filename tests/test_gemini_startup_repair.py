"""Gemini contract tests. No provider requests, personal records or database writes."""
import io
import os
import unittest
from unittest.mock import patch
from backend.utils import visual_document as vd
from backend.utils.review_pipeline import process_review, should_reuse
from backend.utils import gemini_original_policy as policy

CASE = 'DELL-BGV-FICTIONAL-REPAIR'
FORM = {'full_name':'Demo Candidate','date_of_birth':'2001-03-20',
        'gemini_original_consent':True,'gemini_visual_consent':True}
ENV = {'BGV_GEMINI_ORIGINAL_ALL_CASES':'true','AGENT_ALLOW_GEMINI':'true',
       'BGV_GEMINI_ORIGINAL_APPROVED_PAID':'true','BGV_GEMINI_VISUAL_APPROVED':'true',
       'BGV_GEMINI_ORIGINAL_API_KEY':'mock-paid-key','GEMINI_API_KEY':'mock-test-key',
       'GEMINI_MODEL':'mock-model','BGV_LOCAL_AI_ENABLED':'false'}

def image():
    from PIL import Image
    buf=io.BytesIO()
    Image.new('RGB',(120,80),'white').save(buf,'PNG')
    return buf.getvalue()

def pdf():
    import pymupdf
    with pymupdf.open() as doc:
        for _ in range(2):
            doc.new_page()
        return doc.tobytes()

def observation():
    return vd.Analysis(document_type='PAN Card',type_confidence='high',
        summary='Fictional fixture',readability='good',
        fields={'name':'Demo Candidate','dob':'20/03/2001'},
        employment_history=[],expected_fields=['name','dob'],missing_fields=[],
        observations=[],risk_indicators=[],page_note=None)

class RepairTests(unittest.TestCase):
    def process(self,data=None,ext='png',form=None,**kw):
        options={'use_gemini':True,'engine':'visual','pilot':True,'visual_confirmed':True}
        options.update(kw)
        return process_review(data if data is not None else image(),ext,'PAN Card',
            ['PAN Card','Aadhaar Card'],FORM if form is None else form,CASE,**options)

    def test_readiness(self):
        with patch.dict(os.environ,ENV,clear=True):
            self.assertTrue(vd.enabled(CASE,FORM,True))
            self.assertFalse(vd.synthetic_ready(CASE,FORM))
            self.assertFalse(vd.enabled(CASE,{**FORM,'gemini_visual_consent':False},True))

    def test_direct_original_bytes_and_comparison(self):
        for raw,ext,mime in [(image(),'png','image/png'),(pdf(),'pdf','application/pdf')]:
            with patch.dict(os.environ,ENV,clear=True),patch.object(vd,'analyze_visual',return_value=observation()) as call:
                result=self.process(raw,ext)
                self.assertEqual(result['provider'],'Gemini multimodal')
                self.assertEqual(result['analysis_status'],'completed')
                self.assertEqual(result['type_observation'],'Same label')
                self.assertEqual(call.call_args.args[:2],(raw,mime))
                self.assertEqual(call.call_args.kwargs['api_key'],'mock-paid-key')
                self.assertEqual(result['comparisons'][0]['document_value'],'Demo Candidate')
                self.assertIn('Normalized comparison',result['comparisons'][0]['reason'])
                self.assertEqual(result['comparisons'][0]['status'],'Text match')
                self.assertIsNone(result['extraction_quality']['ocr_mean_confidence'])

    def test_all_gates(self):
        for flag in ['AGENT_ALLOW_GEMINI','BGV_GEMINI_ORIGINAL_APPROVED_PAID',
                     'BGV_GEMINI_VISUAL_APPROVED','BGV_GEMINI_ORIGINAL_API_KEY','GEMINI_MODEL']:
            with self.subTest(flag=flag),patch.dict(os.environ,{**ENV,flag:''},clear=True),patch.object(vd,'analyze_visual') as call:
                self.assertEqual(self.process()['analysis_status'],'unavailable')
                call.assert_not_called()
        for form in [{**FORM,'gemini_original_consent':False},{**FORM,'gemini_visual_consent':False}]:
            with patch.dict(os.environ,ENV,clear=True),patch.object(vd,'analyze_visual') as call:
                self.assertEqual(self.process(form=form)['analysis_status'],'unavailable')
                call.assert_not_called()

    def test_no_legacy_promotion(self):
        for options in [{'engine':'legacy'},{'engine':'local'},{'visual_confirmed':False},{'pilot':False},{'use_gemini':False}]:
            with patch.dict(os.environ,ENV,clear=True),patch.object(vd,'analyze_visual') as call:
                self.assertEqual(self.process(**options)['analysis_status'],'unavailable')
                call.assert_not_called()

    def test_synthetic_exact_hash(self):
        import hashlib
        raw=image()
        env={**ENV,'BGV_GEMINI_ORIGINAL_ALL_CASES':'false','BGV_SYNTHETIC_DOCUMENT_ALLOWLIST':CASE+':'+hashlib.sha256(raw).hexdigest()}
        with patch.dict(os.environ,env,clear=True),patch.object(vd,'analyze_visual',return_value=observation()) as call:
            self.assertEqual(self.process(raw,form={},pilot=False)['analysis_status'],'completed')
            self.assertEqual(call.call_count,1)
            self.assertEqual(self.process(pdf(),'pdf',form={},pilot=False)['analysis_status'],'unavailable')
            self.assertEqual(call.call_count,1)

    def test_bad_file_and_provider_failure(self):
        with patch.dict(os.environ,ENV,clear=True),patch.object(vd,'analyze_visual',side_effect=RuntimeError('sensitive internal detail')) as call:
            self.assertEqual(self.process(b'bad')['analysis_status'],'unavailable')
            call.assert_not_called()
            out=self.process()
            self.assertEqual(out['analysis_status'],'unavailable')
            self.assertNotIn('sensitive internal detail',str(out))
            self.assertNotIn('multimodal_analysis',out)

    def test_category_mismatch(self):
        obs=observation()
        obs.document_type='Aadhaar Card'
        with patch.dict(os.environ,ENV,clear=True),patch.object(vd,'analyze_visual',return_value=obs):
            result=self.process()
            self.assertEqual(result['type_observation'],'Different label')
            self.assertIs(result['multimodal_analysis']['uploaded_category_mismatch'],True)

    def test_pdf_render_and_reuse(self):
        self.assertEqual(len(vd.render_pdf(pdf())),2)
        self.assertTrue(should_reuse({'provider':'Gemini'},False,False,lambda _:True))
        self.assertFalse(should_reuse({'provider':'Gemini'},True,False,lambda _:True))
        self.assertFalse(should_reuse({'provider':'Gemini'},False,True,lambda _:True))

if __name__=='__main__':
    unittest.main()
