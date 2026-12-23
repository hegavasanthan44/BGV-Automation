import io
import unittest
from zipfile import ZipFile
from backend.utils.candidate_security import (
    new_token, token_digest, allowed_documents, missing_documents, validate_upload,
    MAX_BYTES,
)


class Phase2Tests(unittest.TestCase):
    def test_token_digest(self):
        first = new_token()
        second = new_token()
        self.assertNotEqual(first, second)
        self.assertEqual(token_digest(first), token_digest(first))
        self.assertEqual(len(token_digest(first)), 64)
        self.assertNotEqual(token_digest(first), token_digest(second))

    def test_requirements(self):
        checklist = {"mandatory": ["BGV Form", "PAN Card"],
                     "optional": ["Passport"], "conditional": ["Payslips"]}
        self.assertEqual(missing_documents(checklist, {"BGV Form", "Passport"}), ["PAN Card"])
        self.assertEqual(len(allowed_documents(checklist)), 4)

    def test_valid_file_headers(self):
        self.assertEqual(validate_upload("sample.pdf", b"%PDF-1.7\nsynthetic"), ("sample.pdf", ".pdf"))
        self.assertEqual(validate_upload("test.png", b"\x89PNG\r\n\x1a\nsynthetic"), ("test.png", ".png"))

    def test_invalid_files(self):
        for name, data in [("bad.pdf", b"not a PDF"), ("bad.exe", b"MZ"),
                           ("empty.jpg", b""), ("big.pdf", b"%" * (MAX_BYTES + 1))]:
            with self.assertRaises(ValueError):
                validate_upload(name, data)

    def test_docx_container(self):
        buffer = io.BytesIO()
        with ZipFile(buffer, "w") as archive:
            archive.writestr("[Content_Types].xml", "<Types/>")
            archive.writestr("word/document.xml", "<document/>")
        self.assertEqual(validate_upload("sample.docx", buffer.getvalue())[1], ".docx")

    def test_filename_sanitization(self):
        name, _ = validate_upload("../../dummy.pdf", b"%PDF-1.7")
        self.assertEqual(name, "dummy.pdf")


if __name__ == "__main__":
    unittest.main()
