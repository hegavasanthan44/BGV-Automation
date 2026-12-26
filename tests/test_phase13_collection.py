import copy
from datetime import date
import unittest
from backend.utils.company_collection import (
    validate_collection,derive_checklist,guard_existing_documents,classification_catalog,
    slot_observation,five_year_window,month_label
)
from backend.utils.company_policy import load_profiles,CATALOG,metadata

BASE={"mandatory":["PAN Card","Aadhaar Card"],"optional":[],"conditional":[]}
ED={"qualification":"BSc","institution":"Fictional University","graduation_year":2020}
JOB={"employer":"Fictional Alpha","role":"Analyst","start":"2021-01-01","end":"2022-01-01","reference_email":"hr@example.com"}
def adobe(jobs=None):
    jobs=[copy.deepcopy(JOB)] if jobs is None else jobs
    return dict(schema_id="adobe-v1",education=ED.copy(),jobs=jobs,no_previous_employment=not jobs,history_confirmed=True)
def dell():
    return dict(schema_id="dell-v1",education=ED.copy(),permanent_address="Fictional Street",history_confirmed=True,periods=[
        {"kind":"Not employed","start_month":"2022-01","end_month":"2022-06"},
        {"kind":"Employment","start_month":"2022-07","end_month":"2026-12","employer":"Fictional Company","role":"Analyst"}])
TODAY=date(2026,12,26)

class CollectionTests(unittest.TestCase):
    def test_adobe_slots(self):
        valid=validate_collection("adobe-v1",adobe())
        result=derive_checklist(BASE,"adobe-v1",valid)
        self.assertEqual(len(result["mandatory"]),5)
        self.assertIn("Employment 1 - Service Letter",result["mandatory"])
        self.assertEqual(len(BASE["mandatory"]),2)
    def test_four_jobs(self):
        jobs=[{**JOB,"employer":f"Test {i}"} for i in range(4)]
        self.assertEqual(len(derive_checklist(BASE,"adobe-v1",validate_collection("adobe-v1",adobe(jobs)))["mandatory"]),14)
    def test_fresher(self):
        self.assertEqual(derive_checklist(BASE,"adobe-v1",validate_collection("adobe-v1",adobe([]))),BASE)
    def test_adobe_bad_email(self):
        doc=adobe();doc["jobs"][0]["reference_email"]="invalid"
        with self.assertRaises(ValueError):validate_collection("adobe-v1",doc)
    def test_adobe_five_jobs(self):
        with self.assertRaises(ValueError):validate_collection("adobe-v1",adobe([JOB]*5))
    def test_adobe_order_and_confirmation(self):
        doc=adobe([JOB,{**JOB,"start":"2022-01-01","end":None}])
        with self.assertRaises(ValueError):validate_collection("adobe-v1",doc)
        doc=adobe();doc["history_confirmed"]=False
        with self.assertRaises(ValueError):validate_collection("adobe-v1",doc)
    def test_dell_window(self):
        a,b=five_year_window(TODAY)
        self.assertEqual((month_label(a),month_label(b)),("2022-01","2026-12"))
        self.assertEqual(validate_collection("dell-v1",dell(),TODAY)["permanent_address"],"Fictional Street")
    def test_dell_gap(self):
        doc=dell();doc["periods"][1]["start_month"]="2022-08"
        with self.assertRaisesRegex(ValueError,"uncovered"):validate_collection("dell-v1",doc,TODAY)
    def test_dell_conflict(self):
        doc=dell();doc["periods"][0]["end_month"]="2022-07"
        with self.assertRaisesRegex(ValueError,"overlap"):validate_collection("dell-v1",doc,TODAY)
    def test_dell_all_gap(self):
        doc=dell();doc["periods"]=[dict(kind="Not employed",start_month="2022-01",end_month="2026-12")]
        self.assertEqual(len(validate_collection("dell-v1",doc,TODAY)["periods"]),1)
    def test_dell_missing_required(self):
        doc=dell();doc["permanent_address"]=""
        with self.assertRaises(ValueError):validate_collection("dell-v1",doc,TODAY)
    def test_legacy_form_rejects_extra(self):
        self.assertIsNone(validate_collection(None,None))
        with self.assertRaises(ValueError):validate_collection(None,adobe())
    def test_missing_structured_data(self):
        with self.assertRaises(ValueError):validate_collection("adobe-v1",None)
    def test_checklist_change_guard(self):
        old=validate_collection("adobe-v1",adobe())
        new=validate_collection("adobe-v1",adobe([{**JOB,"employer":"Other"}]))
        labels=["Employment 1 - Offer Letter"]
        with self.assertRaises(ValueError):guard_existing_documents(old,new,labels,derive_checklist(BASE,"adobe-v1",new))
        guard_existing_documents(old,old,labels,derive_checklist(BASE,"adobe-v1",old))
        with self.assertRaises(ValueError):guard_existing_documents(old,adobe([]),labels,BASE)
    def test_category_slot(self):
        self.assertIn("Offer Letter",classification_catalog(["Employment 3 - Offer Letter"]))
        self.assertEqual(slot_observation("Employment 3 - Offer Letter","Previous Employment Offer Letter"),"Employment 3 - Offer Letter")
        self.assertEqual(slot_observation("Employment 3 - Offer Letter","PAN Card"),"PAN Card")
        self.assertEqual(slot_observation("Employment 3 - Offer Letter","Unknown"),"Unknown")
    def test_integrated_document_review(self):
        from backend.utils.document_review import analyze_document
        declared="Employment 1 - Offer Letter"
        allowed=[declared,"PAN Card"]
        form={"company_data":{"schema_id":"adobe-v1"},"full_name":"Fictional Person",
              "education_details":"Graduation year: 2020"}
        good=analyze_document("Offer Letter\nFull Name: Fictional Person","PDF text",[],declared,allowed,form)
        self.assertEqual(good["suggested_type"],declared)
        self.assertEqual(good["type_observation"],"Same label")
        wrong=analyze_document("PAN Card","PDF text",[],declared,allowed,form)
        self.assertEqual(wrong["type_observation"],"Different label")
    def test_policy_versions(self):
        def docs(_):return BASE.copy()
        def checks(_):return [{"check_name":"ID Check"}]
        old=load_profiles(docs,checks)
        new=load_profiles(docs,checks,CATALOG.with_name("company_policies_phase13.json"))
        self.assertEqual(old[:2],new[:2])
        self.assertFalse(metadata(old[3],"Standard","C-First")["collection_ready"])
        self.assertTrue(metadata(new[3],"Standard","C-First")["collection_ready"])
        self.assertEqual(metadata(new[3],"Standard","C-First")["form_schema"],"dell-v1")
        self.assertEqual(new[2]["document_checklist"]["conditional"],[])

if __name__=="__main__":unittest.main()
