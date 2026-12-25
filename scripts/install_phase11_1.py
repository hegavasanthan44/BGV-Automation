"""Small additive Phase 11.1 integration; no database writes or destructive migration."""
import ast
import shutil
from pathlib import Path
from datetime import datetime,timezone

MARK="# PHASE11_1_INTEGRATION"

def once(s,old,new):
    if s.count(old)!=1:
        raise ValueError("Expected one integration anchor: "+repr(old[:120]))
    return s.replace(old,new,1)

def patch(rel,s):
    if MARK in s:return s
    if rel=="backend/utils/document_review.py":
        s=once(s,"from pathlib import Path","from pathlib import Path\nfrom backend.utils.category_classification import CATEGORY_CLASSIFIER_VERSION,catalog_type")
        s=once(s,"    detected = detect_type(text, allowed)\n    fields = local_fields(text)",
              "    # Checklist controls uploads; the classification vocabulary includes all known categories.\n    catalog = list(dict.fromkeys([*LABELS, *allowed]))\n    detected = catalog_type(text, catalog)\n    fields = local_fields(text)")
        s=once(s,"suggestion, ai_fields = gemini_suggestion(text[:8000], allowed)",
              "suggestion, ai_fields = gemini_suggestion(text[:8000], catalog)")
        s=once(s,'                if suggestion != "Unknown":\n                    detected = suggestion',
              '                if detected == "Unknown" and suggestion != "Unknown":\n                    detected = suggestion\n                elif suggestion != "Unknown" and suggestion != detected:\n                    notes = notes + ["Gemini and literal category differ; manual inspection required. Literal category retained."]')
        s=once(s,'        "provider": provider,\n        "extraction_method": method,','        "provider": provider,\n        "category_classifier_version": CATEGORY_CLASSIFIER_VERSION,\n        "extraction_method": method,')
    elif rel=="backend/routes/workflow.py":
        s=once(s,"from backend.utils.bgv_workflow import build_workflow","from backend.utils.bgv_workflow import build_workflow\nfrom backend.utils.category_classification import current_review")
        s=once(s,"if row is not None and not use_gemini:","if row is not None and not use_gemini and current_review(row.result):")
    elif rel=="backend/utils/bgv_workflow.py":
        s=once(s,"from langgraph.graph import StateGraph, START, END","from langgraph.graph import StateGraph, START, END\nfrom backend.utils.category_classification import category_counts")
        s=once(s,'        "difference_count": sum(r["label_differs"] or bool(r["differing_fields"]) for r in rows),',
                '        "difference_count": sum(r["label_differs"] or bool(r["differing_fields"]) for r in rows),\n        **category_counts(rows),')
    elif rel=="backend/utils/vendor_handoff.py":
        s=once(s,"import zipfile","import zipfile\nfrom backend.utils.category_classification import optional_manifest_counts")
        s=once(s,'        "observations": {k: report.get(k) for k in (\n            "total_documents", "analyzed_documents", "difference_count", "inspection_count",\n            "missing_mandatory", "conditional_for_human_review")},',
                '        "observations": {**{k: report.get(k) for k in (\n            "total_documents", "analyzed_documents", "difference_count", "inspection_count",\n            "missing_mandatory", "conditional_for_human_review")}, **optional_manifest_counts(report)},')
    elif rel=="frontend/closure_panel.py":
        s=once(s,'                st.write("Observations:",manifest["observations"])',
              '''                obs=manifest["observations"]
                if "category_exception_count" in obs:
                    a,b,c,d=st.columns(4)
                    a.metric("Category matches",obs["category_match_count"])
                    b.metric("Category mismatches",obs["category_mismatch_count"])
                    c.metric("Unknown categories",obs["category_unknown_count"])
                    d.metric("Category exceptions",obs["category_exception_count"])
                    if obs["category_exception_count"]:
                        st.warning("Category exceptions require human inspection or correction before sharing.")
                    st.caption("Confirmed differences count category and comparable field discrepancies; Unknown is separate. Mandatory labels are not verification.")
                else:
                    st.info("Historical report: category counters not available. For an unapproved case, rerun LangGraph locally to refresh using Phase 11.1.")
                st.write("Observations:",obs)''')
    elif rel=="frontend/workflow_panel.py":
        s=once(s,'        metrics[3].metric("Missing mandatory labels", len(r["missing_mandatory"]))',
              '''        metrics[3].metric("Missing mandatory labels", len(r["missing_mandatory"]))
        if "category_exception_count" in r:
            a,b,c,d=st.columns(4)
            a.metric("Category matches",r["category_match_count"])
            b.metric("Category mismatches",r["category_mismatch_count"])
            c.metric("Unknown categories",r["category_unknown_count"])
            d.metric("Category exceptions",r["category_exception_count"])
        else:
            st.info("Historical workflow report. For an unapproved case, run LangGraph locally to refresh category counts.")''')
    elif rel=="frontend/correction_panel.py":
        s=once(s,'        if p["documents"]:\n            st.dataframe(',
              '''        if p["documents"]:
            labels=[d["category"] for d in p["documents"]]
            matches=sum(x.startswith("Match") for x in labels)
            mismatches=sum(x.startswith("Mismatch") for x in labels)
            unknown=sum(x.startswith("Unknown") for x in labels)
            a,b,c,d=st.columns(4)
            a.metric("Category matches",matches)
            b.metric("Category mismatches",mismatches)
            c.metric("Unknown categories",unknown)
            d.metric("Category exceptions",mismatches+unknown)
            st.dataframe(''')
    else:raise ValueError("Unknown integration file")
    s=s.rstrip()+"\n"+MARK+"\n"
    ast.parse(s,feature_version=(3,10))
    return s

