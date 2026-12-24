import unittest
from backend.utils.document_review import detect_type, local_fields, compare_fields, analyze_document, extract_text
import fitz

class TestReview(unittest.TestCase):
    def test_long_label(self):
        self.assertEqual(detect_type("Post-Graduation Certificate", ["Graduation Certificate", "Post-Graduation Certificate"]), "Post-Graduation Certificate")
    def test_unknown(self):
        self.assertEqual(detect_type("unrelated text", ["PAN Card"]), "Unknown")
    def test_comparison(self):
        fields = local_fields("Full Name: Demo Candidate\nDate of Birth: 2000-01-01\nGraduation Year: 2024")
        result = compare_fields(fields, {"full_name": "demo candidate", "date_of_birth": "2000-01-01", "education_details": "Graduation Year: 2025"})
        self.assertEqual([r["observation"] for r in result], ["Same text value", "Same text value", "Value differs"])
    def test_missing(self):
        self.assertTrue(all(row["observation"] == "Not comparable" for row in compare_fields({}, {})))
    def test_pdf(self):
        with fitz.open() as doc:
            p = doc.new_page()
            p.insert_text((40, 40), "PAN Card")
            content = doc.tobytes()
        text, method, _ = extract_text(content, ".pdf")
        self.assertIn("PAN Card", text)
        self.assertEqual(method, "PDF text")
    def test_no_cloud_without_markers(self):
        result = analyze_document("PAN Card", "PDF text", [], "PAN Card", ["PAN Card"], {}, True)
        self.assertEqual(result["provider"], "Local rules")
        self.assertIn("Gemini skipped", result["notes"][0])

if __name__ == "__main__":
    unittest.main()
