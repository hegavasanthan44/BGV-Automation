"""Integrate bounded OCR into Phase 13 sources without changing database schema."""
import argparse
import ast
import shutil
from datetime import datetime,timezone
from pathlib import Path
from scripts.install_phase12 import imports,once

MARK="# PHASE14_INTEGRATION"

def replace_extract_function(source):
    tree=ast.parse(source)
    matches=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=="extract_text"]
    if len(matches)!=1:raise ValueError("Expected one extract_text function.")
    old=matches[0]
    lines=source.splitlines(keepends=True)
    lines[old.lineno-1:old.end_lineno]=[
        "def extract_text(content, extension):\n",
        "    # Preserve the original 3-value API used by earlier phases and tests.\n",
        "    extracted = extract_document(content, extension)\n",
        "    return extracted.text, extracted.method, extracted.notes\n"]
    return "".join(lines)

def route_patch(source):
    """Replace extraction call and append quality to result in the same transaction."""
    tree=ast.parse(source)
    extract=[]; analysis=[]
    for node in ast.walk(tree):
        if not isinstance(node,ast.Assign) or not isinstance(node.value,ast.Call):continue
        target=node.value.func
        if not isinstance(target,ast.Name):continue
        if target.id=="extract_text":
            if len(node.targets)!=1 or ast.unparse(node.targets[0])!="(text, method, notes)":
                raise ValueError("Unexpected extraction result layout.")
            extract.append(node)
        if target.id=="analyze_document" and any(isinstance(t,ast.Name) and t.id=="result" for t in node.targets):
            analysis.append(node)
    if len(extract)!=1 or len(analysis)!=1 or extract[0].lineno>=analysis[0].lineno:
        raise ValueError("Expected one extraction and following result assignment.")
    e,a=extract[0],analysis[0]
    lines=source.splitlines(keepends=True)
    indent=" "*a.col_offset
    lines.insert(a.end_lineno,indent+'result = add_diagnostics(result, extracted)\n')
    indent=" "*e.col_offset
    args=", ".join(ast.unparse(x) for x in e.value.args)
    if len(e.value.args)!=2 or e.value.keywords:raise ValueError("Unexpected extractor arguments.")
    lines[e.lineno-1:e.end_lineno]=[
        indent+"extracted = extract_document("+args+")\n",
        indent+"text, method, notes = extracted.text, extracted.method, extracted.notes\n"]
    return imports("".join(lines),"from backend.utils.advanced_ocr import extract_document, add_diagnostics")

def add_review_panel(s):
    # Standard/custom review app layouts: find the 'Document observations' heading
    # inside a result-rendering block, or an exact extracted-characters display.
    tree=ast.parse(s)
    candidates=[]
    for n in ast.walk(tree):
        if isinstance(n,ast.Expr) and isinstance(n.value,ast.Call):
            if any(isinstance(x,ast.Constant) and isinstance(x.value,str) and
                   x.value.strip().casefold()=="document observations" for x in ast.walk(n.value)):
                candidates.append(n)
    assignments=[n.lineno for n in ast.walk(tree) if isinstance(n,ast.Assign)
                 and any(isinstance(t,ast.Name) and t.id=="result" for t in n.targets)]
    candidates=[n for n in candidates if any(line<n.lineno for line in assignments)]
    if len(candidates)!=1:
        candidates=[n for n in ast.walk(tree) if isinstance(n,ast.Expr) and isinstance(n.value,ast.Call)
                    and any(isinstance(x,ast.Constant) and isinstance(x.value,str) and
                    x.value.strip().casefold().rstrip(":")=="extracted characters" for x in ast.walk(n.value))]
    candidates=[n for n in candidates if any(line<n.lineno for line in assignments)]
    if len(candidates)!=1:
        raise ValueError("Custom document detail layout; OCR quality remains available in workflow report.")
    n=candidates[0];lines=s.splitlines(keepends=True)
    lines.insert(n.end_lineno," "*n.col_offset+"render_document_ocr(st, result)\n")
    return imports("".join(lines),"from ocr_panel import render_document_ocr")

def patch(rel,s):
    if MARK in s:return s
    if rel=="backend/utils/document_review.py":
        if "# PHASE13_INTEGRATION" not in s:
            raise ValueError("Install Phase 13 first.")
        s=imports(replace_extract_function(s),"from backend.utils.advanced_ocr import extract_document")
    elif rel in ("backend/routes/review.py","backend/routes/workflow.py"):
        s=route_patch(s)
    elif rel=="backend/utils/bgv_workflow.py":
        s=imports(s,"from backend.utils.advanced_ocr import evidence_summary")
        s=once(s,'        "notes": notes\n    }',
        '''        "notes": notes,
        **({"extraction_quality": evidence_summary(result["extraction_quality"]),
            "extraction_method": result.get("extraction_method", "Unknown")}
           if result.get("extraction_quality") else {})
    }''')
    elif rel=="frontend/workflow_panel.py":
        s=imports(s,"from ocr_panel import render_workflow_ocr")
        s=once(s,'        r = latest["report"]',
        '        r = latest["report"]\n        render_workflow_ocr(st, r)')
    elif rel=="frontend/review_app.py":
        s=add_review_panel(s)
    else:
        raise ValueError("Unknown integration path.")
    s=s.rstrip()+"\n"+MARK+"\n"
    ast.parse(s,feature_version=(3,10))
    return s

FILES=["backend/utils/document_review.py","backend/routes/review.py","backend/routes/workflow.py",
       "backend/utils/bgv_workflow.py","frontend/workflow_panel.py","frontend/review_app.py"]
OPTIONAL={"frontend/review_app.py"}

def plan(root):
    for name in ("backend/utils/advanced_ocr.py","frontend/ocr_panel.py"):
        if not (root/name).is_file():raise ValueError("Merge ZIP first: "+name)
    changes={}
    for rel in FILES:
        try:
            old=(root/rel).read_text(encoding="utf-8-sig")
            new=patch(rel,old)
        except (ValueError,OSError,SyntaxError) as exc:
            if rel in OPTIONAL:
                print("Optional:",rel,"unchanged:",exc)
                continue
            raise ValueError(rel+": "+str(exc)) from exc
        if new!=old:changes[rel]=new
    p=root/".gitignore";old=p.read_text(encoding="utf-8-sig") if p.exists() else ""
    if ".phase14_backups/" not in old.splitlines():
        changes[".gitignore"]=old.rstrip()+"\n.phase14_backups/\n"
    return changes

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check",action="store_true")
    args=parser.parse_args()
    root=Path.cwd()
    try:changes=plan(root)
    except ValueError as exc:raise SystemExit(str(exc)+"\nNo source integration changes applied.") from exc
    if args.check:print("Phase 14 preflight passed; planned edits:",len(changes));return
    if not changes:print("Phase 14 already integrated.");return
    backup=root/".phase14_backups"/datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    for rel in changes:
        path=root/rel
        if path.exists():
            dst=backup/rel;dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(path,dst)
    written=[]
    try:
        for rel,new in changes.items():
            path=root/rel;temp=path.with_name(path.name+".phase14.tmp")
            temp.write_text(new,encoding="utf-8");temp.replace(path);written.append(rel)
    except OSError:
        for rel in reversed(written):
            old=backup/rel
            if old.exists():shutil.copy2(old,root/rel)
            else:(root/rel).unlink(missing_ok=True)
        raise
    print("Phase 14 integrated. Private backup:",backup.relative_to(root))
    for rel in changes:print(" -",rel)

if __name__=="__main__":main()
