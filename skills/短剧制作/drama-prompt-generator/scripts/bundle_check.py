"""Read-only payload coverage and byte check, including presets."""
import hashlib
import json
from pathlib import Path


def tree_hash(rows):
    serialized = json.dumps(rows, ensure_ascii=False, sort_keys=True, separators=(',', ':'))
    return hashlib.sha256(serialized.encode('utf-8')).hexdigest()


def check(root=None):
    root=Path(root) if root else Path(__file__).resolve().parents[1]
    manifest=json.loads((root/'bundle-manifest.json').read_text(encoding='utf-8-sig'))
    rows=manifest['files'];paths=[r['path'] for r in rows];errors=[]
    if len(paths)!=len(set(paths)):errors.append('DUPLICATE_PATH')
    actual = {
        p.relative_to(root).as_posix() for p in root.rglob('*')
        if p.is_file() and p != root / 'bundle-manifest.json'
        and not (p.parent.name == '__pycache__' and p.suffix == '.pyc')
    }
    if actual!=set(paths):errors.append('PAYLOAD_COVERAGE_MISMATCH')
    for row in rows:
        p=root/row['path']
        if not p.resolve().is_relative_to(root.resolve()):errors.append('PATH_ESCAPE');continue
        if not p.is_file():errors.append('MISSING:'+row['path']);continue
        if p.stat().st_size!=row['bytes'] or hashlib.sha256(p.read_bytes()).hexdigest()!=row['sha256']:
            errors.append('BYTES_CHANGED:'+row['path'])
    tree = tree_hash(rows)
    if tree!=manifest.get('tree_sha256'):errors.append('TREE_MISMATCH')
    return {'status':'BUNDLE_BYTES_CURRENT' if not errors else 'BLOCKED','errors':errors,
            'covered_files':len(rows),'tree_sha256':tree,'scope':'bytes and coverage only'}


if __name__=='__main__':
    result=check();print(json.dumps(result,ensure_ascii=False,indent=2));raise SystemExit(bool(result['errors']))
