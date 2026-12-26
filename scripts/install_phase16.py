"""Phase 16 source integration with preflight, private backups and no schema migration."""
import argparse
import ast
import shutil
from datetime import datetime,timezone
from pathlib import Path
from scripts.install_phase12 import imports,once
MARK="# PHASE16_INTEGRATION"

def patch(rel,s):
    if MARK in s:return s
    if rel=="backend/utils/correction_service.py":
        s=imports(s,"from backend.utils.discrepancy_policy import review_digest,document_discrepancy,summarize_review,VERSION")
        s=once(s,'def request_correction(db,cid,document_id,expected,reason,actor):',
                 'def request_correction(db,cid,document_id,expected,reason,actor,review_digest_expected=None):')
        s=once(s,'    rev=db.get(DocumentReview,document_id)\n    rid=str(uuid4())',
        '''    rev=db.get(DocumentReview,document_id)
    reviewed=rev.result if rev else None
    if review_digest_expected is not None and review_digest(reviewed)!=review_digest_expected:
        raise HTTPException(409,"Review changed; refresh and explicitly authorize the current observation.")
    draft=document_discrepancy(reviewed,d.document_type)
    rid=str(uuid4())''')
        s=once(s,'    request=DocumentCorrection(request_id=rid,case_id=cid,state="Requested",reason=reason,',
        '''    prior["phase16"]={"version":VERSION,"before":summarize_review(reviewed,d.document_type),
                      "draft":draft["draft"],"draft_kind":draft["kind"],
                      "reason_matches_draft":reason==draft["draft"],"review_digest":draft["review_digest"]}
    request=DocumentCorrection(request_id=rid,case_id=cid,state="Requested",reason=reason,''')
    elif rel=="backend/routes/correction.py":
        s=imports(s,"from backend.utils.discrepancy_policy import document_discrepancy\nfrom backend.utils.discrepancy_service import history_comparison")
        s=once(s,'    reason:str=Field(min_length=1,max_length=500)',
                 '    reason:str=Field(min_length=1,max_length=500)\n    review_digest:str | None=Field(default=None,min_length=64,max_length=64)')
        s=once(s,'    if not row:\n        return {"enabled":False,"case_id":cid}\n','')
        s=once(s,'    items={i["id"]:i for i in row.items}',
                 '    current_results={d.document_id:d.result for d in docs}\n    items={i["id"]:i for i in row.items} if row else {}')
        s=once(s,'            "vendor_state":item.get("state","Pending"),"vendor_comment":item.get("comment","")})',
                 '            "vendor_state":item.get("state","Pending"),"vendor_comment":item.get("comment",""),\n            "discrepancy":document_discrepancy(result,d.document_type)})')
        s=once(s,'    history=[]',
                 '    if not row:\n        return {"enabled":False,"case_id":cid,"documents":documents}\n    history=[]')
        s=once(s,'            "revision_grant":r.prior_snapshot.get("grant_id")})',
                 '            "revision_grant":r.prior_snapshot.get("grant_id"),\n            "comparison":history_comparison(r,current_results)})')
        s=once(s,'                                   http_request.state.staff["username"])',
                 '                                   http_request.state.staff["username"],review_digest_expected=req.review_digest)')
    elif rel in ("backend/routes/review.py","backend/routes/workflow.py"):
        if "# PHASE15_INTEGRATION" not in s:raise ValueError("Install Phase 15 first.")
        s=imports(s,"from backend.utils.discrepancy_service import capture_replacement_review")
        # Original Phase 10 review lock is retained; ensure the case lock precedes any
        # capture even on a reconstructed older layout.
        if rel=="backend/routes/review.py" and "VerificationCase.case_id == case_id).with_for_update()" not in s:
            s=once(s,'    case, form = require_submission(db, case_id)\n    doc =',
                '    db.scalar(select(VerificationCase).where(VerificationCase.case_id == case_id).with_for_update())\n    case, form = require_submission(db, case_id)\n    doc =')
        tree=ast.parse(s)
        nodes=[n for n in ast.walk(tree) if isinstance(n,ast.Assign)
               and any(isinstance(t,ast.Attribute) and isinstance(t.value,ast.Name)
                       and t.value.id=="row" and t.attr=="reviewed_at" for t in n.targets)]
        if len(nodes)!=1:raise ValueError("Expected one document review timestamp assignment.")
        n=nodes[0];lines=s.splitlines(keepends=True)
        source="LangGraph" if rel.endswith("workflow.py") else "Individual review"
        lines.insert(n.end_lineno," "*n.col_offset+f'capture_replacement_review(db,case_id,doc,result,row.reviewed_at,"{source}")\n')
        s="".join(lines)
    elif rel=="frontend/correction_panel.py":
        s=imports(s,"from discrepancy_panel import render_discrepancies,render_correction_authorization,render_correction_history")
        s=once(s,'        if not p["enabled"]:\n            st.info("Enable Phase 10 for this fictional case before requesting a correction.");return',
                 '        if not p["enabled"]:\n            render_discrepancies(st,p,cid)\n            st.info("Discrepancy report is read-only until Phase 10 is enabled for this fictional case.");return')
        s=once(s,'        st.subheader("Current document categories")','        render_discrepancies(st,p,cid)\n        st.subheader("Current document categories")')
        s=once(s,'if k!="document_id"','if k not in ("document_id","discrepancy")')
        start='        if p["can_request"] and p["documents"]:\n'
        finish='        st.subheader("Correction history")'
        if s.count(start)!=1 or s.count(finish)!=1:raise ValueError("Unexpected correction form layout.")
        a,b=s.index(start),s.index(finish)
        if a>=b:raise ValueError("Unexpected form boundary.")
        s=s[:a]+start+'            render_correction_authorization(st,p,cid,path,staff_post)\n'+s[b:]
        s=once(s,'            st.dataframe(p["history"],hide_index=True,use_container_width=True)',
                 '            st.dataframe([{k:v for k,v in r.items() if k!="comparison"} for r in p["history"]],hide_index=True,use_container_width=True)\n            render_correction_history(st,p,cid)')
    else:raise ValueError("Unknown integration path.")
    s=s.rstrip()+"\n"+MARK+"\n"
    ast.parse(s,feature_version=(3,10));return s

