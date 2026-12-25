"""Idempotent local source integration with backups. No network or DB writes."""
import ast
import re
import shutil
from datetime import datetime,timezone
from pathlib import Path

PORTALS={"frontend/app.py":'("admin", "recruiter")',
         "frontend/review_app.py":'("admin", "recruiter", "reviewer")'}
CLIENTS=["frontend/api_client.py","frontend/app.py","frontend/review_app.py","frontend/workflow_panel.py",
         "frontend/email_panel.py","frontend/vendor_panel.py","frontend/agent_panel.py","frontend/monitoring_panel.py"]
REPLACEMENTS={k:"staff_"+k for k in ("request","get","post","put","delete","patch")}
MARKER="# PHASE9_SECURITY_INSTALL"

def offset(source,line,col):
    lines=source.splitlines(keepends=True)
    # AST col_offset is UTF-8 bytes rather than characters.
    return sum(len(s) for s in lines[:line-1])+len(lines[line-1].encode("utf-8")[:col].decode("utf-8"))

def add_import(source,statement):
    tree=ast.parse(source)
    n=0
    for item in tree.body:
        if isinstance(item,ast.Expr) and isinstance(item.value,ast.Constant) and isinstance(item.value.value,str) and n==0:
            n=item.end_lineno
        elif isinstance(item,ast.ImportFrom) and item.module=="__future__":n=item.end_lineno
        else:break
    lines=source.splitlines(keepends=True)
    lines.insert(n,statement+"\n")
    return "".join(lines)

def patch_client(source,roles=None):
    tree=ast.parse(source);edits=[];names=set()
    for node in ast.walk(tree):
        if isinstance(node,ast.ImportFrom) and node.module=="requests":
            if any(a.name in REPLACEMENTS or a.name in ("Session","*") for a in node.names):
                raise ValueError("Nonstandard direct requests import; inspect manually.")
        if isinstance(node,ast.Call) and isinstance(node.func,ast.Attribute) and isinstance(node.func.value,ast.Name) and node.func.value.id=="requests":
            if node.func.attr in ("Session","session"):raise ValueError("Nonstandard HTTP session; inspect manually.")
            replacement=REPLACEMENTS.get(node.func.attr)
            if replacement:
                fn=node.func;edits.append((offset(source,fn.lineno,fn.col_offset),offset(source,fn.end_lineno,fn.end_col_offset),replacement))
                names.add(replacement)
    for start,end,replacement in sorted(edits,reverse=True):source=source[:start]+replacement+source[end:]
    if names:
        source=add_import(source,"from staff_auth import "+", ".join(sorted(names)))
    if roles and "# PHASE9_STAFF_GATE" not in source:
        tree=ast.parse(source)
        anchors=[n for n in tree.body if isinstance(n,ast.Expr) and isinstance(n.value,ast.Call)
                 and isinstance(n.value.func,ast.Attribute) and isinstance(n.value.func.value,ast.Name)
                 and n.value.func.value.id=="st" and n.value.func.attr=="set_page_config"]
        if len(anchors)!=1:raise ValueError("Expected exactly one top-level st.set_page_config call.")
        lines=source.splitlines(keepends=True)
        lines.insert(anchors[0].end_lineno,"\n# PHASE9_STAFF_GATE\nfrom staff_auth import require_staff\nrequire_staff("+roles+")\n")
        source="".join(lines)
    ast.parse(source,feature_version=(3,10))
    return source

def patch_main(source):
    if MARKER not in source:
        source=source.rstrip()+"\n\n"+MARKER+"\nfrom backend.security_install import install_security\ninstall_security(app)\n"
    ast.parse(source,feature_version=(3,10))
    return source

def main():
    root=Path.cwd()
    todo={}
    for rel in ["backend/main.py",*CLIENTS]:
        path=root/rel
        if not path.is_file():raise SystemExit("Missing expected project file: "+rel+"; run from your project root.")
        old=path.read_text(encoding="utf-8-sig")
        try:new=patch_main(old) if rel=="backend/main.py" else patch_client(old,PORTALS.get(rel))
        except ValueError as e:raise SystemExit(rel+": "+str(e)+" No changes applied.")
        if old!=new:todo[rel]=new
    ignore=root/".gitignore"
    old=ignore.read_text(encoding="utf-8-sig") if ignore.exists() else ""
    required=[".env","secrets/",".phase9_backups/","__pycache__/","*.pyc","BGV_Monitoring.pdf","BGV_Monitoring.xlsx","*_TEST.zip"]
    missing=[r for r in required if r not in old.splitlines()]
    if missing:todo[".gitignore"]=old.rstrip()+"\n\n# Phase 9 private local files\n"+"\n".join(missing)+"\n"
    if not todo:print("Phase 9 integration already applied.");return
    backup=root/".phase9_backups"/datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    for rel in todo:
        p=root/rel
        if p.exists():
            target=backup/rel;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,target)
    written=[]
    try:
        for rel,new in todo.items():
            p=root/rel;temp=p.with_name(p.name+".phase9.tmp")
            temp.write_text(new,encoding="utf-8");temp.replace(p);written.append(rel)
    except OSError:
        for rel in reversed(written):
            p=root/rel;original=backup/rel
            if original.exists():shutil.copy2(original,p)
            else:p.unlink(missing_ok=True)
        raise
    print("Phase 9 integration applied to:")
    for rel in todo:print(" -",rel)
    print("Private original-file backup:",backup.relative_to(root))

if __name__=="__main__":main()
