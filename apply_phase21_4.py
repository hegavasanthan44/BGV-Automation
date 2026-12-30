"""Merge Phase 21.4 only into the matching Phase 21.3 project."""
import argparse
import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path

SOURCE = Path(__file__).resolve().parent

def normalized_sha(path):
    return hashlib.sha256(path.read_text(encoding="utf-8-sig").encode("utf-8")).hexdigest()

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", type=Path, required=True)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    root = args.project.resolve()
    manifest = json.loads((SOURCE/"phase21_4_manifest.json").read_text(encoding="utf-8"))
    if not (root/"backend/main.py").is_file() or not (root/"frontend/workflow_panel.py").is_file():
        raise SystemExit("Project root not found. Specify the current pwc-bgv-automation folder.")
    planned = []
    for rel, digests in manifest.items():
        source, target = SOURCE/rel, root/rel
        if not target.is_file() or normalized_sha(source) != digests["after"]:
            raise SystemExit(f"Preflight failed for {rel}. No edits applied.")
        current = normalized_sha(target)
        if current == digests["after"]:
            continue
        if current != digests["before"]:
            raise SystemExit(f"Preflight failed: {rel} differs from Phase 21.3. Compare your local edits before merging. No edits applied.")
        planned.append(rel)
    test = "tests/test_phase21_4_all_cases.py"
    if (root/test).exists():
        if normalized_sha(root/test) != normalized_sha(SOURCE/test):
            raise SystemExit(f"Existing {test} differs. No edits applied.")
    else:
        planned.append(test)
    print(f"Phase 21.4 planned edits: {len(planned)}")
    if args.check or not planned:
        return
    backup = Path(tempfile.mkdtemp(prefix="bgv_phase21_4_backup_"))
    created, changed = [], []
    try:
        for rel in planned:
            target = root/rel
            if target.exists():
                saved = backup/rel
                saved.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(target, saved)
                changed.append(rel)
            else:
                created.append(rel)
        for rel in planned:
            target = root/rel
            target.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(prefix=".phase21_4_", dir=target.parent)
            os.close(fd)
            try:
                shutil.copyfile(SOURCE/rel, tmp)
                os.replace(tmp, target)
            finally:
                if os.path.exists(tmp):
                    os.unlink(tmp)
    except Exception:
        for rel in changed:
            shutil.copy2(backup/rel, root/rel)
        for rel in created:
            (root/rel).unlink(missing_ok=True)
        raise
    print("Phase 21.4 merged. Existing files backed up outside the repository.")
    print(f"Backup: {backup}")

if __name__ == "__main__":
    main()
