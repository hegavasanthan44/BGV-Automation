import unittest
from unittest.mock import patch
from backend.utils.document_layout import layout_candidates
from backend.utils.name_variation import name_variation
from backend.utils.visual_document import apply_visual
class Phase21(unittest.TestCase):
    def test_noisy_card(self):
        text='Government of India\n3 Arjun Kumar We noise\nNae eh\n3 Lp] DOB: 14/03/2004 i]'
        fields=layout_candidates(text,'Aadhaar Card')
        self.assertIn('14/03/2004',fields['date_of_birth'])
        self.assertIn('Arjun Kumar',fields['full_name'])
    def test_name(self):
        self.assertTrue(name_variation('Arjun K','Arjun Kumar'))
        self.assertIsNone(name_variation('Arjun Kumar','Vijay Kumar'))
    def test_guard(self):
        with patch('backend.utils.visual_document.policy.approved',return_value=False):
            self.assertEqual(apply_visual({},b'private','png','case',{},True),{})