FILES=["backend/utils/correction_service.py","backend/routes/correction.py","backend/routes/review.py",
       "backend/routes/workflow.py","frontend/correction_panel.py"]

def plan(root):
    for rel in ("backend/utils/discrepancy_policy.py","backend/utils/discrepancy_service.py","frontend/discrepancy_panel.py"):
        if not (root/rel).is_file():raise ValueError("Merge ZIP first: "+rel)
    changes={}
    for rel in FILES:
        p=root/rel
        try:old=p.read_text(encoding="utf-8-sig");new=patch(rel,old)
        except (OSError,ValueError,SyntaxError) as exc:raise ValueError(rel+": "+str(exc)) from exc
        if old!=new:changes[rel]=new
    p=root/".gitignore";old=p.read_text(encoding="utf-8-sig") if p.exists() else ""
    if ".phase16_backups/" not in old.splitlines():changes[".gitignore"]=old.rstrip()+"\n.phase16_backups/\n"
    return changes

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--check",action="store_true");args=parser.parse_args()
    root=Path.cwd()
    try:changes=plan(root)
    except ValueError as exc:raise SystemExit(str(exc)+"\nNo integration edits applied.") from exc
    if args.check:print("Phase 16 preflight passed; planned edits:",len(changes));return
    if not changes:print("Phase 16 already integrated.");return
    backup=root/".phase16_backups"/datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    for rel in changes:
        p=root/rel
        if p.exists():
            dst=backup/rel;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,dst)
    written=[]
    try:
        for rel,new in changes.items():
            p=root/rel;tmp=p.with_name(p.name+".phase16.tmp");tmp.write_text(new,encoding="utf-8");tmp.replace(p);written.append(rel)
    except OSError:
        for rel in reversed(written):
            orig=backup/rel
            if orig.exists():shutil.copy2(orig,root/rel)
            else:(root/rel).unlink(missing_ok=True)
        raise
    print("Phase 16 integrated. Private backup:",backup.relative_to(root))
    for rel in changes:print(" -",rel)

if __name__=="__main__":main()
