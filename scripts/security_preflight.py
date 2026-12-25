"""Local repository checks; never print secret values or modify Git."""
from pathlib import Path
import subprocess

def main():
    try:
        tracked=subprocess.run(["git","ls-files","-z"],capture_output=True,check=True).stdout.decode().split("\0")
    except (OSError,subprocess.CalledProcessError):
        print("Git repository check unavailable; inspect .gitignore manually.");return
    bad=[p for p in tracked if p==".env" or p.startswith(("secrets/",".phase9_backups/"))
         or p.endswith(("gmail_credentials.json","gmail_token.json","agent_link.key"))]
    if bad:
        print("WARNING: private files are tracked. Stop sharing/pushing and consult your repository administrator about cleanup and credential rotation.")
        for path in bad:print(" -",path)
    else:print("PASS: no obvious tracked private config or secret files.")
    for p in (".env","secrets/gmail_token.json","secrets/agent_link.key",".phase9_backups/example"):
        result=subprocess.run(["git","check-ignore","-q","--",p])
        print("Ignored:" if result.returncode==0 else "CHECK IGNORE:",p)
    print("This checks current tracked paths only; it cannot certify credential absence from Git history or file contents.")

if __name__=="__main__":main()
