"""Apply only checked recruiter status notification changes. No data or configuration changes during merge."""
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
    comparison=root/"backend/utils/visual_comparison.py"
    if not comparison.is_file() or 'VERSION = "15.1-gemini"' not in canonical(comparison):
        raise SystemExit("Apply the Gemini comparison upgrade first; no files changed.")
    if not (root/"backend/utils/original_vendor_service.py").is_file():
        raise SystemExit("Apply the original vendor handoff upgrade first; no files changed.")
    if not (root/'backend/utils/vendor_report_pdf.py').is_file() and not (root/'tests/test_vendor_report_generation.py').is_file():
        raise SystemExit('Apply the vendor report generation merge first; no files changed.')
    if not (root/'backend/utils/original_case_email_service.py').is_file():
        raise SystemExit('Apply the dynamic case email merge first; no files changed.')
    if not (root/'backend/utils/case_email_templates.py').is_file():
        raise SystemExit('Apply the company-specific email merge first; no files changed.')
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
    print(f'Recruiter status notification merge preflight passed; planned edits: {len(changes)}')
    for rel,_,_ in changes: print(' - '+rel)
    if args.check or not changes: return
    backup=Path(tempfile.mkdtemp(prefix='bgv-recruiter-notices-'))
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
    print('Recruiter status notification merge applied. Original files backed up at: '+str(backup))
    print('No configuration, case data, mail or secrets changed by the installer. No database changes are required. Existing reminder settings and routes are unchanged.')

if __name__=='__main__':
    main()
