"""Authorize a test Gmail account; no email is sent by this script."""
from google_auth_oauthlib.flow import InstalledAppFlow
from backend.utils.gmail_service import SCOPES, credentials_path, save_token

def main():
    path = credentials_path()
    if not path.exists():
        print("Save your Desktop OAuth client JSON in secrets/gmail_credentials.json first.")
        return 1
    try:
        flow = InstalledAppFlow.from_client_secrets_file(str(path), SCOPES)
        credentials = flow.run_local_server(host="127.0.0.1", port=0,
                                            access_type="offline", prompt="consent")
        save_token(credentials)
    except Exception as exc:
        print("Authorization failed:", type(exc).__name__)
        print("Check your Google Cloud OAuth test users, client type and Gmail API setup.")
        return 1
    print("Gmail send-only authorization saved privately. No email sent.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
