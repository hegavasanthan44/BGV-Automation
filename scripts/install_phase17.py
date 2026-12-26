"""Preflight and additive integration for Phase 17."""
import argparse
import ast
import shutil
from pathlib import Path
from datetime import datetime,timezone
MARK="# PHASE17_INTEGRATION"

def once(s,a,b):
    if s.count(a)!=1:raise ValueError("Expected one source anchor: "+a[:100])
    return s.replace(a,b,1)

def patch(rel,s):
    if MARK in s:return s
    if rel=="backend/utils/correction_service.py":
        s=once(s,'    h=vendor.get_row(db,case.case_id)\n    if h.fingerprint!=r.prior_snapshot', '''    if r.prior_snapshot.get("phase17"):
        raise HTTPException(400,"This link requires a form field revision.")
    h=vendor.get_row(db,case.case_id)
    if h.fingerprint!=r.prior_snapshot''')
        s=once(s,'    subject="[BGV TEST] Document correction requested"','''    form_revision=bool(r.prior_snapshot.get("phase17"))
    subject="[BGV TEST] Form field correction requested" if form_revision else "[BGV TEST] Document correction requested"''')
        s=once(s,'+"Case: "+cid+"\\nPlease review the requested correction and upload a replacement dummy file.\\n"',
            '+"Case: "+cid+("\\nPlease inspect and revise the authorized fictional form field.\\n" if form_revision else "\\nPlease review the requested correction and upload a replacement dummy file.\\n")')
    elif rel=="backend/routes/correction.py":
        s=once(s,'from backend.utils.discrepancy_service import history_comparison',
            'from backend.utils.discrepancy_service import history_comparison\nfrom backend.utils import form_revision_service as fr')
        s=once(s,'    document_id:str=Field(max_length=36)',
            '    document_id:str | None=Field(default=None,max_length=36)\n    form_field:str | None=Field(default=None,max_length=40)\n    form_digest:str | None=Field(default=None,min_length=64,max_length=64)')
        s=once(s,'            "comparison":history_comparison(r,current_results)})',
            '            "comparison":None if fr.is_form(r) else history_comparison(r,current_results),\n            "form_revision":fr.history(r) if fr.is_form(r) else None})')
        s=once(s,'            "documents":documents,"history":history}',
               '            "documents":documents,"history":history,"form_revision":fr.option_data(db,cid)}')
        s=once(s,'    rid=service.request_correction(db,cid,req.document_id,req.fingerprint,req.reason,',
            '''    if req.form_field is not None:
        if req.document_id is not None or not req.form_digest:
            raise HTTPException(400,"Select exactly one form field revision.")
        rid=fr.request_form(db,cid,req.form_field,req.fingerprint,req.form_digest,req.reason,http_request.state.staff["username"])
        return {"request_id":rid,"message":"Form correction authorized; agent will send test email."}
    if not req.document_id or req.form_digest is not None:
        raise HTTPException(400,"Select one document.")
    rid=service.request_correction(db,cid,req.document_id,req.fingerprint,req.reason,''')
        s=once(s,'    return {"case_id":case.case_id,"document_type":r.document_type,"original_filename":r.original_filename,',
            '''    extra=fr.portal_data(db,case,r) if fr.is_form(r) else {"kind":"document"}
    return {**extra,"case_id":case.case_id,"document_type":r.document_type,"original_filename":r.original_filename,''')
        s=once(s,'def replacement(file:UploadFile=File(...),synthetic_only:bool=Form(False),',
            'def replacement(file:UploadFile | None=File(None),synthetic_only:bool=Form(False),\n                form_value:str | None=Form(None),')
        s=once(s,'        new=service.replace_document(db,case,row,r,file.filename,file.file.read(MAX_BYTES+1))',
            '''        if fr.is_form(r):
            if file is not None or form_value is None:
                raise HTTPException(400,"Submit only the authorized fictional form value.")
            fr.submit_form(db,case,row,r,form_value)
            return {"message":"Form revision received. Private link closed; agent will reanalyse."}
        if file is None or form_value is not None:
            raise HTTPException(400,"Submit only a replacement file.")
        new=service.replace_document(db,case,row,r,file.filename,file.file.read(MAX_BYTES+1))''')
        s=once(s,'    finally:file.file.close()','    finally:\n        if file is not None:file.file.close()')
    elif rel=="backend/routes/workflow.py":
        s=once(s,'        db.commit()\n        return {"run_id": run_id', '''        from backend.utils.form_revision_service import capture_workflow
        capture_workflow(db,case_id,form.form_data,run_id,created)
        db.commit()
        return {"run_id": run_id''')
        if 'freeze_guard(db, case_id)' not in s:
            s=once(s,'    form = db.get(CandidateSubmission, case_id)\n    if form is None',
                '    from backend.utils.closure_service import freeze_guard\n    freeze_guard(db, case_id)\n    form = db.get(CandidateSubmission, case_id)\n    if form is None')
    elif rel=="backend/routes/review.py":
        if 'freeze_guard(db, case_id)' not in s:
            s=once(s,'    case, form = require_submission(db, case_id)\n    doc =',
                '    from backend.utils.closure_service import freeze_guard\n    freeze_guard(db, case_id)\n    case, form = require_submission(db, case_id)\n    doc =')
    elif rel=="backend/utils/closure_service.py":
        if 'if active_correction(db,cid):' not in s:
            s=once(s,'def freeze_guard(db,cid):\n    row=db.get(ClosureCase,cid)',
                'def freeze_guard(db,cid):\n    from backend.utils.correction_guard import active_correction\n    if active_correction(db,cid):\n        raise HTTPException(409,"Correction pending; review and package changes are paused.")\n    row=db.get(ClosureCase,cid)')
    elif rel=="backend/utils/agent_service.py":
        if 'if active_correction(db,cid):' not in s:
            s=once(s,'def snapshot(db, enrollment):\n    cid = enrollment.case_id',
                'def snapshot(db, enrollment):\n    cid = enrollment.case_id\n    from backend.utils.correction_guard import active_correction\n    if active_correction(db,cid):\n        return [], None')
        # Make old reports stale even if reviews are refreshed individually.
        s=once(s,'    current = bool(latest and sorted(','    current = bool(latest and sub.updated_at <= latest.created_at and sorted(')
    elif rel=="backend/routes/vendor.py":
        s=once(s,'    if run is None:\n        raise HTTPException(409, "Run the LangGraph document review first.")',
            '    if run is None or sub.updated_at > run.created_at:\n        raise HTTPException(409, "Run a fresh LangGraph document review for the current submission first.")')
    elif rel=="frontend/correction_panel.py":
        s=once(s,'from discrepancy_panel import','from form_revision_panel import render_form_revision\nfrom discrepancy_panel import')
        s=once(s,'        st.subheader("Correction history")',
            '        render_form_revision(st,p,cid,path,staff_post)\n        p={**p,"history":[r for r in p["history"] if not r.get("form_revision")]}\n        st.subheader("Document correction history")')
        s=once(s,'if k!="comparison"','if k not in ("comparison","form_revision")')
    elif rel=="frontend/correction_app.py":
        s=once(s,'st.title("Candidate Document Correction")','st.title("Candidate Correction Portal")')
        s=once(s,'Private session")','Private session (document or form field)")')
        s=once(s,'    st.write("Original file:",p["original_filename"])','    if p.get("kind")!="form":st.write("Original file:",p["original_filename"])')
        s=once(s,'    file=st.file_uploader(','''    if p.get("kind")=="form":
        st.write("Authorized field:",p["field_label"])
        st.write("Saved form value:",p["saved_value"])
        value=st.text_input("Correct fictional value",value=p["saved_value"],max_chars=1000)
        ok=st.checkbox("I confirm this fictional correction is accurate and changes only the authorized field.")
        if st.button("Submit form correction",disabled=not(ok and value.strip() and value.strip()!=p["saved_value"]),type="primary"):
            call("POST","/replacement",data={"synthetic_only":"true","form_value":value})
            st.session_state.clear();st.session_state["correction_completed"]=True;st.rerun()
        st.stop()
    file=st.file_uploader(''')
        s=once(s,'Replacement received. The test agent','Correction received. The test agent')
    else:raise ValueError(rel)
    s=s.rstrip()+"\n"+MARK+"\n";ast.parse(s,feature_version=(3,10));return s
