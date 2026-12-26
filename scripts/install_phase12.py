"""Integrate Phase 12 into the existing Phase 11.1 project without DB writes.

Every required source edit is checked/parses before any file is changed. Existing
files are backed up, including .gitignore; only the original case-create panel is
replaced.  Restart all services after installing.
"""
import argparse
import ast
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

MARK = "# PHASE12_INTEGRATION"

def once(source, old, new):
    if source.count(old) != 1:
        raise ValueError("Expected one integration anchor: " + repr(old[:150]))
    return source.replace(old, new, 1)

def imports(source, statement):
    # Place after any module docstring and __future__ imports.
    tree = ast.parse(source)
    end = 0
    for n in tree.body:
        if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant) and isinstance(n.value.value,str) and end == 0:
            end = n.end_lineno
        elif isinstance(n, ast.ImportFrom) and n.module == "__future__":
            end = n.end_lineno
        else:
            break
    lines = source.splitlines(keepends=True)
    lines.insert(end, statement + "\n")
    return "".join(lines)

GUARD = "from backend.utils.company_policy_service import require_collection_ready"

def patch(rel, s):
    if MARK in s:
        return s
    if rel == "backend/main.py":
        if "# PHASE11_INTEGRATION" not in s or "install_security(app)" not in s:
            raise ValueError("Phase 11 with staff authentication must already be installed.")
        anchor = "    Base.metadata.create_all(bind=engine)"
        s = once(s, anchor, anchor+"\n    from backend.utils.company_policy_service import seed_profiles\n    seed_profiles(engine)")
        s += "\nfrom backend.routes import company\napp.include_router(company.router)\n"
        # Cosmetic change only if known original labels remain.
        s = s.replace('title="PWC BGV Automation Agent"', 'title="Multi-Company BGV Automation Agent"')
        s = s.replace('"project": "PWC BGV Automation Agent"', '"project": "Multi-Company BGV Automation Agent"')
        s = s.replace('"vendor": "Matrix", "status": "Running"', '"vendor": "Assigned by company policy", "status": "Running"')
    elif rel == "backend/utils/security_policy.py":
        s += '\nRULES += [\n ("GET", r"/company/policies", OPS, "company_catalog"),\n ("POST", r"/company/cases", OPS, "company_case_create"),\n]\n'
    elif rel == "backend/routes/recruiter.py":
        s = imports(s, "from backend.utils.company_policy_service import case_metadata")
        s = once(s, "def serialize_case(case):\n    return {column.name: getattr(case, column.name)\n            for column in case.__table__.columns}",
                 "def serialize_case(case, db):\n    return {**{column.name: getattr(case, column.name)\n            for column in case.__table__.columns}, **case_metadata(db, case)}")
        if s.count("serialize_case(case)") != 3:
            raise ValueError("Expected original recruiter serializer call sites.")
        s = s.replace("serialize_case(case)", "serialize_case(case, db)")
    elif rel == "backend/routes/candidate.py":
        s = imports(s, "from backend.utils.company_policy_service import case_metadata, require_collection_ready")
        s = once(s, '        "bgv_type": case.bgv_type,\n        "document_checklist": case.document_checklist,',
                  '        "bgv_type": case.bgv_type,\n        **case_metadata(db, case),\n        "document_checklist": case.document_checklist,')
        s = once(s, "    submission = ensure_editable(db, case.case_id)\n    if not submission or not submission.form_data.get(\"consent\"):",
                 "    require_collection_ready(db, case)\n    submission = ensure_editable(db, case.case_id)\n    if not submission or not submission.form_data.get(\"consent\"):")
    elif rel == "backend/routes/agent.py":
        s = imports(s, GUARD)
        s = once(s, '    if db.get(AgentEnrollment, cid):',
                 '    require_collection_ready(db, case)\n    if db.get(AgentEnrollment, cid):')
    elif rel == "backend/utils/agent_service.py":
        s = imports(s, "from backend.utils.company_policy_service import case_metadata")
        s = once(s, "    case = db.get(VerificationCase, cid)\n    sub = db.get(CandidateSubmission, cid)",
                 "    case = db.get(VerificationCase, cid)\n    if case is None or not case_metadata(db, case)[\"collection_ready\"]:\n        return [], None\n    sub = db.get(CandidateSubmission, cid)")
    elif rel == "backend/routes/email.py":
        s = imports(s, GUARD)
        s = once(s, "    form = db.get(CandidateSubmission, case_id)",
                 "    require_collection_ready(db, case)\n    form = db.get(CandidateSubmission, case_id)")
    elif rel == "backend/utils/closure_service.py":
        s = imports(s, GUARD)
        s = once(s, '    if not case:\n        raise HTTPException(404,"Case not found.")\n    return case',
                 '    if not case:\n        raise HTTPException(404,"Case not found.")\n    require_collection_ready(db, case)\n    return case')
    elif rel == "backend/routes/vendor.py":
        s = imports(s, GUARD)
        s = once(s, "def current_manifest(db, case):\n    sub =",
                 "def current_manifest(db, case):\n    require_collection_ready(db, case)\n    sub =")
    elif rel == "backend/routes/workflow.py":
        s = imports(s, GUARD)
        # This marker occurs after Phase 10/11's existing freeze_guard.
        s = once(s, "    form = db.get(CandidateSubmission, case_id)\n    if form is None",
                 "    require_collection_ready(db, case)\n    form = db.get(CandidateSubmission, case_id)\n    if form is None")
    elif rel == "frontend/app.py":
        if "# PHASE9_STAFF_GATE" not in s or "# PHASE11_INTEGRATION" not in s:
            raise ValueError("Phase 9 staff login and Phase 11 must already be installed.")
        start = list(re.finditer(r'(?m)^( +)elif page == ["\']Create BGV Case["\']:\s*\n',s))
        if len(start)!=1: raise ValueError("Expected one Create BGV Case navigation branch.")
        mark = start[0]
        indent = mark.group(1)
        end = re.search(r'(?m)^'+indent+r'(?:elif |else:)',s[mark.end():])
        if not end:raise ValueError("Cannot find end of existing case creation branch.")
        boundary = mark.end()+end.start()
        # Only replace this one panel. Retain the rest of the recruiter sidebar and branches.
        s = s[:mark.start()] + indent + 'elif page == "Create BGV Case":\n' + indent + '    from company_panel import render_company_registration\n' + indent + '    render_company_registration(show_invitation, show_checklist)\n\n' + s[boundary:]
        s = once(s, 'type_filter = right.selectbox("Filter BGV Type", ["All", "Intermittent", "Full"])',
                 'type_filter = right.selectbox("Filter BGV Type", ["All"] + sorted(df["bgv_type"].unique().tolist()))\n            company_filter = st.selectbox("Filter company", ["All"] + sorted(df["company_name"].unique().tolist()), key="p12_company_filter")')
        s = once(s, '            if type_filter != "All":\n                df = df[df["bgv_type"] == type_filter]',
                 '            if type_filter != "All":\n                df = df[df["bgv_type"] == type_filter]\n            if company_filter != "All":\n                df = df[df["company_name"] == company_filter]')
        s = once(s, 'df[["case_id", "candidate_name", "candidate_email", "bgv_type",',
                 'df[["case_id", "candidate_name", "company_name", "vendor_name", "candidate_email", "bgv_type",')
        s = once(s, '                st.subheader("Case Details")',
                 '                st.subheader("Case Details")\n                st.write("Company:", case.get("company_name", "Legacy PwC workflow"))\n                st.caption("Policy: " + str(case.get("profile_id") or "Legacy checklist retained"))\n                if not case.get("collection_ready", True):\n                    st.warning("Collection preview only; Phase 13 required for final submission.")')
        # Branding / dashboard summary: avoid replacing custom styles.
        s = s.replace('PWC BGV Automation Agent','Multi-Company BGV Automation Agent').replace('page_title="PWC BGV Automation"','page_title="Multi-Company BGV Automation"').replace('st.title("🛡️ PWC BGV")','st.title("🛡️ BGV Automation")')
        s = once(s, '            st.subheader("Recent BGV Cases")',
                 '            st.subheader("Company Distribution")\n            st.bar_chart(df["company_name"].value_counts())\n            st.subheader("Recent BGV Cases")')
        s = once(s,'df[["case_id", "candidate_name", "bgv_type", "overall_status"]]',
                 'df[["case_id", "candidate_name", "company_name", "vendor_name", "bgv_type", "overall_status"]]')
    elif rel == "frontend/candidate_app.py":
        s = s.replace('st.title("PWC Background Verification")','st.title("Background Verification")')
        s = once(s,'st.write("BGV type:", portal["bgv_type"])',
                 '''st.write("Company:", portal.get("company_name", "Legacy PwC workflow"))
st.write("Verification vendor:", portal.get("vendor_name", "Not specified"))
st.write("BGV type:", portal["bgv_type"])
if portal.get("requirements"):
    with st.expander("Company requirements", expanded=True):
        for item in portal["requirements"]: st.write("• "+item)
        for note in portal.get("notes", []): st.caption(note)
if not portal.get("collection_ready", True):
    st.warning("Collection preview only. You may save draft details and upload fictional files. Final submission requires Phase 13.")''')
        # The actual server-side finalization guard does not rely on this button.
        s = once(s,'disabled=not (saved and not missing and confirmed)',
                 'disabled=not (saved and not missing and confirmed and portal.get("collection_ready", True))')
    elif rel == "frontend/agent_panel.py":
        s = once(s,'choices = [cid for cid in by_id if cid not in enrolled]',
                 'choices = [cid for cid in by_id if cid not in enrolled and by_id[cid].get("collection_ready", True)]')
    elif rel == "frontend/closure_panel.py":
        s = once(s,'        names={c["case_id"]:c for c in cases}',
                 '        names={c["case_id"]:c for c in cases if c.get("collection_ready", True)}\n        if not names:\n            st.info("No case ready for vendor closure. Company preview cases require Phase 13.");return')
    else:
        raise ValueError("Unknown integration path.")
    s = s.rstrip()+"\n"+MARK+"\n"
    ast.parse(s, feature_version=(3,10))
    return s

