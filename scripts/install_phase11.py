"""Idempotent Phase 11 integration. Validate all edits before writing. Back up existing sources."""
import ast
import re
import shutil
from pathlib import Path
from datetime import datetime,timezone

MARK="# PHASE11_INTEGRATION"

def once(s,old,new):
    if s.count(old)!=1:raise ValueError("Expected exactly one anchor: "+repr(old[:100]))
    return s.replace(old,new,1)

def patch(rel,s):
    if MARK in s:return s
    if rel=="backend/main.py":
        if "app.include_router(closure.router)" not in s:raise ValueError("Install Phase 10 first.")
        s+="\nfrom backend.routes import correction\napp.include_router(correction.router)\n"
    elif rel=="backend/utils/security_policy.py":
        if "/vendor-portal/session" not in s:raise ValueError("Install Phase 10 security policy first.")
        s+='''\nRULES += [
 ("GET",rf"/corrections/cases/{ID}",OPS,"correction_read"),
 ("POST",rf"/corrections/cases/{ID}/request",OPS,"correction_request"),
 ("GET",r"/correction-portal/session","correction","correction_session"),
 ("POST",r"/correction-portal/replacement","correction","correction_replacement"),
]\n'''
    elif rel=="backend/security_install.py":
        s=once(s,'if roles in ("candidate","vendor"):','if roles in ("candidate","vendor","correction"):')
        s=once(s,'or (roles=="candidate" and token.startswith("vendor_"))):',
                'or (roles=="correction" and not token.startswith("correction_"))\n                        or (roles=="candidate" and token.startswith(("vendor_","correction_")))):')
    elif rel=="backend/utils/closure_service.py":
        s=once(s,'def freeze_guard(db,cid):\n    row=db.get(ClosureCase,cid)',
              'def freeze_guard(db,cid):\n    from backend.utils.correction_guard import active_correction\n    if active_correction(db,cid):\n        raise HTTPException(409,"Phase 11 correction is pending; review and package changes are paused.")\n    row=db.get(ClosureCase,cid)')
    elif rel=="backend/routes/vendor.py":
        s=once(s,"def case_lock(db, cid):","def case_lock(db, cid, allow_phase11_prepare=False):")
        s=once(s,"    freeze_guard(db, cid)\n    return case",
              "    freeze_guard(db, cid)\n    if not allow_phase11_prepare:\n        from backend.utils.correction_guard import guard_legacy_handoff\n        guard_legacy_handoff(db,cid)\n    return case")
        s=once(s,"def prepare(cid: str, req: Confirm, db: Session = Depends(get_db)):\n    guard(req.synthetic_only)\n    case = case_lock(db, cid)",
              "def prepare(cid: str, req: Confirm, db: Session = Depends(get_db)):\n    guard(req.synthetic_only)\n    case = case_lock(db, cid, allow_phase11_prepare=True)")
    elif rel=="backend/utils/agent_service.py":
        s=once(s,'def snapshot(db, enrollment):\n    cid = enrollment.case_id',
            'def snapshot(db, enrollment):\n    cid = enrollment.case_id\n    from backend.utils.correction_guard import active_correction\n    if active_correction(db,cid):\n        return [], None')
    elif rel=="scripts/run_agent.py":
        s=once(s,'from backend.utils.closure_service import closure_tick','from backend.utils.closure_service import closure_tick\nfrom backend.utils.correction_service import correction_tick')
        s=once(s,'                        closure_tick(db)','                        closure_tick(db)\n                        correction_tick(db)')
    elif rel=="backend/routes/closure.py":
        s=once(s,'from backend.utils.closure_cc import configured_inboxes','from backend.utils.closure_cc import configured_inboxes\nfrom backend.utils.correction_guard import active_correction')
        s=once(s,'    h=db.get(VendorHandoff,cid)\n    data={"config":config()', '    h=db.get(VendorHandoff,cid)\n    package_current=False\n    if h:\n        try:vendor.fresh(db,case,h,h.fingerprint);package_current=True\n        except HTTPException:pass\n    data={"config":config()')
        s=once(s,'data={"config":config(),"enabled":bool(row),"case_id":cid,"overall_status":case.overall_status,',
                'data={"config":config(),"enabled":bool(row),"case_id":cid,"overall_status":case.overall_status,\n          "correction_pending":bool(active_correction(db,cid)),"package_current":package_current,')
    elif rel=="frontend/closure_panel.py":
        s=once(s,'import requests\n','import requests\nfrom classification_display import display_observation\n')
        s=once(s,'                        st.json(i["ai_observation"])','                        display_observation(st,i["ai_observation"])')
        s=once(s,'if manifest and p["handoff_stage"] in ("Prepared","Approved"):','if manifest and p["handoff_stage"] in ("Prepared","Approved") and p.get("package_current"):')
        s=once(s,'        elif p["revoked"]:\n            st.error("Sharing revoked. Evidence retained; use a new fictional case.")',
             '        elif p.get("correction_pending"):\n            st.warning("Correction pending. Old vendor access revoked; open Document Corrections for history.")\n        elif p["revoked"]:\n            st.error("Sharing revoked. Evidence retained; use a new fictional case.")')
    elif rel=="frontend/vendor_app.py":
        s=once(s,'import requests\n','import requests\nfrom classification_display import display_observation\n')
        s=once(s,'st.write("Provider:",i["provider"]);st.json(i["ai_observation"])',
             'st.write("Provider:",i["provider"]);display_observation(st,i["ai_observation"])')
    elif rel=="frontend/app.py":
        if "Vendor Closure" not in s:raise ValueError("Phase 10 Vendor Closure navigation missing.")
        tree=ast.parse(s)
        nav=[n for n in ast.walk(tree) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute)
            and n.func.attr=="radio" and n.args and isinstance(n.args[0],ast.Constant) and n.args[0].value=="Navigation"]
        if len(nav)!=1 or len(nav[0].args)<2 or not isinstance(nav[0].args[1],(ast.List,ast.Tuple)):
            raise ValueError("Expected existing Navigation radio with literal options.")
        values=nav[0].args[1];lines=s.splitlines(keepends=True);line=values.end_lineno-1
        pos=len(lines[line].encode()[:values.end_col_offset-1].decode())
        prefix=lines[line][:pos]
        sep="" if s[:sum(len(x) for x in lines[:line])+pos].rstrip().endswith(",") else ","
        lines[line]=prefix+sep+' "Document Corrections"'+lines[line][pos:];s="".join(lines)
        m=re.search(r'(?m)^( +)elif page == ["\']Vendor Closure["\']:',s)
        if not m:raise ValueError("Vendor Closure navigation branch missing.")
        indent=m.group(1)
        s=s[:m.start()]+indent+'elif page == "Document Corrections":\n'+indent+'    from correction_panel import render_correction_panel\n'+indent+'    render_correction_panel()\n\n'+s[m.start():]
    elif rel=="backend/utils/monitoring_metrics.py":
        s=once(s,'"Vendor response received", "BGV completed"]','"Vendor response received", "BGV completed", "Correction requested"]')
        s=once(s,'stage = STAGES[6] if c["stored_case_status"] == "Completed" else derive_stage(submitted,current,h,latest)',
               'stage = STAGES[7] if c["stored_case_status"] == "Correction requested" else STAGES[6] if c["stored_case_status"] == "Completed" else derive_stage(submitted,current,h,latest)')
        s=once(s,'"completed_cases":stages[STAGES[6]],','"completed_cases":stages[STAGES[6]],"correction_cases":stages[STAGES[7]],')
    elif rel=="backend/utils/monitoring_export.py":
        s=once(s,'"completed_cases":"Completed fictional BGV cases",','"completed_cases":"Completed fictional BGV cases","correction_cases":"Correction requested",')
    elif rel=="frontend/review_app.py":
        s=once(s,'st.write("Label observation:", result["type_observation"])',
             'st.write("Label observation:", ("Unknown — manual inspection required" if result["type_observation"]=="Unknown" else "Mismatch — manual inspection required" if result["type_observation"]=="Different label" else "Match — category only"))')
    elif rel=="frontend/workflow_panel.py":
        s=once(s,'"Differences": ", ".join((["Category"] if d["label_differs"] else []) + d["differing_fields"]) or "None reported",',
             '"Category": ("Unknown — inspect" if not d.get("suggested_type") or d["suggested_type"]=="Unknown" else "Mismatch" if d["label_differs"] else "Match — category only"),\n              "Differences": ", ".join((["Category"] if d["label_differs"] else []) + d["differing_fields"]) or "None reported",')
    else:raise ValueError("Unknown file")
    s=s.rstrip()+"\n"+MARK+"\n"
    ast.parse(s,feature_version=(3,10))
    return s

