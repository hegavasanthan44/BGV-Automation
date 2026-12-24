"""OAuth credentials live in a private local folder, never in the database."""
import os
from pathlib import Path
from threading import Lock

SCOPES = ["https://www.googleapis.com/auth/gmail.send"]
ROOT = Path(__file__).resolve().parents[2]
TOKEN_LOCK = Lock()

def credentials_path():
    return ROOT / "secrets" / "gmail_credentials.json"

def token_path():
    return ROOT / "secrets" / "gmail_token.json"

def save_token(creds):
    path = token_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(creds.to_json(), encoding="utf-8")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    tmp.replace(path)

def test_recipient():
    from email_validator import validate_email
    configured = os.getenv("GMAIL_TEST_RECIPIENT", "").strip()
    if not configured:
        raise ValueError("Set GMAIL_TEST_RECIPIENT to an inbox you control in .env and restart FastAPI.")
    try:
        return validate_email(configured, check_deliverability=False).normalized
    except Exception:
        raise ValueError("GMAIL_TEST_RECIPIENT must be exactly one valid email address.")

def sending_enabled():
    return os.getenv("GMAIL_ENABLE_SEND", "false").strip().lower() == "true"

def get_service():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    with TOKEN_LOCK:
        path = token_path()
        if not path.is_file():
            raise ValueError("Complete the local Gmail OAuth setup first.")
        creds = Credentials.from_authorized_user_file(str(path), SCOPES)
        if not creds.valid and creds.refresh_token:
            creds.refresh(Request())
            save_token(creds)
        if not creds.valid:
            raise ValueError("Gmail authorization expired. Run the OAuth setup again.")
    return build("gmail", "v1", credentials=creds, cache_discovery=False)

def deliver(service, raw):
    # No automatic retries: a timed-out send could already have been accepted.
    result = service.users().messages().send(userId="me", body={"raw": raw}).execute(num_retries=0)
    if not result.get("id"):
        raise RuntimeError("Gmail returned no message identifier.")
    return result["id"]
