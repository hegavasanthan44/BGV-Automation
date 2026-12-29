import argparse, ast, shutil
from pathlib import Path
from datetime import datetime
MARK='# PHASE19_2_INTEGRATION'
FILES=['backend/routes/candidate.py','frontend/candidate_app.py','backend/utils/form_revision_service.py']
def once(s,a,b):
    if s.count(a)!=1:raise ValueError('Expected exactly one anchor: '+a)
    return s.replace(a,b,1)
def integrate(rel,s):
    if MARK in s:return s
    if rel==FILES[0]:
        s=once(s,'router = APIRouter(', 'from backend.utils.bgv_pdf_service import sync_form, downloads, applies, managed, rows\n\nrouter = APIRouter(')
        s=once(s,'        **submission_summary(db, case)','        "sample_pdf_downloads": downloads(db,case),\n        **submission_summary(db, case)')
        s=once(s,'    submission.form_data = values','    submission.form_data = values\n    sync_form(db,case,values)')
        s=once(s,'        docs = documents_for_case(db, case.case_id)','        if applies(case) and document_type == "BGV Form" and any(managed(d,case) for d in rows(db,case)):\n            raise HTTPException(409,"System-generated form is already attached; edit the digital form instead.")\n        docs = documents_for_case(db, case.case_id)')
        s=once(s,'    db.delete(document)','    if applies(case) and managed(document,case):\n        raise HTTPException(409,"Edit the digital form instead of removing its generated PDF.")\n    db.delete(document)')
    elif rel==FILES[1]:
        s=once(
            s,
            'elif section == "Documents":',
            'elif section == "Documents":\n'
            '    from bgv_pdf_panel import render as render_sample_pdfs\n'
            '    render_sample_pdfs(st, portal)\n'
        )
    elif rel==FILES[2]:
        s=once(s,'KIND="Form field correction"','from backend.utils.bgv_pdf_service import sync_form\n\nKIND="Form field correction"')
        s=once(s,'    r.prior_snapshot={**r.prior_snapshot,"phase17":meta}', '    prior_pdf=sync_form(db,case,updated,revision=True)\n    if prior_pdf is not None:meta["prior_generated_pdf"]=prior_pdf\n    r.prior_snapshot={**r.prior_snapshot,"phase17":meta}')
    else:raise ValueError(rel)
    s=s.rstrip()+'\n'+MARK+'\n';ast.parse(s,feature_version=(3,10));return s

def main():
    p=argparse.ArgumentParser();p.add_argument('--check',action='store_true');args=p.parse_args();root=Path.cwd();changes={}
    try:
        import reportlab
        for rel in FILES:
            old=(root/rel).read_text(encoding='utf-8-sig');new=integrate(rel,old)
            if new!=old:changes[rel]=new
        ignore=root/'.gitignore';old=ignore.read_text(encoding='utf-8-sig') if ignore.exists() else ''
        if '.phase19_2_backups/' not in old.splitlines():changes['.gitignore']=old.rstrip()+'\n.phase19_2_backups/\n'
    except (OSError,ValueError,SyntaxError,ImportError) as e:raise SystemExit('Preflight failed; no integration edits applied: '+str(e))
    print('Phase 19.2 planned edits:',len(changes))
    if args.check or not changes:return
    backup=root/'.phase19_2_backups'/datetime.now().strftime('%Y%m%d_%H%M%S_%f');written=[]
    for rel in changes:
        src=root/rel
        if src.exists():dst=backup/rel;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src,dst)
    try:
        for rel,new in changes.items():
            dst=root/rel;tmp=dst.with_name(dst.name+'.phase192.tmp');tmp.write_text(new,encoding='utf-8');tmp.replace(dst);written.append(rel)
    except OSError:
        for rel in reversed(written):
            if (backup/rel).exists():shutil.copy2(backup/rel,root/rel)
            else:(root/rel).unlink(missing_ok=True)
        raise
    print('Phase 19.2 integrated; backup:',backup)
if __name__=='__main__':main()
