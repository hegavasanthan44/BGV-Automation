"""Opt-in CC extension for Phase 5. No change for unconfigured cases."""
import os
from email_validator import validate_email
from fastapi import HTTPException
from backend.models.closure import ClosureCase, ClosureEmailCC
from backend.utils.gmail_service import test_recipient

def configured_inboxes():
    to = test_recipient()
    try:
        cc=validate_email(os.getenv("BGV_TEST_CC","").strip(),check_deliverability=False).normalized
    except Exception:
        raise ValueError("Set BGV_TEST_CC to a second inbox you control.")
    if cc.casefold()==to.casefold():
        raise ValueError("Use distinct owned test To and CC addresses.")
    return to,cc

def cc_for_case(db,cid,event):
    row=db.get(ClosureCase,cid)
    if not row:
        return None
    try:
        if row.revoked or configured_inboxes()!=(row.test_to,row.test_cc):
            raise ValueError("Phase 10 communication consent no longer matches configuration.")
    except ValueError as exc:
        raise HTTPException(409,str(exc))
    return row.test_cc if event in ("invitation","missing_reminder") else None

def record_cc(db,email_id,cc):
    if cc:
        db.add(ClosureEmailCC(email_id=email_id,cc=cc))
