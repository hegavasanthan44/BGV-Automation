"""Integrate Phase 10 into Phase 2–9 sources with backups, without touching database or .env."""
import ast
import re
import shutil
from pathlib import Path
from datetime import datetime,timezone

MARK="# PHASE10_INTEGRATION"
def once(s,old,new):
    if s.count(old)!=1:raise ValueError("Expected one integration anchor: "+repr(old[:100]))
    return s.replace(old,new,1)

def mark(s):
    return s.rstrip()+"\n"+MARK+"\n"

def patch(rel,s):
    if MARK in s:return s
    if rel=="backend/main.py":
        if "install_security(app)" not in s:raise ValueError("Phase 9 security must already be installed.")
        s+="\nfrom backend.routes import closure\napp.include_router(closure.router)\n"
    elif rel=="backend/utils/security_policy.py":
        s+="\nRULES += [\n"+'''
 ("GET",rf"/closure/cases/{ID}",OPS,"closure_read"),
 *[("POST",rf"/closure/cases/{ID}/"+suffix,OPS,"closure_"+suffix)
   for suffix in ("enable","approve","revoke","close")],
 ("GET",rf"/closure/cases/{ID}/report",OPS,"closure_report"),
 ("GET",r"/vendor-portal/session","vendor","vendor_session"),
 ("GET",r"/vendor-portal/package","vendor","vendor_package"),
 ("POST",r"/vendor-portal/item","vendor","vendor_item"),
 ("POST",r"/vendor-portal/signed-report","vendor","vendor_signed_report"),
]
'''
    elif rel=="backend/security_install.py":
        s=once(s,'            if roles=="candidate":','            if roles in ("candidate","vendor"):')
        s=once(s,'                if not token or token.startswith("staff_"):','                if (not token or token.startswith("staff_")\n                        or (roles=="vendor" and not token.startswith("vendor_"))\n                        or (roles=="candidate" and token.startswith("vendor_"))):')
        s=once(s,'A valid private candidate link is required.','A valid private access link is required.')
    elif rel=="backend/utils/email_content.py":
        s=once(s,'def preview_key(to, subject, body):\n    return digest([to, subject, body])',
            'def preview_key(to, subject, body, cc=None):\n    return digest([to, subject, body, cc] if cc else [to, subject, body])')
        s=once(s,'def build_raw_email(to, subject, body):','def build_raw_email(to, subject, body, cc=None):')
        s=once(s,'    msg["To"] = to','    msg["To"] = to\n    if cc:\n        msg["Cc"] = cc')
    elif rel=="backend/routes/email.py":
        s=once(s,'router = APIRouter(', 'from backend.utils.closure_cc import cc_for_case, record_cc\n\nrouter = APIRouter(')
        s=once(s,'    return {"recipient": recipient, "subject": subject, "body": body,\n            "fingerprint": preview_key(recipient, subject, body),',
             '    cc = cc_for_case(db, case_id, request.event)\n    return {"recipient": recipient, "cc": cc, "subject": subject, "body": body,\n            "fingerprint": preview_key(recipient, subject, body, cc),')
        s=once(s,'raw = build_raw_email(p["recipient"], p["subject"], p["body"])',
            'raw = build_raw_email(p["recipient"], p["subject"], p["body"], cc=p.get("cc"))')
        s=once(s,'        db.add(row)\n        db.commit()','        db.add(row)\n        db.flush()\n        record_cc(db, email_id, p.get("cc"))\n        db.commit()')
    elif rel=="frontend/email_panel.py":
        s=once(s,'            st.text("To: " + p["recipient"])','            st.text("To: " + p["recipient"])\n            if p.get("cc"):\n                st.text("CC: " + p["cc"])')
        s=s.replace("Messages go exclusively to the configured inbox you control, never the candidate or recruiter addresses in the case.",
            "Messages go only to approved owned test inboxes. Phase 10 cases may include an approved test CC. Never uses actual case addresses.")
    elif rel=="backend/routes/vendor.py":
        s=once(s,'    return case\n\ndef current_manifest',
            '    from backend.utils.closure_service import freeze_guard\n    freeze_guard(db, cid)\n    return case\n\ndef current_manifest')
    elif rel=="backend/routes/review.py":
        s=once(s,'    case, form = require_submission(db, case_id)\n    doc =',
            '    db.scalar(select(VerificationCase).where(VerificationCase.case_id == case_id).with_for_update())\n    from backend.utils.closure_service import freeze_guard\n    freeze_guard(db, case_id)\n    case, form = require_submission(db, case_id)\n    doc =')
    elif rel=="backend/routes/workflow.py":
        s=once(s,'    form = db.get(CandidateSubmission, case_id)\n    if form is None',
            '    from backend.utils.closure_service import freeze_guard\n    freeze_guard(db, case_id)\n    form = db.get(CandidateSubmission, case_id)\n    if form is None')
    elif rel=="scripts/run_agent.py":
        s=once(s,'from backend.utils.agent_service import tick, get_control','from backend.utils.agent_service import tick, get_control\nfrom backend.utils.closure_service import closure_tick')
        s=once(s,'                        tick(db)','                        tick(db)\n                        closure_tick(db)')
    elif rel=="frontend/app.py":
        if "# PHASE9_STAFF_GATE" not in s:raise ValueError("Install Phase 9 staff gate first.")
        tree=ast.parse(s)
        nav=[n for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute)
             and n.func.attr=="radio" and n.args and isinstance(n.args[0],ast.Constant) and n.args[0].value=="Navigation"]
        if len(nav)!=1 or len(nav[0].args)<2 or not isinstance(nav[0].args[1],(ast.List,ast.Tuple)):
            raise ValueError("Expected a Navigation radio with literal list/tuple.")
        values=nav[0].args[1]
        # Insert just before closing bracket; preserve all prior pages, layout and imports.
        lines=s.splitlines(keepends=True)
        line=values.end_lineno-1
        pos=len(lines[line].encode()[:values.end_col_offset-1].decode())
        prefix=lines[line][:pos]
        # Handle trailing comma syntax as well as an inline list.
        sep="" if (s[:sum(len(x) for x in lines[:line])+pos].rstrip().endswith(",")) else ","
        lines[line]=prefix+sep+' "Vendor Closure"'+lines[line][pos:]
        s="".join(lines)
        match=re.search(r'(?m)^( +)elif page == ["\']View BGV Cases["\']:',s)
        if not match:raise ValueError("Expected View BGV Cases navigation branch.")
        indent=match.group(1)
        s=s[:match.start()]+indent+'elif page == "Vendor Closure":\n'+indent+'    from closure_panel import render_closure_panel\n'+indent+'    render_closure_panel()\n\n'+s[match.start():]
    elif rel=="backend/utils/monitoring_metrics.py":
        s=once(s,'"Handoff recorded", "Vendor response received"]','"Handoff recorded", "Vendor response received", "BGV completed"]')
        s=once(s,'        stage = derive_stage(submitted,current,h,latest)',
            '        stage = STAGES[6] if c["stored_case_status"] == "Completed" else derive_stage(submitted,current,h,latest)')
        s=once(s,'"handoffs_recorded":stages[STAGES[4]]+stages[STAGES[5]],"vendor_response_cases":stages[STAGES[5]],',
            '"handoffs_recorded":stages[STAGES[4]]+stages[STAGES[5]]+stages[STAGES[6]],"vendor_response_cases":stages[STAGES[5]]+stages[STAGES[6]],\n      "completed_cases":stages[STAGES[6]],')
    elif rel=="backend/utils/monitoring_export.py":
        s=once(s,'"handoffs_recorded":"Recorded manual handoffs","vendor_response_cases":"Cases with vendor response",',
            '"handoffs_recorded":"Recorded handoffs","vendor_response_cases":"Cases with vendor response","completed_cases":"Completed fictional BGV cases",')
    else:raise ValueError("Unexpected integration file")
    s=mark(s)
    ast.parse(s,feature_version=(3,10))
    return s

