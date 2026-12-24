import unittest
from datetime import datetime, timedelta, timezone
from backend.utils.agent_policy import plan, stable_key, managed_token, can_retry

class AgentPolicyTest(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.state = dict(enabled=True, handed_off=False, submitted=False, current_run=None,
                          workflow_context=["submission",["doc"]],vendor_current=False,
                          email_allowed=True,managed_link_valid=True,invitation_key="i",
                          review_key="n",reminder_key="r",invitation_sent_at=None,
                          last_reminder_at=None,missing=["PAN Card"],reminder_minutes=1,now=self.now)
    def test_paused(self):
        self.assertEqual(plan({**self.state,"enabled":False}),[])
    def test_handed_off(self):
        self.assertEqual(plan({**self.state,"handed_off":True}),[])
    def test_first_invitation(self):
        self.assertEqual(plan(self.state),[("invitation","i")])
    def test_no_email(self):
        self.assertEqual(plan({**self.state,"email_allowed":False}),[])
    def test_no_link(self):
        self.assertEqual(plan({**self.state,"managed_link_valid":False}),[])
    def test_reminder_delay(self):
        before = {**self.state,"invitation_sent_at":self.now-timedelta(seconds=59)}
        self.assertNotIn(("missing_reminder","r"),plan(before))
        self.assertIn(("missing_reminder","r"),plan({**before,"now":self.now+timedelta(seconds=1)}))
    def test_reminder_cooldown(self):
        state={**self.state,"invitation_sent_at":self.now-timedelta(minutes=10),
               "last_reminder_at":self.now-timedelta(seconds=20)}
        self.assertNotIn(("missing_reminder","r"),plan(state))
    def test_no_missing(self):
        self.assertEqual(plan({**self.state,"missing":[],"invitation_sent_at":self.now-timedelta(days=1)}),
                         [("invitation","i")])
    def test_submission_workflow(self):
        self.assertEqual(plan({**self.state,"submitted":True}),[("workflow",self.state["workflow_context"])])
    def test_ready_for_review(self):
        self.assertEqual(plan({**self.state,"submitted":True,"current_run":"run"}),
                         [("review_notice","n"),("vendor_prepare","run")])
    def test_vendor_already_prepared(self):
        self.assertEqual(plan({**self.state,"submitted":True,"current_run":"run","vendor_current":True}),
                         [("review_notice","n")])
    def test_local_review(self):
        self.assertEqual(plan({**self.state,"submitted":True,"current_run":"run","email_allowed":False}),
                         [("vendor_prepare","run")])
    def test_dedupe(self):
        self.assertEqual(stable_key("case","workflow",["x"]),stable_key("case","workflow",["x"]))
        self.assertNotEqual(stable_key("case","workflow",["x"]),stable_key("case","workflow",["y"]))
        self.assertNotEqual(stable_key("case","invitation","x"),stable_key("case","missing_reminder","x"))
    def test_link_derivation(self):
        secret=b"a"*32
        token=managed_token(secret,"case","nonce")
        self.assertEqual(token,managed_token(secret,"case","nonce"))
        self.assertNotEqual(token,managed_token(secret,"case","other"))
        self.assertNotEqual(token,managed_token(b"b"*32,"case","nonce"))
        self.assertNotEqual(token,managed_token(secret,"other","nonce"))
        self.assertRegex(token,r"^[A-Za-z0-9_-]{43}$")
        with self.assertRaises(ValueError): managed_token(b"short","case","nonce")
    def test_retries(self):
        self.assertTrue(can_retry("workflow",1,False))
        self.assertFalse(can_retry("workflow",2,False))
        self.assertFalse(can_retry("workflow",1,True))
        self.assertFalse(can_retry("invitation",1,False))
        self.assertFalse(can_retry("review_notice",1,False))
        self.assertTrue(can_retry("vendor_prepare",1,False))
if __name__ == "__main__":
    unittest.main()
