"""Non-destructive delivery preflight. Never reads or prints credentials or file contents."""
import argparse
import fnmatch
from pathlib import Path,PurePosixPath
import shutil
import subprocess
import tempfile
import sys

ROOT=Path(__file__).resolve().parents[1]
RULES=(
    ".env",".env.*","!.env.example","secrets/",".venv/","venv/","__pycache__/","*.pyc",
    ".phase*_backups/",".demo_runtime/","*.log","*.dump","*.backup","*_TEST.zip",
    "BGV_Monitoring.pdf","BGV_Monitoring.xlsx","Fictional_Signed_BGV_Report.pdf",
)
PROBES=(".env",".env.local","secrets/gmail_token.json","secrets/gmail_credentials.json",
        "secrets/agent_link.key",".phase11_backups/example",".phase11_1_backups/example",
        ".venv/Scripts/python.exe","frontend/__pycache__/sample.pyc","demo.log","BGV_Monitoring.pdf")

def private_path(path):
    p=PurePosixPath(path.replace("\\","/"))
    parts=[x.casefold() for x in p.parts]
    name=parts[-1] if parts else ""
    if any(x in ("secrets",".venv","venv","__pycache__",".demo_runtime") or fnmatch.fnmatch(x,".phase*_backups") for x in parts):
        return True
    if name==".env" or (name.startswith(".env.") and name!=".env.example"):return True
    if name in ("gmail_credentials.json","gmail_token.json","agent_link.key","bgv_monitoring.pdf",
                "bgv_monitoring.xlsx","fictional_signed_bgv_report.pdf"):return True
    if name.endswith((".pyc",".log",".dump",".backup","_test.zip")):return True
    return False

def git(root,*args):
    return subprocess.run(["git","-C",str(root),*args],capture_output=True,check=False)

def add_ignore(root):
    p=Path(root)/".gitignore"
    old=p.read_text(encoding="utf-8-sig") if p.exists() else ""
    # Keep existing lines; append only missing rules. Existing tracked files remain tracked.
    missing=[x for x in RULES if x not in old.splitlines()]
    if not missing:
        print(".gitignore already contains the delivery rules.");return
    backup=Path(tempfile.mkdtemp(prefix="pwc_bgv_gitignore_backup_"))
    if p.exists():shutil.copy2(p,backup/".gitignore")
    revised=old.rstrip()+"\n\n# Fictional BGV delivery local artifacts\n"+"\n".join(missing)+"\n"
    tmp=p.with_name(".gitignore.delivery.tmp")
    tmp.write_text(revised,encoding="utf-8");tmp.replace(p)
    print("Appended missing ignore rules; original backup:",backup)

def check(root):
    if not shutil.which("git"):print("Git not found; install Git or skip repository check.");return 1
    repo=git(root,"rev-parse","--show-toplevel")
    if repo.returncode:
        print("No Git repository at project root. Nothing was pushed or initialized.");return 1
    actual=Path(repo.stdout.decode("utf-8",errors="replace").strip()).resolve()
    if actual!=Path(root).resolve():
        print("Project is inside a different Git repository. Check the intended project root.");return 1
    result=git(root,"ls-files","-z")
    if result.returncode:
        print("Unable to list tracked paths.");return 1
    tracked=[p.decode("utf-8",errors="replace") for p in result.stdout.split(b"\0") if p]
    flagged=[p for p in tracked if private_path(p)]
    missing=[]
    for p in PROBES:
        if git(root,"check-ignore","--no-index","-q","--",p).returncode:missing.append(p)
    print(f"Tracked paths inspected: {len(tracked)}")
    print(f"Private-looking tracked paths: {len(flagged)}")
    for p in flagged:print("  REVIEW:",p)
    print(f"Ignore checks missing: {len(missing)}")
    for p in missing:print("  NOT IGNORED:",p)
    if not flagged and not missing:print("PASS: current path and ignore checks.")
    print("This does NOT examine file contents, untracked files for secrets, prior history, remotes or actual data.")
    print("Review staged changes manually. Never push credentials, real candidate documents, exports or database backups.")
    return 1 if flagged or missing else 0

def main(argv=None):
    parser=argparse.ArgumentParser(description="Check Git tracking and ignore rules without altering project source.")
    parser.add_argument("--add-ignore",action="store_true",help="Append missing recommended rules with a backup; never untrack files.")
    args=parser.parse_args(argv)
    if not (ROOT/"backend/main.py").is_file():print("Run this from the existing BGV project.");return 1
    if args.add_ignore:add_ignore(ROOT)
    return check(ROOT)

if __name__=="__main__":raise SystemExit(main())