FILES=["backend/utils/correction_service.py","backend/routes/correction.py","backend/routes/workflow.py","backend/routes/review.py",
       "backend/utils/closure_service.py","backend/utils/agent_service.py","backend/routes/vendor.py","frontend/correction_panel.py","frontend/correction_app.py"]
def plan(root):
    for rel in ("backend/utils/form_revision_policy.py","backend/utils/form_revision_service.py","frontend/form_revision_panel.py"):
        if not (root/rel).is_file():raise ValueError("Merge archive first: "+rel)
    for rel in ("backend/routes/correction.py","backend/routes/workflow.py","frontend/correction_panel.py"):
        if "# PHASE16_INTEGRATION" not in (root/rel).read_text(encoding="utf-8-sig"):raise ValueError("Install Phase 16 first: "+rel)
    changes={}
    for rel in FILES:
        try:
            old=(root/rel).read_text(encoding="utf-8-sig");new=patch(rel,old)
        except (OSError,ValueError,SyntaxError) as exc:raise ValueError(rel+": "+str(exc)) from exc
        if old!=new:changes[rel]=new
    p=root/".gitignore";old=p.read_text(encoding="utf-8-sig") if p.exists() else ""
    if ".phase17_backups/" not in old.splitlines():changes[".gitignore"]=old.rstrip()+"\n.phase17_backups/\n"
    return changes
def main():
    parser=argparse.ArgumentParser();parser.add_argument("--check",action="store_true");a=parser.parse_args();root=Path.cwd()
    try:changes=plan(root)
    except (OSError,ValueError) as e:raise SystemExit(str(e)+"\nNo integration edits applied.")
    if a.check:print("Phase 17 preflight passed; planned edits:",len(changes));return
    if not changes:print("Phase 17 already integrated.");return
    backup=root/".phase17_backups"/datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    for rel in changes:
        p=root/rel
        if p.exists():
            dst=backup/rel;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,dst)
    written=[]
    try:
        for rel,new in changes.items():
            p=root/rel;temp=p.with_name(p.name+".phase17.tmp");temp.write_text(new,encoding="utf-8");temp.replace(p);written.append(rel)
    except OSError:
        for rel in reversed(written):
            original=backup/rel
            if original.exists():shutil.copy2(original,root/rel)
            else:(root/rel).unlink(missing_ok=True)
        raise
    print("Phase 17 integrated; private backup:",backup.relative_to(root))
if __name__=="__main__":main()
