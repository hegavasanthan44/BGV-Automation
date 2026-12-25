import unittest
from backend.utils.correction_policy import classification_state, correction_token, digest_token,replacement_allowed,may_request
from backend.utils.security_policy import policy
from backend.utils.agent_policy import stable_key
from backend.utils.closure_policy import vendor_token

class Phase11PolicyTests(unittest.TestCase):
    def test_known_match(self):
        self.assertEqual(classification_state("Offer Letter",False,"Offer Letter"),"Match — category only")
    def test_known_mismatch(self):
        self.assertEqual(classification_state("PAN Card",True,"Offer Letter"),"Mismatch")
        self.assertEqual(classification_state("PAN Card",False,"Offer Letter"),"Mismatch")
    def test_unknown_not_match(self):
        self.assertTrue(classification_state("Unknown",False,"Offer Letter").startswith("Unknown"))
        self.assertTrue(classification_state(None,False,"Offer Letter").startswith("Unknown"))
    def test_token_domains(self):
        key=b"x"*32
        a=correction_token(key,"c","req1")
        self.assertNotEqual(a,correction_token(key,"c","req2"))
        self.assertNotEqual(a,correction_token(key,"other","req1"))
        self.assertTrue(digest_token(a))
        self.assertIsNone(digest_token(vendor_token(key,"c","req1")))
        self.assertIsNone(digest_token("staff_"+"a"*43))
    def test_different_replacement(self):
        self.assertTrue(replacement_allowed("old","new",["old","other"]))
        self.assertFalse(replacement_allowed("old","old",["old"]))
        self.assertFalse(replacement_allowed("old","other",["old","other"]))
    def test_restrictions(self):
        self.assertTrue(may_request(False,False,False,False,False))
        for i in range(5):
            vals=[False]*5; vals[i]=True
            self.assertFalse(may_request(*vals))
    def test_mail_revision_scope(self):
        self.assertNotEqual(stable_key("c","document_correction","r1"),stable_key("c","document_correction","r2"))
        self.assertNotEqual(stable_key("c","vendor_invitation","old"),stable_key("c","vendor_invitation","new"))
    def test_security_mapping(self):
        self.assertEqual(policy("GET","/correction-portal/session")[0],"correction")
        self.assertEqual(policy("POST","/correction-portal/replacement")[0],"correction")
        self.assertEqual(policy("POST","/corrections/cases/foo/request")[0],frozenset(("admin","recruiter")))
        self.assertIsNone(policy("GET","/correction-portal/all-cases")[0])

if __name__=="__main__":unittest.main()