FILES=["backend/utils/document_review.py","backend/routes/workflow.py","backend/utils/bgv_workflow.py",
       "backend/utils/vendor_handoff.py","frontend/closure_panel.py","frontend/workflow_panel.py",
       "frontend/correction_panel.py"]
OPTIONAL={"frontend/workflow_panel.py"}

def main():
    root=Path.cwd()
    if not (root/"backend/models/correction.py").is_file() or not (root/"frontend/app.py").is_file() or "# PHASE11_INTEGRATION" not in (root/"frontend/app.py").read_text(encoding="utf-8-sig"):
        raise SystemExit("Install Phase 11 integration first.")
    changes={}
    for rel in FILES:
        p=root/rel
        if not p.is_file():raise SystemExit("Missing "+rel+"; use project root.")
        old=p.read_text(encoding="utf-8-sig")
        try:new=patch(rel,old)
        except (ValueError,SyntaxError,UnicodeError) as exc:
            if rel in OPTIONAL:
                print("Optional older review layout unchanged:",rel);continue
            raise SystemExit(rel+": "+str(exc)+"\nNo source integration changes applied.")
        if new!=old:changes[rel]=new
    p=root/".gitignore";old=p.read_text(encoding="utf-8-sig") if p.exists() else ""
    if ".phase11_1_backups/" not in old.splitlines():
        changes[".gitignore"]=old.rstrip()+"\n.phase11_1_backups/\n"
    if not changes:print("Phase 11.1 already integrated.");return
    backup=root/".phase11_1_backups"/datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    for rel in changes:
        p=root/rel
        if p.exists():
            dst=backup/rel;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,dst)
    written=[]
    try:
        for rel,new in changes.items():
            p=root/rel;tmp=p.with_name(p.name+".phase111.tmp")
            tmp.write_text(new,encoding="utf-8");tmp.replace(p);written.append(rel)
    except OSError:
        for rel in reversed(written):
            p=root/rel;orig=backup/rel
            if orig.exists():shutil.copy2(orig,p)
            else:p.unlink(missing_ok=True)
        raise
    print("Phase 11.1 integrated:")
    for rel in changes:print(" -",rel)
    print("Private backup:",backup.relative_to(root))

if __name__=="__main__":main()