FILES=["backend/main.py","backend/utils/security_policy.py","backend/security_install.py",
       "backend/utils/closure_service.py","backend/routes/vendor.py","backend/utils/agent_service.py","scripts/run_agent.py",
       "backend/routes/closure.py","frontend/closure_panel.py","frontend/vendor_app.py","frontend/app.py",
       "backend/utils/monitoring_metrics.py","backend/utils/monitoring_export.py",
       "frontend/review_app.py","frontend/workflow_panel.py"]
OPTIONAL={"frontend/review_app.py","frontend/workflow_panel.py"}

def main():
    root=Path.cwd();changes={}
    for rel in FILES:
        p=root/rel
        if not p.is_file():raise SystemExit("Missing "+rel+"; run from project root with Phases 1–10 installed.")
        old=p.read_text(encoding="utf-8-sig")
        try:new=patch(rel,old)
        except (ValueError,SyntaxError,UnicodeError) as exc:
            if rel in OPTIONAL:
                print("Optional older dashboard display not changed:",rel,"(customized layout)")
                continue
            raise SystemExit(rel+": "+str(exc)+"\nNo source integration edits applied.")
        if old!=new:changes[rel]=new
    p=root/".gitignore";old=p.read_text(encoding="utf-8-sig") if p.exists() else ""
    missing=[r for r in (".phase11_backups/","secrets/",".env") if r not in old.splitlines()]
    if missing:changes[".gitignore"]=old.rstrip()+"\n\n# Phase 11 local files\n"+"\n".join(missing)+"\n"
    if not changes:print("Phase 11 already integrated.");return
    backup=root/".phase11_backups"/datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    for rel in changes:
        p=root/rel
        if p.exists():
            dst=backup/rel;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,dst)
    written=[]
    try:
        for rel,new in changes.items():
            p=root/rel;tmp=p.with_name(p.name+".phase11.tmp")
            tmp.write_text(new,encoding="utf-8");tmp.replace(p);written.append(rel)
    except OSError:
        for rel in reversed(written):
            old=backup/rel;p=root/rel
            if old.exists():shutil.copy2(old,p)
            else:p.unlink(missing_ok=True)
        raise
    print("Phase 11 integrated:")
    for rel in changes:print(" -",rel)
    print("Private backup:",backup.relative_to(root))
if __name__=="__main__":main()
