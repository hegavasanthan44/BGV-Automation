import base64
import unittest
from email import policy
from email.parser import BytesParser
from pathlib import Path
from backend.utils.role_email_policy import address,allowed_addresses,normalized_routes,validate_routes,route_digest,select_route
from backend.utils.email_content import build_raw_email,preview_key,email_key
from scripts.install_phase18 import patch,FILES,MARK

ROUTES={"candidate":"candidate@example.com","recruiter":"recruiter@example.com","vendor":"vendor@example.com"}
ALLOW=set(ROUTES.values())
class RoutingTests(unittest.TestCase):
    def test_candidate_invitation(self):
        self.assertEqual(select_route(ROUTES,"invitation"),(ROUTES["candidate"],ROUTES["recruiter"]))
    def test_missing(self):
        self.assertEqual(select_route(ROUTES,"missing_reminder"),(ROUTES["candidate"],ROUTES["recruiter"]))
    def test_document_correction(self):
        self.assertEqual(select_route(ROUTES,"document_correction"),(ROUTES["candidate"],ROUTES["recruiter"]))
    def test_form_correction(self):
        self.assertEqual(select_route(ROUTES,"form_correction"),(ROUTES["candidate"],ROUTES["recruiter"]))
    def test_review(self):
        self.assertEqual(select_route(ROUTES,"review_notice"),(ROUTES["recruiter"],None))
    def test_vendor_invite(self):
        self.assertEqual(select_route(ROUTES,"vendor_invitation"),(ROUTES["vendor"],ROUTES["recruiter"]))
    def test_signed_request(self):
        self.assertEqual(select_route(ROUTES,"signed_report_request"),(ROUTES["vendor"],ROUTES["recruiter"]))
    def test_completion(self):
        self.assertEqual(select_route(ROUTES,"completion_notice"),(ROUTES["recruiter"],None))
    def test_unknown(self):
        with self.assertRaises(ValueError):select_route(ROUTES,"arbitrary")
    def test_allowlist(self):
        self.assertEqual(validate_routes(ROUTES,ALLOW),ROUTES)
        with self.assertRaises(ValueError):validate_routes(ROUTES,ALLOW-{ROUTES["vendor"]})
    def test_no_allowlist(self):
        self.assertEqual(allowed_addresses(""),set())
        with self.assertRaises(ValueError):validate_routes(ROUTES,set())
    def test_invalid_address(self):
        for addr in ("not an email","a@b","a@example.com,b@example.com","A <a@example.com>","a@example.com\nCc: b@example.com","a..b@example.com","a@-example.com"):
            with self.subTest(addr=addr),self.assertRaises(ValueError):address(addr)
    def test_normalization(self):
        self.assertEqual(address("  a+test@EXAMPLE.COM  "),"a+test@example.com")
        self.assertEqual(allowed_addresses("A@EXAMPLE.COM,b@example.com"),{"a@example.com","b@example.com"})
    def test_duplicate_role(self):
        with self.assertRaises(ValueError):normalized_routes({**ROUTES,"vendor":"CANDIDATE@example.com"})
    def test_missing_extra_role(self):
        for values in ({"candidate":ROUTES["candidate"]},{**ROUTES,"bcc":"other@example.com"}):
            with self.assertRaises(ValueError):normalized_routes(values)
    def test_digest_role_bound(self):
        self.assertEqual(route_digest(ROUTES),route_digest(dict(reversed(list(ROUTES.items())))))
        self.assertNotEqual(route_digest(ROUTES),route_digest({**ROUTES,"candidate":ROUTES["vendor"],"vendor":ROUTES["candidate"]}))
    def test_mime_all_events(self):
        for event in ("invitation","review_notice","document_correction","vendor_invitation","completion_notice"):
            to,cc=select_route(ROUTES,event)
            raw=build_raw_email(to,"[BGV TEST]","Fictional data only.",cc=cc)
            msg=BytesParser(policy=policy.default).parsebytes(base64.urlsafe_b64decode(raw))
            self.assertEqual(str(msg["To"]),to)
            self.assertEqual(str(msg["Cc"]) if msg["Cc"] else None,cc)
            self.assertIsNone(msg["Bcc"])
    def test_preview_binds_cc(self):
        self.assertNotEqual(preview_key(ROUTES["candidate"],"Test","Body",ROUTES["recruiter"]),
                            preview_key(ROUTES["candidate"],"Test","Body",ROUTES["vendor"]))
    def test_review_dedupe_address(self):
        report={"analyzed_documents":3,"total_documents":3,"difference_count":0,"missing_mandatory":[]}
        one=email_key("test","review_notice",ROUTES["recruiter"],review=report)
        self.assertEqual(one,email_key("test","review_notice",ROUTES["recruiter"],review=report))
        self.assertNotEqual(one,email_key("test","review_notice",ROUTES["candidate"],review=report))
    def test_install_idempotent(self):
        for rel in FILES:
            s=Path(rel).read_text()
            if MARK in s:self.assertEqual(s,patch(rel,s))
if __name__=="__main__":unittest.main()
