import ast
import hashlib
import json
import os
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
from backend.utils import visual_document as v
from backend.utils import review_pipeline as p
from backend.utils.advanced_ocr import Extraction
from backend.utils.visual_fixtures import FIXTURES

ROOT = Path(__file__).resolve().parents[1]
CID = 'DELL-BGV-DEMO'
FORM = {'full_name':'Demo Candidate','date_of_birth':'2000-08-23','current_address':'LOCAL REFERENCE ONLY'}
ENV = {'AGENT_ALLOW_GEMINI':'true','BGV_LOCAL_AI_ENABLED':'false',
       'GEMINI_API_KEY':'mock-test-key','GEMINI_MODEL':'mock-model'}
PAID = {**ENV,'BGV_GEMINI_ORIGINAL_APPROVED_PAID':'true',
        'BGV_GEMINI_VISUAL_APPROVED':'true','BGV_GEMINI_ORIGINAL_API_KEY':'mock-approved-key',
        'BGV_GEMINI_ORIGINAL_CASE_IDS':CID}
FIXTURE = (ROOT/'phase21_2_samples'/'PAN_Card_Synthetic.pdf').read_bytes()
NATIVE = Extraction('PAN Card\nFull Name: Demo Candidate\nDOB: 23/08/2000','PDF text',[],
                    {'partial':False,'observation':'Native text available / inspect'})
EMPTY = Extraction('', 'OCR unavailable', [], {'partial':True,'observation':'No readable text'})
def response(**kwargs):
    return dict(document_type='PAN Card',type_confidence='high',summary='Synthetic sample',
                readability='good',fields={'name':'Demo Candidate','dob':'23/08/2000','extra_detail':None},
                employment_history=[],expected_fields=['name','dob'],missing_fields=[],
                observations=[],risk_indicators=[],page_note=None,**kwargs) if not kwargs else {**response(),**kwargs}
def sdk():
    google=types.ModuleType('google')
    genai=types.ModuleType('google.genai')
    spec=types.ModuleType('google.genai.types')
    spec.Part=types.SimpleNamespace(from_bytes=lambda **kw:kw)
    spec.HttpOptions=lambda **kw:kw
    client=Mock()
    client.models.generate_content.return_value=types.SimpleNamespace(text=json.dumps(response()))
    genai.Client=Mock(return_value=client)
    genai.types=spec
    google.genai=genai
    return {'google':google,'google.genai':genai,'google.genai.types':spec},client,genai

