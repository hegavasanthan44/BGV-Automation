"""Opt-in per-case recipient authorization for synthetic demonstrations."""
import argparse, ast, shutil
from pathlib import Path
from datetime import datetime

MARK = '# PHASE19_1_DYNAMIC_TEST_ROUTING'

def once(s,a,b):
    if s.count(a)!=1: raise ValueError('Expected exactly one anchor: '+a[:100])
    return s.replace(a,b,1)

def patch(rel,s):
    if MARK in s: return s
    if rel.endswith('role_email_service.py'):
        s=once(s,'route_digest,select_route','route_digest,select_route,normalized_routes')
        s=once(s,'def case_values(case):','''def dynamic_enabled():
    return os.getenv("BGV_DYNAMIC_TEST_RECIPIENTS", "false").strip().lower() == "true"

def stored_routes(payload):
    values=dict(payload)
    mode=values.pop("_authorization", None)
    if mode is None:
        return validate_routes(values,allowlist())
    if mode != "case_confirmed_test" or not dynamic_enabled():
        raise ValueError("Dynamic test routing disabled or invalid; sending blocked.")
    return normalized_routes(values)

def case_values(case):''')
        s=once(s,'routes=validate_routes(row.routes,allowlist())','routes=stored_routes(row.routes)')
        s=once(s,'routes=validate_routes(case_values(case),allowlist())\n    if routes!=validate_routes(expected,allowlist()):','''dynamic=dynamic_enabled()
    validate=normalized_routes if dynamic else lambda values:validate_routes(values,allowlist())
    routes=validate(case_values(case))
    if routes!=validate(expected):''')
        s=once(s,'routes=routes,fingerprint=route_digest(routes)','routes={**routes,"_authorization":"case_confirmed_test"} if dynamic else routes,fingerprint=route_digest(routes)')
    elif rel.endswith('agent_panel.py'):
        s=once(s,'All three must be distinct and listed in BGV_ROLE_TEST_INBOXES. Role routing is only for untouched fictional cases before enabling Vendor Closure.','All three must be distinct. With dynamic test routing enabled, explicitly authorize these exact registered addresses; otherwise the test allowlist applies. Only untouched synthetic cases before Vendor Closure are eligible.')
        s=once(s,'I control all displayed test inboxes and authorize role-specific test messages.','I control all displayed test inboxes or have explicit permission from their owners, and authorize role-specific test messages.')
    else: raise ValueError(rel)
    s=s.rstrip()+'\n'+MARK+'\n'; ast.parse(s,feature_version=(3,10)); return s

FILES=('backend/utils/role_email_service.py','frontend/agent_panel.py')
def plan(root):
    changes={}
    for rel in FILES:
        old=(root/rel).read_text(encoding='utf-8-sig'); new=patch(rel,old)
        if old!=new: changes[rel]=new
    p=root/'.gitignore'; old=p.read_text(encoding='utf-8-sig') if p.exists() else ''
    if '.phase19_1_backups/' not in old.splitlines(): changes['.gitignore']=old.rstrip()+'\n.phase19_1_backups/\n'
    return changes

def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--check',action='store_true'); args=parser.parse_args(); root=Path.cwd()
    changes=plan(root); print('Phase 19.1 planned edits:',len(changes))
    if args.check or not changes:return
    backup=root/'.phase19_1_backups'/datetime.now().strftime('%Y%m%d_%H%M%S_%f'); written=[]
    for rel in changes:
        p=root/rel
        if p.exists():
            dest=backup/rel; dest.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(p,dest)
    try:
        for rel,new in changes.items():
            p=root/rel; tmp=p.with_name(p.name+'.p191.tmp'); tmp.write_text(new,encoding='utf-8'); tmp.replace(p); written.append(rel)
    except OSError:
        for rel in reversed(written):
            p=root/rel; src=backup/rel
            if src.exists():shutil.copy2(src,p)
            else:p.unlink(missing_ok=True)
        raise
    print('Phase 19.1 integrated; backup:',backup)
if __name__=='__main__':main()