FILES=["backend/main.py","backend/utils/security_policy.py","backend/security_install.py",
       "backend/utils/email_content.py","backend/routes/email.py","frontend/email_panel.py",
       "backend/routes/vendor.py","backend/routes/review.py","backend/routes/workflow.py",
       "scripts/run_agent.py","frontend/app.py","backend/utils/monitoring_metrics.py","backend/utils/monitoring_export.py"]

def main():
    root=Path.cwd()
    # Plan all changes, validate every file before writing any.
    changes={}
    for rel in FILES:
        path=root/rel
        if not path.is_file():raise SystemExit("Missing: "+rel+". Run from project root; install Phases 1–9 first.")
        old=path.read_text(encoding="utf-8-sig")
        try:new=patch(rel,old)
        except (ValueError,SyntaxError,UnicodeError) as e:raise SystemExit(rel+": "+str(e)+"\nNo integration edits applied.")
        if new!=old:changes[rel]=new
    ignore=root/".gitignore"
    old=ignore.read_text(encoding="utf-8-sig") if ignore.exists() else ""
    rules=[".phase10_backups/","secrets/",".env","*_TEST.zip","Fictional_Signed_BGV_Report.pdf"]
    missing=[r for r in rules if r not in old.splitlines()]
    if missing:changes[".gitignore"]=old.rstrip()+"\n\n# Phase 10 local artifacts\n"+"\n".join(missing)+"\n"
    if not changes:print("Phase 10 already integrated.");return
    backup=root/".phase10_backups"/datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    for rel in changes:
        p=root/rel
        if p.exists():
            dst=backup/rel;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,dst)
    written=[]
    try:
        for rel,new in changes.items():
            p=root/rel;tmp=p.with_name(p.name+".phase10.tmp")
            tmp.write_text(new,encoding="utf-8");tmp.replace(p);written.append(rel)
    except OSError:
        for rel in reversed(written):
            p=root/rel;orig=backup/rel
            if orig.exists():shutil.copy2(orig,p)
            else:p.unlink(missing_ok=True)
        raise
    print("Phase 10 integration completed:")
    for rel in changes:print(" -",rel)
    print("Private backup:",backup.relative_to(root))
if __name__=="__main__":main()
