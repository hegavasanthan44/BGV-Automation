import ast
import copy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from backend.utils.company_policy import load_profiles, metadata, validate_checklists, CATALOG
from scripts.install_phase12 import patch

def old_docs(bgv_type):
    # Stand-in only; real original generator is used on the installed project.
    return {"mandatory": ["BGV Form","PAN Card"]+ (["Graduation Certificate"] if bgv_type=="Full" else []),
            "optional": ["Passport"], "conditional": ["Offer Letter"] if bgv_type=="Full" else []}

def old_checks(bgv_type):
    names=["Database Check","Criminal Check","ID Check","UAN Check"]
    if bgv_type=="Full":names += ["Education Verification","Employment Verification"]
    return [{"check_name":n,"ai_assessment":"Not Assessed","vendor_status":"Pending","vendor_comments":None} for n in names]

class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.rows=load_profiles(old_docs,old_checks)
        self.by_id={p["profile_id"]:p for p in self.rows}

    def test_profiles_and_vendor_mapping(self):
        self.assertEqual([(p["company_name"],p["vendor_name"],p["workflow_type"]) for p in self.rows],
            [("PwC","Matrix","Intermittent"),("PwC","Matrix","Full"),("Adobe","ScoutLogic","Standard"),("Dell","C-First","Standard")])

    def test_legacy_preserved_exactly(self):
        for p in self.rows[:2]:
            self.assertEqual(p["document_checklist"],old_docs(p["workflow_type"]))
            self.assertEqual(p["verification_checklist"],old_checks(p["workflow_type"]))
            self.assertTrue(p["collection_ready"])

    def test_adobe_checklist(self):
        p=self.by_id["adobe-standard-v1"]
        self.assertEqual(p["document_checklist"]["mandatory"],["COI Screenshot","PAN Card","Aadhaar Card","Highest Educational Qualification Certificate"])
        self.assertEqual(p["document_checklist"]["conditional"],["Offer Letter","Payslips","Service Letter"])
        self.assertIn("last four employments"," ".join(p["requirements"]))
        self.assertIn("Official email IDs"," ".join(p["requirements"]))
        self.assertFalse(p["collection_ready"])

    def test_dell_checklist(self):
        p=self.by_id["dell-standard-v1"]
        self.assertEqual(p["document_checklist"]["mandatory"],["Aadhaar Card","PAN Card"])
        self.assertIn("permanent and current addresses"," ".join(p["requirements"]))
        self.assertIn("last five years"," ".join(p["requirements"]))
        self.assertNotIn("Form 16",str(p))
        self.assertFalse(p["collection_ready"])

    def test_legacy_metadata_and_snapshot(self):
        legacy=metadata(None,"Full","Custom historical vendor")
        self.assertTrue(legacy["collection_ready"])
        self.assertEqual(legacy["vendor_name"],"Custom historical vendor")
        self.assertIsNone(legacy["profile_id"])
        self.assertFalse(metadata(None,"Standard","C-First")["collection_ready"])
        snapshot=self.by_id["adobe-standard-v1"]
        public=metadata(snapshot,"Standard","ScoutLogic")
        public["notes"].append("not persisted")
        self.assertNotIn("not persisted", snapshot["notes"])
        self.assertFalse(public["collection_ready"])

    def test_invalid_duplicate_labels(self):
        docs=old_docs("Full")
        docs["optional"]=["pan card"]
        with self.assertRaises(ValueError):
            validate_checklists(docs,old_checks("Full"))

    def _invalid(self, modify):
        raw=json.loads(CATALOG.read_text(encoding="utf-8"))
        modify(raw)
        with TemporaryDirectory() as tmp:
            file=Path(tmp)/"catalog.json"
            file.write_text(json.dumps(raw),encoding="utf-8")
            with self.assertRaises(ValueError):
                load_profiles(old_docs,old_checks,file)

    def test_company_cannot_enable_preview(self):
        self._invalid(lambda rows: rows[2].update(collection_ready=True))

    def test_no_unsupported_workflow_type(self):
        self._invalid(lambda rows: rows[3].update(workflow_type="Full"))

    def test_duplicate_mapping_rejected(self):
        self._invalid(lambda rows: rows.append(copy.deepcopy(rows[2])))

    def test_pwC_vendor_not_spoofed(self):
        self._invalid(lambda rows: rows[0].update(vendor_name="C-First"))

class InstallerTests(unittest.TestCase):
    def test_security_allowlist_staff_only(self):
        src='OPS=frozenset(("admin","recruiter"))\nRULES=[]\n'
        updated=patch("backend/utils/security_policy.py",src)
        data={};exec(updated,data)
        self.assertEqual(len(data["RULES"]),2)
        for method,pattern,roles,action in data["RULES"]:
            self.assertEqual(roles,{"admin","recruiter"})
            self.assertNotIn("reviewer",roles)
        self.assertEqual(patch("backend/utils/security_policy.py",updated),updated)

    def test_candidate_finalization_guard(self):
        source='''def portal(case,db):
    return {
        "bgv_type": case.bgv_type,
        "document_checklist": case.document_checklist,
    }
def finalize_submission(case,db):
    submission = ensure_editable(db, case.case_id)
    if not submission or not submission.form_data.get("consent"):
        raise ValueError()
'''
        updated=patch("backend/routes/candidate.py",source)
        self.assertLess(updated.index("require_collection_ready(db, case)",updated.index("def finalize_submission")),updated.index("submission = ensure_editable"))
        self.assertIn("**case_metadata(db, case)",updated)
        ast.parse(updated,feature_version=(3,10))

    def test_unexpected_anchor_fails(self):
        with self.assertRaises(ValueError):
            patch("backend/routes/recruiter.py","def serialize_case(case):\n    return {}\n")

    def test_worker_preview_guard(self):
        source='''def snapshot(db,enrollment):
    cid = enrollment.case_id
    case = db.get(VerificationCase, cid)
    sub = db.get(CandidateSubmission, cid)
'''
        updated=patch("backend/utils/agent_service.py",source)
        self.assertIn('return [], None',updated)
        self.assertLess(updated.index('return [], None'),updated.index("sub = db.get"))
        self.assertEqual(patch("backend/utils/agent_service.py",updated),updated)

if __name__=="__main__":
    unittest.main()
