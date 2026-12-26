"""Integrate Phase 15 safely, preserving existing Phase 14 extraction and stored records."""
import argparse
import ast
import shutil
from pathlib import Path
from datetime import datetime,timezone
from scripts.install_phase12 import imports,once
MARK="# PHASE15_INTEGRATION"

def patch(rel,s):
    if MARK in s:return s
    if rel=="backend/utils/document_review.py":
        if "# PHASE14_INTEGRATION" not in s:raise ValueError("Install Phase 14 first.")
        s=imports(s,"from backend.utils.field_comparison import validated_gemini_fields")
        s=once(s,'    class Suggestion(BaseModel):','''    class FieldEvidence(BaseModel):
        field: str
        value: str
        quote: str
    class Suggestion(BaseModel):''')
        s=once(s,'        graduation_year: str = ""','        graduation_year: str = ""\n        field_evidence: list[FieldEvidence] = Field(default_factory=list, max_length=32)')
        s=once(s,'        "copy values exactly, use empty strings for unavailable fields. Do not infer identity, authenticity, "',
        '''        "copy values exactly, use empty strings for unavailable fields. For field_evidence, extract explicitly "
        "labelled full_name, date_of_birth, qualification, institution, graduation_year, employer, role, "
        "employment_start, employment_end, current_address, permanent_address, address_unspecified. "
        "Each item must cite the exact entire labelled line in quote and the exact value after the label. "
        "Never infer, rewrite, or supply a verification result. Do not infer identity, authenticity, "''')
        s=once(s,'    return classification, fields','    fields["_phase15_gemini_evidence"] = validated_gemini_fields(text, suggestion.field_evidence)\n    return classification, fields')
        s=once(s,'        "comparisons": compare_fields(fields, form),','''        "comparisons": compare_fields(fields, form),
        **({"_phase15_gemini_evidence": fields["_phase15_gemini_evidence"]}
           if fields.get("_phase15_gemini_evidence") else {}),''')
    elif rel in ("backend/routes/review.py","backend/routes/workflow.py"):
        if "# PHASE14_INTEGRATION" not in s:raise ValueError("Install Phase 14 before Phase 15.")
        s=imports(s,"from backend.utils.field_comparison import compare_review")
        tree=ast.parse(s);nodes=[n for n in ast.walk(tree) if isinstance(n,ast.Assign)
             and isinstance(n.value,ast.Call) and isinstance(n.value.func,ast.Name) and n.value.func.id=="add_diagnostics"]
        if len(nodes)!=1:raise ValueError("Expected Phase 14 diagnostics assignment.")
        n=nodes[0];lines=s.splitlines(keepends=True)
        lines.insert(n.end_lineno," "*n.col_offset+"result = compare_review(result, extracted, form.form_data)\n")
        s="".join(lines)
    elif rel=="backend/utils/bgv_workflow.py":
        s=imports(s,"from backend.utils.field_comparison import field_report_summary")
        s=once(s,'        "notes": notes,','''        "notes": notes,
        **({"field_comparison_version": result["field_comparison_version"],
            "field_status_counts": result["field_status_counts"]}
           if result.get("field_comparison_version") else {}),''')
        s=once(s,'        "documents": rows,','        "documents": rows,\n        **field_report_summary(rows),')
    elif rel=="backend/utils/closure_policy.py":
        s=once(s,'                          "needs_inspection":bool(obs.get("needs_inspection"))},',
        '''                          "needs_inspection":bool(obs.get("needs_inspection")),
                          **({"field_status_counts":obs["field_status_counts"]}
                             if "field_status_counts" in obs else {})},''')
    elif rel=="frontend/ocr_panel.py":
        s=imports(s,"from field_panel import render_field_comparison")
        s=once(s,'    q = result.get("extraction_quality")','    render_field_comparison(st,result)\n    q = result.get("extraction_quality")')
        s=s.replace('Degree and institution extraction is observation only; detailed field comparisons are a later phase.',
                    'Literal OCR observations; see the Phase 15 panel for applicable text comparisons.')
    elif rel=="frontend/workflow_panel.py":
        s=imports(s,"from field_panel import render_field_report")
        s=once(s,'        render_workflow_ocr(st, r)','        render_field_report(st,r)\n        render_workflow_ocr(st, r)')
    else:raise ValueError("Unknown path")
    s=s.rstrip()+"\n"+MARK+"\n"
    ast.parse(s,feature_version=(3,10));return s

FILES=["backend/utils/document_review.py","backend/routes/review.py","backend/routes/workflow.py",
       "backend/utils/bgv_workflow.py","backend/utils/closure_policy.py",
       "frontend/ocr_panel.py","frontend/workflow_panel.py"]

def plan(root):
    for rel in ("backend/utils/field_comparison.py","frontend/field_panel.py"):
        if not (root/rel).is_file():raise ValueError("Merge ZIP first: "+rel)
    changes={}
    for rel in FILES:
        try:
            old=(root/rel).read_text(encoding="utf-8-sig");new=patch(rel,old)
        except (ValueError,SyntaxError,OSError) as exc:raise ValueError(rel+": "+str(exc)) from exc
        if old!=new:changes[rel]=new
    p=root/".gitignore";old=p.read_text(encoding="utf-8-sig") if p.exists() else ""
    if ".phase15_backups/" not in old.splitlines():changes[".gitignore"]=old.rstrip()+"\n.phase15_backups/\n"
    return changes

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--check",action="store_true");args=parser.parse_args()
    root=Path.cwd()
    try:changes=plan(root)
    except ValueError as exc:raise SystemExit(str(exc)+"\nNo integration edits applied.") from exc
    if args.check:print("Phase 15 preflight passed; planned edits:",len(changes));return
    if not changes:print("Phase 15 already integrated.");return
    backup=root/".phase15_backups"/datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    for rel in changes:
        p=root/rel
        if p.exists():
            dst=backup/rel;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,dst)
    written=[]
    try:
        for rel,new in changes.items():
            p=root/rel;tmp=p.with_name(p.name+".phase15.tmp");tmp.write_text(new,encoding="utf-8");tmp.replace(p);written.append(rel)
    except OSError:
        for rel in reversed(written):
            old=backup/rel
            if old.exists():shutil.copy2(old,root/rel)
            else:(root/rel).unlink(missing_ok=True)
        raise
    print("Phase 15 integrated. Private backup:",backup.relative_to(root))
    for rel in changes:print(" -",rel)

if __name__=="__main__":main()
