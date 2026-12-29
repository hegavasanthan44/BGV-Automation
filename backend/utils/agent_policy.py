"""Pure orchestration policy. No network, database or verification decisions."""
import hashlib
import hmac
import json
from base64 import urlsafe_b64encode
from datetime import timedelta

def stable_key(case_id, action, context):
    raw = json.dumps([case_id, action, context], sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()

def managed_token(secret, case_id, nonce):
    if len(secret) < 32:
        raise ValueError("Agent link secret is missing or too short.")
    return urlsafe_b64encode(hmac.digest(secret, f"bgv-agent:v1:{case_id}:{nonce}".encode(), "sha256")).decode().rstrip("=")

def plan(s):
    """Return eligible actions and their idempotency contexts; only enrolled cases arrive here."""
    if not s["enabled"] or s["handed_off"]:
        return []
    tasks = []
    if s["submitted"]:
        if not s["current_run"]:
            tasks.append(("workflow", s["workflow_context"]))
        else:
            if s["email_allowed"]:
                tasks.append(("review_notice", s["review_key"]))
            if not s["vendor_current"]:
                tasks.append(("vendor_prepare", s["current_run"]))
    elif s["email_allowed"] and s["managed_link_valid"]:
        tasks.append(("invitation", s["invitation_key"]))
        if (s.get("reminder_limit") is None or s.get("reminder_count", 0) < s["reminder_limit"]) and s["invitation_sent_at"] and s["missing"] and (
                s["now"] >= max(s["invitation_sent_at"], s.get("last_reminder_at") or s["invitation_sent_at"]) + timedelta(minutes=s["reminder_minutes"])):
            tasks.append(("missing_reminder", s["reminder_key"]))
    return tasks

def can_retry(action, attempts, gemini_allowed):
    # Email and any potentially external Gemini call are never blindly replayed.
    return attempts < 2 and (action == "vendor_prepare" or (action == "workflow" and not gemini_allowed))
