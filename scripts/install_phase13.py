"""Phase 13 source integration; no DB migration, preserves v1 snapshots and all old files."""
import ast
from pathlib import Path
from scripts.install_phase12 import once,imports
import argparse
import shutil
from datetime import datetime,timezone
MARK="# PHASE13_INTEGRATION"

def patch(rel,s):
    if MARK in s:return s
    if rel=="backend/utils/company_policy.py":
        s=imports(s,"from backend.utils.company_collection import SCHEMAS")
        s=once(s,'            if p["workflow_type"] != "Standard" or p["collection_ready"]:\n                raise ValueError("New workflows remain collection preview until Phase 13.")',
        '''            schema=p.get("form_schema")
            supported = SCHEMAS.get(p["profile_id"])
            if (p["workflow_type"] != "Standard" or
                (p["collection_ready"] and (not supported or schema != supported or p["policy_version"] != 2
                 or (schema == "adobe-v1" and (p["company_code"],p["vendor_name"]) != ("ADOBE","ScoutLogic"))
                 or (schema == "dell-v1" and (p["company_code"],p["vendor_name"]) != ("DELL","C-First")))) or
                (not p["collection_ready"] and schema is not None)):
                raise ValueError("Unsupported company collection policy.")''')
        s=once(s,'    return {k: copy.deepcopy(snapshot[k]) for k in',
        '    return {"form_schema": snapshot.get("form_schema"), **{k: copy.deepcopy(snapshot[k]) for k in')
        s=once(s,'             "collection_ready","requirements","notes","source")}','             "collection_ready","requirements","notes","source")}}')
        s=once(s,'Company policy is in collection preview. Complete Phase 13 dynamic forms and evidence before final submission, agent enrollment or vendor sharing.',
        'This case uses a locked preview policy. Create a new case using the current company policy; the previous draft is retained.')
    elif rel=="backend/utils/company_policy_service.py":
        s=imports(s,"from backend.utils.company_policy import CATALOG")
        s=once(s,'return load_profiles(generate_document_checklist, generate_verification_checklist)',
        'return load_profiles(generate_document_checklist, generate_verification_checklist, CATALOG.with_name("company_policies_phase13.json"))')
    elif rel=="backend/models/candidate_form.py":
        s=once(s,'    consent: bool','    consent: bool\n    company_data: dict | None = None')
    elif rel=="backend/routes/candidate.py":
        if "# PHASE12_INTEGRATION" not in s:raise ValueError("Install Phase 12 first.")
        s=imports(s,"from backend.utils.company_collection_service import save_company_data, verify_company_data")
        s=once(s,'    if submission is None:\n        submission = CandidateSubmission(case_id=case.case_id)',
        '    values = save_company_data(db,case,submission,form,documents_for_case(db,case.case_id))\n    if submission is None:\n        submission = CandidateSubmission(case_id=case.case_id)')
        s=once(s,'    submission.form_data = form.model_dump(mode="json")','    submission.form_data = values')
        s=once(s,'    summary = submission_summary(db, case)\n    if summary["missing_mandatory"]:',
        '    verify_company_data(db,case,submission)\n    summary = submission_summary(db, case)\n    if summary["missing_mandatory"]:')
    elif rel=="frontend/candidate_app.py":
        if "# PHASE12_INTEGRATION" not in s:raise ValueError("Install Phase 12 first.")
        s=imports(s,"from company_form import history_count, render_structured")
        s=once(s,'Collection preview only. You may save draft details and upload fictional files. Final submission requires Phase 13.',
        'Historical collection preview. This draft stays locked; ask the recruiter to create a new case using the current company policy.')
        s=once(s,'    else:\n        with st.form("candidate_bgv_form"):',
        '    else:\n        schema=portal.get("form_schema")\n        count=history_count(schema,existing)\n        with st.form("candidate_bgv_form"):')
        # Keep standard legacy text inputs for PwC; structured schema uses its own fields.
        start=s.index('            st.markdown("**Education and employment**")')
        end=s.index('            consent = st.checkbox(',start)
        block=s[start:end]
        s=s[:start]+'''            full = portal["bgv_type"] == "Full"
            company_data = None
            if schema:
                company_data=render_structured(schema,existing,count)
                education=employment=reference=""
            else:
'''+''.join('    '+line for line in block.splitlines(keepends=True))+s[end:]
        s=once(s,'"reference_details": reference.strip(), "consent": consent',
        '"reference_details": reference.strip(), "consent": consent, **({"company_data":company_data} if schema else {})')
        s=once(s,'    st.subheader("Document Checklist")',
        '    st.subheader("Document Checklist")\n    if portal.get("form_schema")=="adobe-v1" and not saved:\n        st.info("Save the structured form first to generate employment evidence slots.");')
        s=once(s,'    st.write("Digital BGV form:", "Saved" if saved else "Pending")',
        '''    st.write("Digital BGV form:", "Saved" if saved else "Pending")
    if portal.get("form_schema") and saved:
        st.caption("Structured company form is saved. Final submission revalidates it and checks all mandatory upload labels.")''')
    elif rel=="backend/utils/document_review.py":
        s=imports(s,"from backend.utils.company_collection import classification_catalog, slot_observation, SLOT")
        s=once(s,'    catalog = list(dict.fromkeys([*LABELS, *allowed]))',
        '''    catalog = list(dict.fromkeys([*LABELS, *allowed]))
    structured = (form.get("company_data") or {}).get("schema_id") in ("adobe-v1","dell-v1")
    if structured:
        catalog=classification_catalog(catalog)''')
        s=once(s,'    return {\n        "provider": provider,',
        '''    if structured:
        detected=slot_observation(declared,detected)
        if SLOT.fullmatch(declared):
            notes=notes+["Category comparison only; employment association requires manual review."]
    return {
        "provider": provider,''')
    elif rel=="backend/utils/email_content.py":
        s=once(s,'    if event != "review_notice":\n        body +=',
        '''    if event != "review_notice":
        if bgv_type=="Standard" and case_id.startswith("ADOBE-BGV-"):
            body += "\\n\\nComplete the highest qualification and up to four most recent employment records in the digital form. Saving generates per-employment offer letter, payslip and service letter slots. Include fictional reference email addresses."
        elif bgv_type=="Standard" and case_id.startswith("DELL-BGV-"):
            body += "\\n\\nComplete the digital form with current/permanent addresses, bachelor's education and the last five years of employment/non-employment periods."
        body +=''')
    elif rel=="backend/routes/vendor.py":
        s=imports(s,"from backend.utils.company_collection_service import include_company_form")
        s=once(s,'    return build_manifest(case.case_id, case.bgv_type, case.vendor_name, run.run_id, docs, run.report, checks)',
        '    manifest=build_manifest(case.case_id, case.bgv_type, case.vendor_name, run.run_id, docs, run.report, checks)\n    return include_company_form(db,case,sub,manifest)')
    elif rel=="backend/routes/closure.py":
        s=once(s,'    _,row,_=access(db,bearer(authorization))\n    return public_view(db,row)',
        '    _,row,h=access(db,bearer(authorization))\n    result=public_view(db,row)\n    if "fictional_candidate_form" in h.manifest:\n        result["fictional_candidate_form"]=h.manifest["fictional_candidate_form"]\n    return result')
    elif rel=="frontend/vendor_app.py":
        s=once(s,'    st.subheader("Document and verification checklist")',
        '''    if ok and "fictional_candidate_form" in p:
        with st.expander("Approved fictional candidate form"):
            st.json(p["fictional_candidate_form"])
    st.subheader("Document and verification checklist")''')
    elif rel=="frontend/closure_panel.py":
        s=once(s,'                st.write("Observations:",obs)',
        '''                st.write("Observations:",obs)
                if "fictional_candidate_form" in manifest:
                    with st.expander("Structured fictional candidate form included in approved package"):
                        st.json(manifest["fictional_candidate_form"])''')
    else:raise ValueError("Unknown integration path.")
    s=s.rstrip()+"\n"+MARK+"\n"
    ast.parse(s,feature_version=(3,10))
    return s

