"""No network calls, actual candidate data, or database writes."""
import io
import os
import unittest
from pathlib import Path
from unittest.mock import patch
from backend.utils import gemini_original_policy as p, automatic_gemini as a
from backend.utils import visual_document as vd
from backend.utils.review_pipeline import process_review

CID = 'DELL-BGV-FICTIONAL-AUTO'
ENV = {'BGV_GEMINI_ORIGINAL_ALL_CASES':'true',
       'AGENT_ALLOW_GEMINI':'true','BGV_GEMINI_VISUAL_APPROVED':'true',
       'BGV_GEMINI_ORIGINAL_APPROVED_PAID':'true','BGV_LOCAL_AI_ENABLED':'false',
       'GEMINI_MODEL':'mock-model','BGV_GEMINI_ORIGINAL_API_KEY':'mock-paid',
       'GEMINI_API_KEY':'mock-free','BGV_GEMINI_AUTOMATIC_ORIGINAL':'true',
       'BGV_GEMINI_ORGANIZATION_AUTHORIZED':'true'}
FORM = {p.NOTICE_FIELD:p.NOTICE_VERSION,'full_name':'Demo Candidate'}

class AutoTests(unittest.TestCase):
    def plan(self, form=FORM, **kwargs):
        args = dict(enabled=True,handed_off=False)
        args.update(kwargs)
        return a.actions(CID,form,'submitted','updated',['d2','d1'],**args)

    def test_new_submission_without_separate_consents(self):
        with patch.dict(os.environ,ENV,clear=True):
            self.assertTrue(p.automatic_approved(CID,FORM))
            self.assertTrue(p.visual_approved(CID,FORM))
            self.assertFalse(p.consented(FORM))
            self.assertFalse(p.visual_consented(FORM))
            self.assertTrue(vd.enabled(CID,FORM,True))

    def test_missing_notice_old_submissions(self):
        with patch.dict(os.environ,ENV,clear=True):
            for form in [{}, {p.NOTICE_FIELD:'old-version'}]:
                self.assertFalse(p.automatic_approved(CID,form))
                self.assertFalse(p.visual_approved(CID,form))
                self.assertEqual(self.plan(form),[])

    def test_fail_closed(self):
        for flag in ['BGV_GEMINI_ORIGINAL_ALL_CASES','AGENT_ALLOW_GEMINI',
                     'BGV_GEMINI_VISUAL_APPROVED','BGV_GEMINI_ORIGINAL_APPROVED_PAID',
                     'GEMINI_MODEL','BGV_GEMINI_ORIGINAL_API_KEY',
                     'BGV_GEMINI_AUTOMATIC_ORIGINAL','BGV_GEMINI_ORGANIZATION_AUTHORIZED']:
            with self.subTest(flag=flag),patch.dict(os.environ,{**ENV,flag:''},clear=True):
                self.assertFalse(p.automatic_approved(CID,FORM))
                self.assertFalse(p.visual_approved(CID,FORM))
                self.assertEqual(self.plan(),[])
        with patch.dict(os.environ,{**ENV,'BGV_LOCAL_AI_ENABLED':'true'},clear=True):
            self.assertEqual(self.plan(),[])

    def test_prior_explicit_consents_preserved(self):
        with patch.dict(os.environ,{**ENV,'BGV_GEMINI_AUTOMATIC_ORIGINAL':'false'},clear=True):
            self.assertTrue(p.visual_approved(CID,{'gemini_original_consent':True,'gemini_visual_consent':True}))
            self.assertFalse(p.automatic_approved(CID,FORM))

    def test_only_analysis_job_stable_and_pause_respected(self):
        with patch.dict(os.environ,ENV,clear=True):
            tasks=self.plan()
            self.assertEqual(tasks,[(a.ACTION,['submitted','updated',['d1','d2']])])
            self.assertEqual(tasks,self.plan())
            self.assertEqual(self.plan(enabled=False),[])
            self.assertEqual(self.plan(handed_off=True),[])
            self.assertEqual(a.actions(CID,FORM,None,'updated',['d1'],enabled=True,handed_off=False),[])

    def test_all_documents_batched_and_failure_distinguished(self):
        ids=[str(i) for i in range(40)]
        for cap in [1,3,20]:
            batches=a.batches(ids,cap)
            self.assertEqual([i for group in batches for i in group],ids)
            self.assertTrue(all(len(group)<=cap for group in batches))
        self.assertFalse(a.batch_succeeded({'documents':[{'document_id':'1','provider':'Unavailable','analysis_status':'unavailable'}]},['1']))
        self.assertFalse(a.batch_succeeded({'documents':[{'document_id':'1','provider':'Gemini multimodal'}]},['1']))
        self.assertTrue(a.batch_succeeded({'documents':[{'document_id':'1','provider':'Gemini multimodal','analysis_status':'completed'}]},['1']))

    def test_direct_image_request_uses_paid_key(self):
        from PIL import Image
        buf=io.BytesIO(); Image.new('RGB',(80,80),'white').save(buf,'PNG')
        raw=buf.getvalue()
        obs=vd.Analysis(document_type='PAN Card',type_confidence='high',summary='Fictional',
             readability='good',fields={'name':'Demo Candidate'},employment_history=[],
             expected_fields=['name'],missing_fields=[],observations=[],risk_indicators=[],page_note=None)
        with patch.dict(os.environ,ENV,clear=True), patch.object(vd,'analyze_visual',return_value=obs) as call:
            result=process_review(raw,'png','PAN Card',['PAN Card'],FORM,CID,
                use_gemini=True,engine='visual',pilot=True,visual_confirmed=True)
            self.assertEqual(result['analysis_status'],'completed')
            self.assertEqual(call.call_args.args[:2],(raw,'image/png'))
            self.assertEqual(call.call_args.kwargs['api_key'],'mock-paid')
            call.reset_mock()
            result=process_review(raw,'png','PAN Card',['PAN Card'],{},CID,
                use_gemini=True,engine='visual',pilot=True,visual_confirmed=True)
            self.assertEqual(result['analysis_status'],'unavailable')
            call.assert_not_called()

    def test_wiring(self):
        root=Path(__file__).resolve().parents[1]
        route=(root/'backend/routes/candidate.py').read_text(encoding='utf-8')
        ui=(root/'frontend/candidate_app.py').read_text(encoding='utf-8')
        worker=(root/'backend/utils/agent_service.py').read_text(encoding='utf-8')
        self.assertIn('processing_notice_version != original_ai.NOTICE_VERSION',route)
        self.assertIn('email_allowed=False, gemini_allowed=True',route)
        self.assertIn('if visual_available and not automatic_available:',ui)
        self.assertIn('analysis_engine="visual"',worker)
        self.assertIn('automatic.batch_succeeded',worker)

if __name__=='__main__':
    unittest.main()
