import ast, os, unittest
from pathlib import Path
from unittest.mock import patch
from backend.utils.role_email_policy import normalized_routes, validate_routes, allowed_addresses, route_digest
from scripts.install_phase19_1 import patch as integrate

class DynamicTests(unittest.TestCase):
    def setUp(self):
        source=Path('backend/utils/role_email_service.py').read_text(encoding='utf-8-sig')
        tree=ast.parse(source)
        funcs=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in ('dynamic_enabled','stored_routes','allowlist')]
        self.ns=dict(os=os,normalized_routes=normalized_routes,validate_routes=validate_routes,allowed_addresses=allowed_addresses)
        exec(compile(ast.Module(body=funcs,type_ignores=[]),'routing','exec'),self.ns)
        self.routes={'candidate':'new@gmail.com','recruiter':'hr@outlook.com','vendor':'vendor@example.org'}
    def read(self,dynamic,payload):
        with patch.dict(os.environ,{'BGV_DYNAMIC_TEST_RECIPIENTS':dynamic,'BGV_ROLE_TEST_INBOXES':'old@example.com'}):
            return self.ns['stored_routes'](payload)
    def test_dynamic(self):
        self.assertEqual(self.read('true',{**self.routes,'_authorization':'case_confirmed_test'}),self.routes)
    def test_disabled(self):
        with self.assertRaises(ValueError):self.read('false',{**self.routes,'_authorization':'case_confirmed_test'})
    def test_legacy_not_bypassed(self):
        with self.assertRaises(ValueError):self.read('true',self.routes)
    def test_invalid_address(self):
        with self.assertRaises(ValueError):self.read('true',{**self.routes,'candidate':'a@example.com\nCc: b@example.com','_authorization':'case_confirmed_test'})
    def test_unknown_mode(self):
        with self.assertRaises(ValueError):self.read('true',{**self.routes,'_authorization':'unknown'})
    def test_duplicate(self):
        with self.assertRaises(ValueError):self.read('true',{**self.routes,'vendor':self.routes['candidate'],'_authorization':'case_confirmed_test'})
    def test_idempotent(self):
        for rel in ('backend/utils/role_email_service.py','frontend/agent_panel.py'):
            s=Path(rel).read_text(encoding='utf-8-sig');self.assertEqual(s,integrate(rel,s))
if __name__=='__main__':unittest.main()
