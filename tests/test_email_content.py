import unittest
from base64 import urlsafe_b64decode
from email import message_from_bytes, policy
from backend.utils.email_content import compose, email_key, preview_key, extract_local_token, build_raw_email

TOKEN = "A" * 43
LINK = "http://127.0.0.1:8502/?token=" + TOKEN

class EmailTests(unittest.TestCase):
    def test_invitation(self):
        subject, body = compose("invitation", "DEMO-CASE", "Full", ["BGV Form"], [], LINK)
        self.assertIn("[BGV TEST]", subject)
        self.assertIn("BGV Form", body)
        self.assertIn(LINK, body)
    def test_reminder(self):
        _, body = compose("missing_reminder", "DEMO-CASE", "Full", ["BGV Form","PAN Card"], ["PAN Card"], LINK)
        self.assertIn("PAN Card", body)
        self.assertNotIn("BGV Form", body)
        with self.assertRaises(ValueError):
            compose("missing_reminder","D","Full",[],[],LINK)
    def test_local_link_only(self):
        self.assertEqual(extract_local_token(LINK), TOKEN)
        for invalid in ("https://example.com/?token="+TOKEN, LINK+"&token="+TOKEN, LINK+"#x", "http://127.0.0.1:8501/?token="+TOKEN):
            with self.assertRaises(ValueError):
                extract_local_token(invalid)
    def test_duplicate_reminder(self):
        a = email_key("D", "missing_reminder", "example@example.com","one",["A","B"])
        b = email_key("D", "missing_reminder", "example@example.com","two",["B","A"])
        self.assertEqual(a,b)
        self.assertNotEqual(a,email_key("D","missing_reminder","example@example.com","one",["A"]))
    def test_invite_rotation(self):
        self.assertNotEqual(email_key("D","invitation","a@example.com","1"),email_key("D","invitation","a@example.com","2"))
    def test_review_report(self):
        report={"analyzed_documents":5,"total_documents":5,"difference_count":1,"missing_mandatory":[]}
        _, body=compose("review_notice","D","Full",[],[],review=report)
        self.assertIn("Documents analyzed: 5/5",body)
        self.assertNotIn("token=",body)
    def test_preview_and_mime(self):
        self.assertNotEqual(preview_key("a@example.com","S","first"), preview_key("a@example.com","S","changed"))
        raw=build_raw_email("a@example.com","Test","Fictional")
        msg=message_from_bytes(urlsafe_b64decode(raw),policy=policy.default)
        self.assertEqual(msg["To"],"a@example.com")
        self.assertIsNone(msg["Cc"])
        self.assertIn("Fictional",msg.get_content())

if __name__ == "__main__":
    unittest.main()