class VisualTests(unittest.TestCase):
    def run_visual(self, data=FIXTURE, form=FORM, ext='pdf', pilot=False, confirm=True):
        return p.process_review(data,ext,'PAN Card',['PAN Card'],form,CID,use_gemini=True,
                                engine='visual',pilot=pilot,visual_confirmed=confirm)

    def test_exact_bundle_hashes_and_formats(self):
        for digest,filename in FIXTURES.items():
            data=(ROOT/'phase21_2_samples'/filename).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(),digest)
            self.assertGreaterEqual(v.validate_file(data,v.MIMES[filename.rsplit('.',1)[1]]),1)
    def test_visual_first_empty_ocr_and_legacy_text_not_used(self):
        modules,client,genai=sdk()
        seen=[]
        def read(*args,**kwargs):
            self.assertEqual(client.models.generate_content.call_count,1)
            seen.append(True)
            return EMPTY
        with patch.dict(os.environ,ENV,clear=True),patch.dict(sys.modules,modules),patch.object(p,'extract_document',side_effect=read),patch('backend.utils.document_review.gemini_suggestion') as text_call:
            r=self.run_visual()
            self.assertEqual(r['visual_status'],'succeeded')
            self.assertEqual(r['provider'],'Gemini visual + local comparison')
            self.assertTrue(seen)
            self.assertIn('LOCAL REFERENCE ONLY',str(FORM))
            payload=client.models.generate_content.call_args.kwargs['contents']
            self.assertEqual(payload[0]['data'],FIXTURE)
            self.assertNotIn('LOCAL REFERENCE ONLY',str(payload))
            genai.Client.assert_called_once()
            self.assertEqual(genai.Client.call_args.kwargs['api_key'],'mock-test-key')
            text_call.assert_not_called()
            self.assertEqual(r['multimodal_analysis']['fields']['extra_detail'],None)
            self.assertEqual(next(x for x in r['comparisons'] if x['field']=='full_name')['document_value'],'Demo Candidate')
            self.assertTrue(all(x['observation']=='Not comparable' for x in r['comparisons']))
            client.close.assert_called_once()
    def test_arbitrary_marker_file_and_tampering_blocked(self):
        with patch.dict(os.environ,ENV,clear=True),patch.object(p,'extract_document',return_value=EMPTY),patch.object(v,'analyze_visual') as call:
            for data in [b'SYNTHETIC TEST DOCUMENT No real personal information. Not official.',FIXTURE+b'changed']:
                self.assertEqual(self.run_visual(data=data)['visual_status'],'blocked')
            call.assert_not_called()
    def test_confirmation_and_global_off(self):
        with patch.dict(os.environ,ENV,clear=True),patch.object(p,'extract_document',return_value=EMPTY),patch.object(v,'analyze_visual') as call:
            self.assertEqual(self.run_visual(confirm=False)['visual_status'],'blocked')
            with patch.dict(os.environ,{'AGENT_ALLOW_GEMINI':'false'}):
                self.assertEqual(self.run_visual()['visual_status'],'blocked')
            with patch.dict(os.environ,{'BGV_LOCAL_AI_ENABLED':'true'}):
                self.assertEqual(self.run_visual()['visual_status'],'blocked')
            call.assert_not_called()
    def test_paid_requires_separate_whole_file_consent(self):
        with patch.dict(os.environ,PAID,clear=True),patch.object(p,'extract_document',return_value=NATIVE),patch.object(v,'analyze_visual') as call:
            form={**FORM,'gemini_original_consent':True}
            self.assertFalse(v.enabled(CID,form,True))
            self.assertEqual(self.run_visual(form=form,pilot=True)['visual_status'],'blocked')
            self.assertEqual(self.run_visual(form=form,pilot=False)['visual_status'],'blocked')
            call.assert_not_called()
            self.assertTrue(v.enabled(CID,{**form,'gemini_visual_consent':True},True))
    def test_paid_uses_separate_key(self):
        modules,client,genai=sdk()
        with patch.dict(os.environ,PAID,clear=True),patch.dict(sys.modules,modules),patch.object(p,'extract_document',return_value=NATIVE):
            r=self.run_visual(form={**FORM,'gemini_original_consent':True,'gemini_visual_consent':True},pilot=True)
            self.assertEqual(r['visual_status'],'succeeded')
            self.assertEqual(genai.Client.call_args.kwargs['api_key'],'mock-approved-key')
    def test_image_bytes(self):
        modules,client,genai=sdk()
        data=(ROOT/'phase21_2_samples'/'PAN_Card_Synthetic.jpg').read_bytes()
        with patch.dict(os.environ,ENV,clear=True),patch.dict(sys.modules,modules),patch.object(p,'extract_document',return_value=EMPTY):
            self.assertEqual(self.run_visual(data=data,ext='jpg')['visual_status'],'succeeded')
            self.assertEqual(client.models.generate_content.call_args.kwargs['contents'][0],
                             {'data':data,'mime_type':'image/jpeg'})
    def test_scanned_pdf_render_fallback_all_pages(self):
        modules,client,genai=sdk()
        data=(ROOT/'phase21_2_samples'/'Bachelors_Qualification_Certificate_Synthetic_Scan.pdf').read_bytes()
        exc=RuntimeError('private raw error')
        exc.code=400
        client.models.generate_content.side_effect=[exc,types.SimpleNamespace(text=json.dumps(response()))]
        with patch.dict(os.environ,ENV,clear=True),patch.dict(sys.modules,modules),patch.object(p,'extract_document',return_value=EMPTY):
            r=self.run_visual(data=data)
            self.assertEqual(r['visual_status'],'succeeded')
            self.assertEqual(client.models.generate_content.call_count,2)
            parts=client.models.generate_content.call_args.kwargs['contents'][:-1]
            self.assertEqual(len(parts),2)
            self.assertTrue(all(x['mime_type']=='image/png' for x in parts))
    def test_quota_fallback_and_no_sensitive_error(self):
        modules,client,genai=sdk()
        exc=RuntimeError('private raw error');exc.code=429
        client.models.generate_content.side_effect=exc
        with patch.dict(os.environ,ENV,clear=True),patch.dict(sys.modules,modules),patch.object(p,'extract_document',return_value=NATIVE),patch.object(v.time,'sleep'):
            r=self.run_visual()
            self.assertEqual(r['visual_status'],'fallback')
            self.assertEqual(r['provider'],'Local rules')
            self.assertNotIn('private raw error',str(r))
            self.assertNotIn('multimodal_analysis',r)
            self.assertEqual(client.models.generate_content.call_count,3)
    def test_alias_conflict_stays_tentative(self):
        out=v.Analysis.model_validate(response(fields={'name':'Different Candidate','full_name':'Other Candidate','dob':'23/08/2000'}))
        with patch.dict(os.environ,ENV,clear=True),patch.object(p,'extract_document',return_value=NATIVE),patch.object(v,'analyze_visual',return_value=out):
            r=self.run_visual()
            row=next(x for x in r['comparisons'] if x['field']=='full_name')
            self.assertIn('Demo Candidate',row['document_value'])
            self.assertIn('Different Candidate',row['document_value'])
            self.assertEqual(row['observation'],'Not comparable')
    def test_force_and_selected_are_fresh(self):
        current=lambda r:True
        self.assertTrue(p.should_reuse({},False,False,current))
        self.assertFalse(p.should_reuse({},True,False,current))
        self.assertFalse(p.should_reuse({},False,True,current))
    def test_local_and_legacy_do_not_call_visual(self):
        with patch.dict(os.environ,ENV,clear=True),patch.object(p,'extract_document',return_value=NATIVE),patch.object(v,'analyze_visual') as call:
            p.process_review(FIXTURE,'pdf','PAN Card',['PAN Card'],FORM,CID,engine='local')
            p.process_review(FIXTURE,'pdf','PAN Card',['PAN Card'],FORM,CID,engine='legacy')
            call.assert_not_called()
    def test_routes_and_ui_parse_py310(self):
        for path in ['backend/routes/review.py','backend/routes/workflow.py','frontend/review_app.py','frontend/workflow_panel.py','frontend/visual_panel.py','backend/utils/visual_document.py','backend/utils/review_pipeline.py','backend/utils/field_comparison.py']:
            ast.parse((ROOT/path).read_text(encoding='utf-8'),feature_version=(3,10))
        route=(ROOT/'backend/routes/workflow.py').read_text()
        self.assertIn('request.force_fresh',route)
        self.assertIn('process_review(',route)
        self.assertIn('freeze_guard(db, case_id)',route)

if __name__=='__main__':
    unittest.main()
