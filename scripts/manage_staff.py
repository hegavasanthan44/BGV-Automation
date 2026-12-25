"""Trusted local operator CLI. No passwords in command arguments or logs."""
import argparse
import getpass
import re
from uuid import uuid4
from dotenv import load_dotenv
load_dotenv()
from sqlalchemy import select,update
from sqlalchemy.orm import Session
from backend.database import engine
from backend.models.security import StaffAccount,StaffSession,SecurityEvent
from backend.utils.security_policy import ROLES,password_hash
from backend.utils.security_service import audit_row

def username_value(raw):
    name=raw.strip().casefold()
    if not re.fullmatch(r"[a-z0-9][a-z0-9_.-]{2,63}",name):
        raise ValueError("Use 3–64 letters, digits, dots, underscores or hyphens.")
    return name

def prompt_hash():
    p=getpass.getpass("New password (14+ characters): ")
    q=getpass.getpass("Repeat password: ")
    if p!=q:raise ValueError("Passwords do not match.")
    return password_hash(p)

def main():
    parser=argparse.ArgumentParser(description="Local staff account administration")
    sub=parser.add_subparsers(dest="action",required=True)
    c=sub.add_parser("create");c.add_argument("--username",required=True);c.add_argument("--role",required=True,choices=ROLES)
    for action in ("reset-password","disable","enable","revoke"):
        p=sub.add_parser(action);p.add_argument("--username",required=True)
    sub.add_parser("list")
    args=parser.parse_args()
    with Session(engine) as db:
        if args.action=="list":
            for user in db.scalars(select(StaffAccount).order_by(StaffAccount.username)):
                print(user.username,user.role,"enabled" if user.active else "disabled")
            return
        try:name=username_value(args.username)
        except ValueError as e:raise SystemExit(str(e))
        user=db.scalar(select(StaffAccount).where(StaffAccount.username==name).with_for_update())
        if args.action=="create":
            if user:raise SystemExit("Username already exists; use reset-password if needed.")
            try:encoded=prompt_hash()
            except ValueError as e:raise SystemExit(str(e))
            user=StaffAccount(staff_id=str(uuid4()),username=name,role=args.role,password_hash=encoded,active=True,failed_attempts=0)
            db.add(user);db.flush()
        else:
            if not user:raise SystemExit("Unknown staff account.")
            if args.action=="reset-password":
                try:user.password_hash=prompt_hash()
                except ValueError as e:raise SystemExit(str(e))
                user.failed_attempts=0;user.locked_until=None
            elif args.action=="disable":user.active=False
            elif args.action=="enable":
                user.active=True;user.failed_attempts=0;user.locked_until=None
            db.execute(update(StaffSession).where(StaffSession.staff_id==user.staff_id).values(revoked=True))
        audit_row(db,"staff_cli_"+args.action,"allowed",200,user.staff_id,"local-operator")
        db.commit()
        print("Staff account action completed:",args.action,name)

if __name__=="__main__":main()