FILES=["backend/utils/company_policy.py","backend/utils/company_policy_service.py",
"backend/models/candidate_form.py","backend/routes/candidate.py","frontend/candidate_app.py",
"backend/utils/document_review.py","backend/utils/email_content.py","backend/routes/vendor.py","frontend/closure_panel.py",
"backend/routes/closure.py","frontend/vendor_app.py"]

def plan(root):
    for rel in ("backend/config/company_policies_phase13.json","backend/utils/company_collection.py","backend/utils/company_collection_service.py","frontend/company_form.py"):
        if not (root/rel).is_file():raise ValueError("Merge Phase 13 files first: "+rel)
    changes={}
    for rel in FILES:
        p=root/rel
        try:
            old=p.read_text(encoding="utf-8-sig"); new=patch(rel,old)
        except (OSError,ValueError,SyntaxError) as exc:raise ValueError(rel+": "+str(exc)) from exc
        if new!=old:changes[rel]=new
    p=root/".gitignore";old=p.read_text(encoding="utf-8-sig") if p.exists() else ""
    if ".phase13_backups/" not in old.splitlines():changes[".gitignore"]=old.rstrip()+"\n.phase13_backups/\n"
    return changes

def main():
    parser=argparse.ArgumentParser();parser.add_argument("--check",action="store_true");args=parser.parse_args()
    root=Path.cwd()
    try:changes=plan(root)
    except ValueError as exc:raise SystemExit(str(exc)+"\nNo integration edits applied.") from exc
    if args.check:print("Phase 13 preflight passed; planned edits:",len(changes));return
    if not changes:print("Phase 13 already integrated.");return
    backup=root/".phase13_backups"/datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    for rel in changes:
        p=root/rel
        if p.exists():
            dst=backup/rel;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,dst)
    written=[]
    try:
        for rel,new in changes.items():
            p=root/rel;tmp=p.with_name(p.name+".phase13.tmp");tmp.write_text(new,encoding="utf-8");tmp.replace(p);written.append(rel)
    except OSError:
        for rel in reversed(written):
            src=backup/rel
            if src.exists():shutil.copy2(src,root/rel)
            else:(root/rel).unlink(missing_ok=True)
        raise
    print("Phase 13 integrated. Private backup:",backup.relative_to(root))
    for rel in changes:print(" -",rel)

if __name__=="__main__":main()
