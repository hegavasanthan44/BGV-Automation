import copy
import unittest
from pathlib import Path
from backend.utils.form_revision_policy import revise,read_field,digest,options
from backend.utils.field_comparison import compare_review
from backend.utils.advanced_ocr import extract_document,add_diagnostics
from backend.utils.document_review import analyze_document
from backend.utils.discrepancy_policy import summarize_review,compare_snapshots
from scripts.make_phase16_replacements import main as generate
from scripts.install_phase17 import patch,FILES,MARK

def form(schema="dell-v1"):
    f={"full_name":"Phase15 Test Candidate","date_of_birth":"2000-01-01","phone":"0000000000",
       "current_address":"12 Fictional Current Street","education_details":"BSc; frictional university; Graduation year: 2022",
       "consent":True,"company_data":{"schema_id":schema,"education":{"qualification":"bsc","institution":"frictional university","graduation_year":2022}}}
    if schema=="dell-v1":
        f["company_data"].update(permanent_address="24 Fictional Permanent Street",periods=[{"kind":"Not employed"}],history_confirmed=True)
    elif schema=="adobe-v1":f["company_data"].update(jobs=[{"employer":"Fictional Alpha"}],history_confirmed=True)
    else:f.pop("company_data");f["education_details"]="Degree: BSc; Institution: frictional university; Graduation year: 2022"
    return f

def review(field="institution",value="frictional university",version="15.0"):
    return {"document_type":"Bachelor's Qualification Certificate","result":{"field_comparison_version":version,
           "comparisons":[{"field":field,"status":"Text differs","form_value":value}]}}

class RevisionTests(unittest.TestCase):
    def test_dell_institution(self):
        f=form();before=copy.deepcopy(f);new=revise(f,"institution","Fictional University")
        self.assertEqual(f,before);self.assertEqual(read_field(new,"institution"),"Fictional University")
        self.assertEqual(new["education_details"],"bsc; Fictional University; Graduation year: 2022")
        self.assertEqual(new["company_data"]["periods"],f["company_data"]["periods"])
    def test_adobe_job_preserved(self):
        f=form("adobe-v1");new=revise(f,"institution","Fictional University")
        self.assertEqual(new["company_data"]["jobs"],f["company_data"]["jobs"])
    def test_legacy_label(self):
        f=form(None);new=revise(f,"institution","Fictional University")
        self.assertEqual(new["education_details"],"Degree: BSc; Institution: Fictional University; Graduation year: 2022")
    def test_legacy_ambiguous(self):
        f=form(None);f["education_details"]+="; Institution: Other"
        with self.assertRaises(ValueError):revise(f,"institution","Fictional University")
    def test_legacy_injection(self):
        with self.assertRaises(ValueError):revise(form(None),"institution","X; Degree: MBA")
    def test_unsupported_field(self):
        for field in ("full_name","jobs","consent","email","company_data"):
            with self.assertRaises(ValueError):revise(form(),field,"Changed")
    def test_current_address(self):
        new=revise(form(),"current_address","100 Fictional Road")
        self.assertEqual(new["current_address"],"100 Fictional Road")
    def test_permanent_address(self):
        self.assertEqual(read_field(revise(form(),"permanent_address","15 Fictional Street"),"permanent_address"),"15 Fictional Street")
        with self.assertRaises(ValueError):revise(form("adobe-v1"),"permanent_address","15 Fictional Street")
    def test_invalid_date(self):
        for value in ("04/05/2000","3000-01-01","2000-02-30"):
            with self.assertRaises(ValueError):revise(form(),"date_of_birth",value)
        self.assertEqual(revise(form(),"date_of_birth","2001-01-01")["date_of_birth"],"2001-01-01")
    def test_year(self):
        self.assertEqual(revise(form(),"graduation_year","2021")["company_data"]["education"]["graduation_year"],2021)
        with self.assertRaises(ValueError):revise(form(),"graduation_year","3000")
    def test_no_change(self):
        with self.assertRaises(ValueError):revise(form(),"institution","frictional university")
    def test_consent(self):
        f=form();f["consent"]=False
        with self.assertRaises(ValueError):revise(f,"institution","Fictional University")
    def test_digest(self):
        f=form();self.assertEqual(digest(f),digest(dict(reversed(list(f.items())))))
        self.assertNotEqual(digest(f),digest(revise(f,"institution","Fictional University")))
    def test_option_stale(self):
        self.assertEqual(options(form(),[review(value="Other")]),[])
        self.assertEqual(options(form(),[review(version="legacy")]),[])
        self.assertEqual(options(form(),[review(field="full_name",value="Phase15 Test Candidate")]),[])
        self.assertEqual(len(options(form(),[review(),review()])),1)
    def test_real_sample(self):
        generate()
        p=Path("dummy_documents/phase16/Dell/Corrected_Bachelors.pdf")
        ex=extract_document(p.read_bytes(),p.suffix)
        category="Bachelor's Qualification Certificate"
        def run(f):
            r=analyze_document(ex.text,ex.method,ex.notes,category,[category],f)
            return summarize_review(compare_review(add_diagnostics(r,ex),ex,f),category)
        original=form();before=run(original);after=run(revise(original,"institution","Fictional University"))
        self.assertEqual(before["text_differences"],1);self.assertEqual(after["text_differences"],0)
        self.assertEqual(compare_snapshots(before,after)["now_match"],1)
    def test_installer_idempotent(self):
        for rel in FILES:
            p=Path(rel);s=p.read_text()
            if MARK in s:self.assertEqual(patch(rel,s),s)

if __name__=="__main__":unittest.main()
