"""Read-only media inventory for reference-led edits; no rendering or draft writes."""
from pathlib import Path
from fractions import Fraction
import argparse,hashlib,json,subprocess,shutil,sys

def digest(path):
 h=hashlib.sha256()
 with Path(path).open('rb') as f:
  for block in iter(lambda:f.read(8*1024*1024),b''):h.update(block)
 return h.hexdigest()

def probe(path,tool):
 p=Path(path).expanduser().resolve(strict=True)
 if not p.is_file():raise ValueError(f'Not a file: {p}')
 before=digest(p)
 r=subprocess.run([str(tool),'-v','error','-show_format','-show_streams','-of','json',str(p)],capture_output=True,encoding='utf-8',errors='replace',timeout=90)
 if r.returncode:raise ValueError(f'Probe failed: {p}: {r.stderr[-1200:]}')
 raw=json.loads(r.stdout);video=next((s for s in raw.get('streams',[])if s.get('codec_type')=='video'),None)
 if not video:raise ValueError(f'No video stream: {p}')
 if digest(p)!=before:raise ValueError(f'Input changed during probe: {p}')
 duration=video.get('duration')or raw['format'].get('duration')
 fps=video.get('avg_frame_rate')or video.get('r_frame_rate')
 if not duration or Fraction(fps)<=0:raise ValueError(f'Missing usable video duration/rate: {p}')
 return dict(path=str(p),sha256=before,duration_us=round(float(duration)*1e6),fps=fps,width=video.get('width'),height=video.get('height'),has_audio=any(s.get('codec_type')=='audio' for s in raw['streams']),cadence='stream_metadata_only_not_full_pts_validation',probe=raw)

def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--reference');ap.add_argument('--source',action='append',required=True,help='ID=path; repeat per source');ap.add_argument('--output',required=True);ap.add_argument('--ffprobe');a=ap.parse_args()
 out=Path(a.output).expanduser().resolve()
 if out.exists():raise ValueError(f'Output already exists: {out}')
 tool=a.ffprobe or shutil.which('ffprobe')
 if not tool or not Path(tool).is_file():raise ValueError('ffprobe unavailable; supply --ffprobe with the current absolute path')
 sources={}
 for value in a.source:
  label,sep,path=value.partition('=')
  if not sep or not label or label in sources:raise ValueError(f'Invalid or duplicate source ID: {value}')
  sources[label]=probe(path,tool)
 result=dict(schema_version=1,status='SOURCE_INVENTORY_RECORDED',reference=probe(a.reference,tool)if a.reference else None,sources=sources,ffprobe=str(tool),limits='Technical inventory only; content, exact cuts, cadence and hearing not verified.')
 out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf-8');print(json.dumps({'status':result['status'],'output':str(out),'sources':len(sources)},ensure_ascii=False))

if __name__=='__main__':
 try:main()
 except (ValueError,OSError,subprocess.SubprocessError,json.JSONDecodeError)as e:print(str(e),file=sys.stderr);raise SystemExit(1)
