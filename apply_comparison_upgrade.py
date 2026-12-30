"""Apply only checked AI-module files. No .env, secrets, data or database edits."""
import argparse
import ast
import hashlib
import json
import shutil
import tempfile
from pathlib import Path

def canonical(path):
    return path.read_text(encoding='utf-8-sig')

def digest(path):
    return hashlib.sha256(canonical(path).encode('utf-8')).hexdigest()

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--project',type=Path,default=Path.cwd())
    parser.add_argument('--check',action='store_true')
    args=parser.parse_args()
    root=args.project.resolve()
    bundle=Path(__file__).resolve().parent
    manifest=json.loads((bundle/'manifest.json').read_text(encoding='utf-8'))
    if not (root/'backend/main.py').is_file():
        raise SystemExit('Not the project root. Run from pwc-bgv-automation.')
    policy=root/'backend/utils/gemini_original_policy.py'
    if not policy.is_file():
        raise SystemExit('Original Gemini policy is missing. Stop; Phase 21.4 is required.')
    symbols={n.name for n in ast.parse(canonical(policy)).body if isinstance(n,ast.FunctionDef)}
    if not {'visual_approved','visual_consented','original_case','in_scope','visual_requirements','limit'}<=symbols:
        raise SystemExit('Phase 21.4 policy contract is missing. No changes made.')
    if not (root/'backend/utils/visual_fixtures.py').is_file():
        raise SystemExit('Phase 21.2 synthetic fixture metadata missing. No changes made.')
    # The current direct-file startup repair is a prerequisite.
    pipeline=root/'backend/utils/review_pipeline.py'
    visual=root/'backend/utils/visual_document.py'
    for path, required in ((pipeline, "review_bytes"), (visual, "def review_bytes(")):
        if not path.is_file() or required not in canonical(path):
            raise SystemExit("Apply the Gemini startup repair first; no files changed.")
    if not (root/"backend/utils/automatic_gemini.py").is_file() or "def automatic_approved(" not in canonical(policy):
        raise SystemExit("Apply the automatic Gemini merge first; no files changed.")
    changes=[]
    conflicts=[]
    for rel,meta in manifest.items():
        src=bundle/rel
        dst=root/rel
        if not dst.resolve().is_relative_to(root):
            conflicts.append(rel+' (outside project)')
            continue
        ast.parse(canonical(src),filename=rel,feature_version=(3,10))
        if digest(src)!=meta['new']:
            conflicts.append(rel+' (bundle checksum mismatch)')
            continue
        if dst.exists():
            old=digest(dst)
            if old==meta['new']: continue
            if old not in meta['accepted']:
                conflicts.append(rel+' (unexpected local version)')
                continue
        elif not meta['allow_missing']:
            conflicts.append(rel+' (missing)')
            continue
        changes.append((rel,src,dst))
    if conflicts:
        print('Preflight failed. No files were changed:')
        for item in conflicts: print(' - '+item)
        raise SystemExit(1)
    print(f'Gemini comparison upgrade preflight passed; planned edits: {len(changes)}')
    for rel,_,_ in changes: print(' - '+rel)
    if args.check or not changes: return
    backup=Path(tempfile.mkdtemp(prefix='bgv-gemini-comparison-'))
    changed=[]
    try:
        for rel,src,dst in changes:
            if dst.exists():
                saved=backup/rel
                saved.parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(dst,saved)
        for rel,src,dst in changes:
            dst.parent.mkdir(parents=True,exist_ok=True)
            changed.append((rel,dst))
            shutil.copyfile(src,dst)
        for rel,_,dst in changes:
            if digest(dst)!=manifest[rel]['new']:
                raise RuntimeError('Post-write checksum failed: '+rel)
    except Exception:
        for rel,dst in reversed(changed):
            saved=backup/rel
            if saved.is_file(): shutil.copy2(saved,dst)
            elif dst.exists(): dst.unlink()
        raise
    print('Gemini comparison upgrade applied. Original files backed up at: '+str(backup))
    print('No configuration, case data, database schema, mail or secrets were changed.')

if __name__=='__main__':
    main()
