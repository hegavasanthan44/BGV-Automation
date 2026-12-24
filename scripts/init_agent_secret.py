"""Create a private key for managed candidate links. Never print or overwrite it."""
import os
import secrets
from pathlib import Path

def main():
    path = Path(__file__).resolve().parents[1] / "secrets" / "agent_link.key"
    path.parent.mkdir(exist_ok=True)
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        print("Agent link key already exists. Keeping it unchanged.")
        return
    with os.fdopen(fd, "wb") as file:
        file.write(secrets.token_bytes(32))
    print("Private agent link key saved. Keep the secrets folder out of Git.")

if __name__ == "__main__":
    main()
