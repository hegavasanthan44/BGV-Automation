import unittest
from backend.utils.closure_policy import vendor_token,digest_token,make_items,updated_items,all_passed
from backend.utils.email_content import preview_key,build_raw_email
from backend.utils.security_policy import policy
from base64 import urlsafe_b64decode
from email import message_from_bytes

class Phase10Tests(unittest.TestCase):
    def items(self):
        return make_items({"documents":[{"document_id":"D1","document_type":"BGV Form","filename":"test.pdf"}],
                           "checks":["ID Check"]},{"documents":[{"document_id":"D1","provider":"Local rules","not_comparable":["name"]}]})
    def test_token_scope(self):
        secret=b"x"*32
        a=vendor_token(secret,"case1","grant1")
        b=vendor_token(secret,"case2","grant1")
        self.assertNotEqual(a,b)
        self.assertTrue(digest_token(a))
        self.assertIsNone(digest_token("staff_"+"a"*43))
        self.assertIsNone(digest_token("a"*43))
    def test_ai_never_passes(self):
        self.assertFalse(all_passed(self.items()))
        self.assertTrue(all(x["state"]=="Pending" for x in self.items()))
    def test_partial_or_failed_not_complete(self):
        a=updated_items(self.items(),"doc:D1","Passed","Simulated inspection")
        self.assertFalse(all_passed(a))
        a=updated_items(a,"check:ID Check","Failed","Simulated difference")
        self.assertFalse(all_passed(a))
    def test_all_passed(self):
        a=updated_items(self.items(),"doc:D1","Passed","Test reviewed")
        a=updated_items(a,"check:ID Check","Passed","Test reviewed")
        self.assertTrue(all_passed(a))
        self.assertFalse(all_passed([]))
    def test_comment_and_unknown(self):
        with self.assertRaises(ValueError):updated_items(self.items(),"doc:D1","Passed"," ")
        with self.assertRaises(ValueError):updated_items(self.items(),"doc:D2","Passed","test")
    def test_cc_preview_and_mime(self):
        self.assertNotEqual(preview_key("a@example.com","s","b"),preview_key("a@example.com","s","b","c@example.com"))
        msg=message_from_bytes(urlsafe_b64decode(build_raw_email("a@example.com","Subject","Body",cc="c@example.com")))
        self.assertEqual(msg["Cc"],"c@example.com")
        old=message_from_bytes(urlsafe_b64decode(build_raw_email("a@example.com","Subject","Body")))
        self.assertIsNone(old["Cc"])
    def test_role_policy(self):
        self.assertEqual(policy("GET","/vendor-portal/session")[0],"vendor")
        self.assertEqual(policy("POST","/closure/cases/test/close")[0],frozenset(("admin","recruiter")))
        self.assertIsNone(policy("GET","/vendor-portal/cases/anything")[0])
if __name__=="__main__":unittest.main()
