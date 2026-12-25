import ast
import unittest
from datetime import datetime,timedelta,timezone
from backend.utils.security_policy import (policy,password_hash,password_matches,new_session,staff_digest,bearer,valid_session)
from scripts.install_phase9 import patch_client,patch_main

class PolicyTests(unittest.TestCase):
    def test_hash(self):
        password="Fictional strong passphrase 123!"
        h=password_hash(password)
        self.assertNotIn(password,h)
        self.assertTrue(password_matches(password,h))
        self.assertFalse(password_matches("wrong",h))
        self.assertNotEqual(h,password_hash(password))
    def test_short_password(self):
        with self.assertRaises(ValueError):password_hash("short")
        self.assertFalse(password_matches("hello","broken"))
    def test_staff_token(self):
        t=new_session()
        self.assertNotEqual(t,new_session())
        self.assertEqual(len(staff_digest(t)),64)
        self.assertNotEqual(t,staff_digest(t))
        self.assertIsNone(staff_digest("candidate-bearer-token"))
        self.assertEqual(bearer("Bearer "+t),t)
        self.assertEqual(bearer("Basic hello"),"")
    def test_session(self):
        now=datetime.now(timezone.utc);expires=now+timedelta(hours=1)
        self.assertTrue(valid_session(now,expires,now,False,True))
        self.assertFalse(valid_session(now,now,now,False,True))
        self.assertFalse(valid_session(now,expires,now-timedelta(minutes=30),False,True))
        self.assertFalse(valid_session(now,expires,now,True,True))
        self.assertFalse(valid_session(now,expires,now,False,False))
    def test_role_boundaries(self):
        self.assertIn("reviewer",policy("GET","/recruiter/cases")[0])
        self.assertNotIn("reviewer",policy("POST","/recruiter/create-case")[0])
        self.assertIn("reviewer",policy("POST","/workflow/cases/x/run")[0])
        self.assertNotIn("recruiter",policy("POST","/workflow/cases/x/run")[0])
        self.assertIn("recruiter",policy("POST","/vendor/cases/x/approve")[0])
        self.assertNotIn("reviewer",policy("POST","/agent/control")[0])
        self.assertEqual(policy("GET","/auth/audit")[0],frozenset(["admin"]))
    def test_candidate_policy(self):
        self.assertEqual(policy("GET","/candidate/portal")[0],"candidate")
        self.assertEqual(policy("DELETE","/candidate/documents/x")[0],"candidate")
        self.assertIsNone(policy("POST","/candidate/new-route")[0])
    def test_unknown_denied(self):
        for path in ("/docs","/openapi.json","/recruiter/debug","/monitoring/export/extra"):
            self.assertIsNone(policy("GET",path)[0])
        self.assertIsNone(policy("DELETE","/recruiter/cases/x")[0])
    def test_known_roles_coverage(self):
        for method,path in (("GET","/monitoring/export"),("GET","/agent/jobs"),("POST","/email/cases/x/send"),
                            ("POST","/vendor/cases/x/reports/y/download"),("GET","/workflow/cases/x/runs")):
            self.assertIn("admin",policy(method,path)[0])
    def test_login_installer(self):
        source='import requests\nimport streamlit as st\nst.set_page_config(\n    page_title="Demo"\n)\nst.title("Demo")\nresponse=requests.get("http://127.0.0.1:8000/recruiter/cases")\n'
        new=patch_client(source,'("admin","recruiter")')
        self.assertIn("staff_get(",new)
        self.assertIn("require_staff(",new)
        self.assertLess(new.index("st.set_page_config"),new.index("require_staff("))
        self.assertLess(new.index("require_staff("),new.index("st.title"))
        self.assertEqual(new,patch_client(new,'("admin","recruiter")'))
    def test_token_forwarder_patch(self):
        source='import requests\nresponse=requests.request("GET", "/candidate/portal", headers={"Authorization":"Bearer test"})\n'
        new=patch_client(source)
        self.assertIn('staff_request("GET"',new)
        self.assertIn('headers={"Authorization":"Bearer test"}',new)
    def test_main_idempotent(self):
        patched=patch_main("app = None\n")
        self.assertEqual(patched,patch_main(patched))
        self.assertIn("install_security(app)",patched)
    def test_custom_session_rejected(self):
        with self.assertRaises(ValueError):patch_client("import requests\na=requests.Session()\n")
if __name__=="__main__":unittest.main()
