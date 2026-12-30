import unittest
from unittest.mock import patch
from backend.utils import visual_document as v

class TestVisual(unittest.TestCase):
    def test_guard(self):
        with patch.object(v.policy,'approved',return_value=False), patch.object(v,'analyze_visual') as call:
            self.assertEqual(v.apply_visual({},b'x','png','case',{},True),{})
            call.assert_not_called()
    def test_invalid_file(self):
        with self.assertRaises(Exception): v.validate_file(b'broken','image/png')
    def test_schema(self):
        obj=dict(document_type='PAN Card',type_confidence='high',summary='Card',readability='partial',fields={'full_name':None,'additional_field':'value'},employment_history=[],expected_fields=['full_name'],missing_fields=['full_name'],observations=[],risk_indicators=[],page_note=None)
        self.assertIsNone(v.Analysis.model_validate(obj).fields['full_name'])
        obj['type_confidence']='certain'
        with self.assertRaises(ValueError): v.Analysis.model_validate(obj)
    def test_pdf_render(self):
        import fitz
        with fitz.open() as doc:
            doc.new_page(); doc.new_page(); data=doc.tobytes()
        self.assertEqual(v.validate_file(data,'application/pdf'),2)
        self.assertEqual(len(v.render_pdf(data)),2)
