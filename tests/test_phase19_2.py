import unittest
from backend.utils.bgv_pdf import eligible,bgv_pdf,loa_pdf
class PDFTests(unittest.TestCase):
    def test_full(self):self.assertTrue(eligible('PWC-BGV-1','Full',{'mandatory':['BGV Form']}))
    def test_intermittent(self):self.assertTrue(eligible('PWC-BGV-1','Intermittent',{'mandatory':['BGV Form']}))
    def test_other_company(self):self.assertFalse(eligible('DELL-BGV-1','Standard',{'mandatory':['BGV Form']}))
    def test_no_requirement(self):self.assertFalse(eligible('PWC-BGV-1','Full',{'mandatory':[]}))
    def test_form(self):self.assertTrue(bgv_pdf('PWC-BGV-1','Full',{'full_name':'Sample <&>','consent':True}).startswith(b'%PDF-'))
    def test_loa(self):self.assertTrue(loa_pdf('PWC-BGV-1','Full').startswith(b'%PDF-'))
    def test_long(self):self.assertTrue(bgv_pdf('PWC-BGV-1','Full',{'employment_details':'Example '*400}).startswith(b'%PDF-'))