FILES = ["backend/main.py","backend/utils/security_policy.py","backend/routes/recruiter.py",
         "backend/routes/candidate.py","backend/routes/agent.py","backend/utils/agent_service.py",
         "backend/routes/email.py","backend/utils/closure_service.py","backend/routes/vendor.py",
         "backend/routes/workflow.py","frontend/app.py","frontend/candidate_app.py",
         "frontend/agent_panel.py","frontend/closure_panel.py"]
NEW_FILES = ["backend/config/company_policies.json","backend/models/company_policy.py",
             "backend/routes/company.py","backend/utils/company_policy.py","backend/utils/company_policy_service.py",
             "frontend/company_panel.py"]

def plan(root):
    for rel in NEW_FILES:
        if not (root/rel).is_file():
            raise ValueError("Missing update file "+rel+"; merge the ZIP first.")
    version = root/"backend/utils/category_classification.py"
    if not version.is_file():
        raise ValueError("Install Phase 11.1 first.")
    changes = {}
    for rel in FILES:
        path = root/rel
        if not path.is_file():
            raise ValueError("Missing "+rel+"; use the project root.")
        old = path.read_text(encoding="utf-8-sig")
        try:
            new = patch(rel, old)
        except (ValueError, SyntaxError) as e:
            raise ValueError(rel+": "+str(e)) from e
        if new != old:changes[rel]=new
    p=root/".gitignore"
    old = p.read_text(encoding="utf-8-sig") if p.exists() else ""
    missing=[r for r in (".phase12_backups/",".env","secrets/") if r not in old.splitlines()]
    if missing:changes[".gitignore"]=old.rstrip()+"\n\n# Phase 12 local backups\n"+"\n".join(missing)+"\n"
    return changes

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check",action="store_true",help="Validate all integration anchors without writing.")
    args=parser.parse_args(argv)
    root=Path.cwd()
    try: changes=plan(root)
    except (ValueError, OSError, UnicodeError) as e: raise SystemExit(str(e)+"\nNo integration edits applied.") from e
    if args.check:
        print("Phase 12 preflight passed; planned edits:",len(changes)); return
    if not changes:
        print("Phase 12 already integrated."); return
    backup=root/".phase12_backups"/datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    for rel in changes:
        p=root/rel
        if p.exists():
            dst=backup/rel
            dst.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(p,dst)
    written=[]
    try:
        for rel,new in changes.items():
            dst=root/rel; tmp=dst.with_name(dst.name+".phase12.tmp")
            tmp.write_text(new,encoding="utf-8"); tmp.replace(dst); written.append(rel)
    except OSError:
        for rel in reversed(written):
            orig=backup/rel
            if orig.exists():shutil.copy2(orig,root/rel)
            else:(root/rel).unlink(missing_ok=True)
        raise
    print("Phase 12 integrated:")
    for rel in changes:print(" -",rel)
    print("Private source backup:",backup.relative_to(root))

if __name__=="__main__":
    main()
