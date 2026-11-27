"""Stage explicit files outside a draft, CAS commit, and conditionally roll back own writes."""
from pathlib import Path
import argparse,json,shutil,os,sys
from preflight import digest
def load(p):return json.loads(Path(p).read_text('utf-8-sig'))
def save(p,d):Path(p).write_text(json.dumps(d,ensure_ascii=False,indent=2),'utf-8')
def inside(root,rel):
 if not isinstance(rel,str)or not rel or ':'in rel or Path(rel).is_absolute()or '..'in Path(rel).parts:raise ValueError('Unsafe relative target')
 p=(root/rel).resolve();p.relative_to(root.resolve());return p
def scan(root):return {p.relative_to(root).as_posix():digest(p)for p in root.rglob('*')if p.is_file()}
def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('action',choices=['stage','commit']);ap.add_argument('--work',required=True);ap.add_argument('--root');ap.add_argument('--file',action='append',help='relative-target=reviewed-candidate');a=ap.parse_args();w=Path(a.work).resolve()
 if a.action=='stage':
  if not a.root or not a.file:raise ValueError('stage needs root and explicit files')
  root=Path(a.root).resolve(strict=True)
  try:w.relative_to(root)
  except ValueError:pass
  else:raise ValueError('Transaction work must be outside draft')
  if w.exists():raise ValueError('Transaction work already exists')
  before=scan(root);files={};w.mkdir(parents=True)
  for value in a.file:
   rel,sep,source=value.partition('=')
   if not sep or rel in files:raise ValueError('Invalid/duplicate file mapping')
   dst=inside(root,rel);src=Path(source).resolve(strict=True);staged=inside(w/'staged',rel);staged.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src,staged)
   files[rel]=digest(staged)
   if dst.exists():
    if not dst.is_file()or rel not in before:raise ValueError('Target is not an ordinary recorded file')
    backup=inside(w/'backup',rel);backup.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(dst,backup)
    if digest(backup)!=before[rel]:raise ValueError('Target changed during backup')
  if scan(root)!=before:raise ValueError('Draft changed while staging')
  save(w/'transaction.json',dict(status='STAGED_NOT_COMMITTED',root=str(root),before=before,files=files,written=[]))
 else:
  p=w/'transaction.json';t=load(p);root=Path(t['root']).resolve(strict=True)
  if t['status']!='STAGED_NOT_COMMITTED' or scan(root)!=t['before']:raise ValueError('CAS_FAILED_OR_TRANSACTION_ALREADY_USED')
  if any(digest(inside(w/'staged',r))!=h for r,h in t['files'].items()):raise ValueError('Reviewed staged bytes changed')
  written=[]
  try:
   for rel,h in t['files'].items():
    dst=inside(root,rel)
    if rel in t['before']:
     if not dst.is_file()or digest(dst)!=t['before'][rel]:raise ValueError('Concurrent target change')
    elif dst.exists():raise ValueError('New target collision')
    dst.parent.mkdir(parents=True,exist_ok=True);os.replace(inside(w/'staged',rel),dst);written.append(rel);t.update(status='COMMITTING',written=written.copy());save(p,t)
   after=scan(root);expected=dict(t['before']);expected.update(t['files'])
   if after!=expected:raise ValueError('Unexpected saved draft change')
   t.update(status='FILES_COMMITTED_NOT_NATIVE_OR_MEDIA_VERIFIED',after=after);save(p,t)
  except Exception as e:
   rollback=[]
   for rel in reversed(written):
    dst=inside(root,rel)
    if not dst.is_file()or digest(dst)!=t['files'][rel]:rollback.append([rel,'SKIPPED_CONCURRENT_CHANGE']);continue
    if rel in t['before']:
     b=inside(w/'backup',rel)
     if digest(b)!=t['before'][rel]:rollback.append([rel,'BACKUP_CHANGED']);continue
     restore=inside(w/'restore',rel);restore.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(b,restore);os.replace(restore,dst);rollback.append([rel,'RESTORED'])
    else:dst.unlink();rollback.append([rel,'REMOVED_OWN_FILE'])
   t.update(status='FAILED_ROLLBACK_ATTEMPTED',error=str(e),rollback=rollback);save(p,t);raise
 print(json.dumps(dict(status=load(w/'transaction.json')['status'],transaction=str(w/'transaction.json'))))
if __name__=='__main__':
 try:main()
 except (ValueError,KeyError,OSError,TypeError)as e:print(str(e),file=sys.stderr);raise SystemExit(1)
