import hashlib
import io
import json
import unittest
import zipfile
from backend.utils.vendor_handoff import (build_manifest, fingerprint, draft, package,
    validate_inventory, validate_report, transition, safe_name)

class VendorHelpersTest(unittest.TestCase):
    def setUp(self):
        self.data = b"%PDF-1.7 fictional test fixture"
        self.doc = {"document_id":"a","document_type":"BGV Form","filename":"../../fixture.pdf",
                    "size_bytes":len(self.data),"sha256":hashlib.sha256(self.data).hexdigest()}
        self.report = {"documents":[{"document_id":"a"}],"total_documents":1,"analyzed_documents":1,
                       "missing_mandatory":[],"difference_count":0,"inspection_count":1}
        self.manifest = build_manifest("TEST","Intermittent","Matrix","run1",[self.doc],self.report,["ID Check"])
    def test_valid_inventory(self):
        validate_inventory([self.doc],self.report)
    def test_missing_rejected(self):
        with self.assertRaises(ValueError):
            validate_inventory([self.doc],{**self.report,"missing_mandatory":["PAN Card"]})
    def test_stale_inventory_rejected(self):
        with self.assertRaises(ValueError):
            validate_inventory([{**self.doc,"document_id":"b"}],self.report)
    def test_fingerprint_changes(self):
        self.assertNotEqual(fingerprint(self.manifest), fingerprint({**self.manifest,"workflow_run_id":"run2"}))
    def test_package(self):
        with zipfile.ZipFile(io.BytesIO(package(self.manifest,lambda _:self.data))) as z:
            self.assertEqual(json.loads(z.read("manifest.json"))["case_id"],"TEST")
            docs = [n for n in z.namelist() if n.startswith("documents/")]
            self.assertEqual(len(docs),1)
            self.assertNotIn("..",docs[0].split("/")[:-1])
            self.assertEqual(z.read(docs[0]),self.data)
    def test_modified_bytes_rejected(self):
        with self.assertRaises(ValueError):
            package(self.manifest,lambda _:b"bad")
    def test_draft(self):
        self.assertIn("[BGV TEST]",draft(self.manifest)["subject"])
        self.assertIn("ID Check",draft(self.manifest)["body"])
    def test_report(self):
        self.assertEqual(validate_report(self.data),self.doc["sha256"])
        with self.assertRaises(ValueError):
            validate_report(b"invalid")
    def test_transitions(self):
        self.assertEqual(transition("Prepared","approve"),"Approved")
        self.assertEqual(transition("Approved","record_handoff"),"Handoff recorded")
        self.assertEqual(transition("Handoff recorded","record_response"),"Response received")
        with self.assertRaises(ValueError):
            transition("Prepared","record_handoff")
        with self.assertRaises(ValueError):
            transition("Response received","approve")
    def test_safe_name(self):
        self.assertNotIn("/",safe_name("../../folder/test.pdf"))
if __name__ == "__main__":
    unittest.main()
