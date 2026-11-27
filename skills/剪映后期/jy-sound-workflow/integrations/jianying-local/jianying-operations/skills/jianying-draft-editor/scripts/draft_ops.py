"""File-based Jianying draft edits. Prepare -> compare-and-swap apply -> restore.

Standard library only. Native encrypted drafts use the separately configured,
locally installed codec in a child process. This module performs no UI actions,
speech recognition, network calls or media rendering.
"""
from __future__ import annotations
import argparse
import copy
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path

SKILL=Path(__file__).resolve().parents[1]
CONFIG=Path.home()/'.codex/config/jianying-draft-editor.json'
TOKEN=re.compile(r"[\w]+(?:['’][\w]+)?",re.UNICODE)

class DraftError(Exception):pass
def require(ok,message):
 if not ok:raise DraftError(message)
def uid():return str(uuid.uuid4()).upper()
def now():return datetime.now(timezone.utc).isoformat()
def read_json(path):return json.loads(Path(path).read_text(encoding='utf-8-sig'))
def encoded(data):return json.dumps(data,ensure_ascii=False,separators=(',',':')).encode('utf8')
def sha_bytes(data):return hashlib.sha256(data).hexdigest()
def sha(path):return sha_bytes(Path(path).read_bytes())
def save(path,data):
 path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
 temp=path.with_name(path.name+'.'+uuid.uuid4().hex+'.tmp');temp.write_bytes(encoded(data));os.replace(temp,path)
def setting(args=None):
 cfg=read_json(CONFIG) if CONFIG.exists() else {}
 if args is not None and getattr(args,'codec_dir',None):cfg['codec_dir']=str(Path(args.codec_dir).resolve())
 return cfg
def us(value):
 n=float(value);require(math.isfinite(n) and n>=0,'Time must be a finite nonnegative number of seconds')
 return round(n*1_000_000)
def frames(value,fps):return round(round(value*fps/1_000_000)*1_000_000/fps)
def parse_fps(value):
 if value is None or value=='':return None
 require(not isinstance(value,bool),'Frame rate must be a positive number')
 try:rate=float(Fraction(str(value)))
 except (TypeError,ValueError,ZeroDivisionError,OverflowError):raise DraftError('Frame rate must be a positive number or a fraction such as 30000/1001')
 require(math.isfinite(rate) and rate>0,'Frame rate must be a positive finite number')
 return rate
def embedded_fps(doc):
 value=doc.get('fps')
 return None if value in (None,'',0,'0') else parse_fps(value)
def frame_points(doc):
 points=[]
 for track,segment in all_segments(doc):
  if track.get('type')!='video':continue
  tr=segment.get('target_timerange') or {}
  start,duration=tr.get('start',0),tr.get('duration')
  if isinstance(start,int) and isinstance(duration,int) and not isinstance(start,bool) and not isinstance(duration,bool):
   points.extend((start,start+duration))
 return [point for point in points if point>0]
def fps_candidates(doc):
 points=frame_points(doc)
 if not points:return []
 rates=[24,25,30,50,60]
 return [rate for rate in rates if all(abs(point-frames(point,rate))<=2 for point in points)]
def resolve_fps(doc,override=None):
 stored=embedded_fps(doc)
 supplied=parse_fps(override)
 if stored is not None and supplied is not None:
  require(abs(stored-supplied)<1e-6,'--fps conflicts with the frame rate stored in the draft')
 if stored is not None:return stored,'draft'
 if supplied is not None:
  points=frame_points(doc)
  if len(points)>=8:
   aligned=sum(abs(point-frames(point,supplied))<=2 for point in points)
   require(aligned/len(points)>=0.95,'--fps conflicts with the existing video timeline frame grid')
  return supplied,'override'
 return None,'unresolved'
def required_fps(state):
 require(state['fps'] is not None,'Draft has no stored frame rate; inspect fps_candidates, then pass an explicitly verified --fps for frame-aligned edits')
 return state['fps']
def norm(text):return [x.lower().replace('’',"'") for x in TOKEN.findall(text)]
def checked_child(root,relative):
 p=(Path(root)/relative).resolve();require(p.is_relative_to(Path(root).resolve()),'Path escapes the project or receipt directory');return p
def codec(mode,source,destination,cfg):
 folder=cfg.get('codec_dir');require(folder and (Path(folder)/'videoeditor.dll').is_file(),'Encrypted draft requires --codec-dir or a configured local codec directory')
 expected=cfg.get('codec_videoeditor_sha256')
 if expected:require(sha(Path(folder)/'videoeditor.dll')==expected,'Configured native codec changed; revalidate this codec before editing')
 helper=SKILL/'scripts/vendor/draft_crypto.py'
 p=subprocess.run([sys.executable,str(helper),mode,str(source),str(destination),'--jy-install-dir',str(folder)],capture_output=True,timeout=120)
 require(p.returncode==0,'Native codec failed or is incompatible; target files were not written')
 require(Path(destination).is_file(),'Native codec returned no output')
def decode_bytes(payload,cfg):
 try:
  data=json.loads(payload.decode('utf-8-sig'));require(isinstance(data,dict),'Draft JSON must be an object');return data,'json'
 except (UnicodeError,json.JSONDecodeError):pass
 with tempfile.TemporaryDirectory(prefix='jianying-draft-read-') as td:
  source=Path(td)/'in.bin';dest=Path(td)/'out.json';source.write_bytes(payload);codec('--dec',source,dest,cfg)
  data=read_json(dest);require(isinstance(data,dict),'Decoded draft must be an object');return data,'native'
def encode_data(data,kind,cfg):
 if kind=='json':return encoded(data)
 require(kind=='native','Unknown draft encoding')
 with tempfile.TemporaryDirectory(prefix='jianying-draft-write-') as td:
  src=Path(td)/'in.json';dst=Path(td)/'out.bin';src.write_bytes(encoded(data));codec('--enc',src,dst,cfg);payload=dst.read_bytes()
  recovered,_=decode_bytes(payload,cfg);require(recovered==data,'Encrypted draft roundtrip mismatch');return payload
def path_for_media(value,project):
 value=re.sub(r'^##_draftpath_placeholder_[^#]+_##',str(project).replace('\\','/'),value)
 path=Path(value);return path.resolve() if path.is_absolute() else (Path(project)/path).resolve()
def material_index(doc):
 return {m['id']:(category,m) for category,values in doc.get('materials',{}).items() if isinstance(values,list) for m in values if isinstance(m,dict) and 'id' in m}
def all_segments(doc):return [(t,s) for t in doc.get('tracks',[]) for s in t.get('segments',[])]
def read_project(project,cfg,timeline_id=None,fps_override=None):
 project=Path(project).resolve();require(project.is_dir(),'Project directory does not exist')
 root_file=project/'draft_content.json';require(root_file.is_file(),'Project draft_content.json is missing')
 root_bytes=root_file.read_bytes();root_doc,root_kind=decode_bytes(root_bytes,cfg)
 meta_file=project/'Timelines/project.json';timeline_meta=read_json(meta_file) if meta_file.exists() else None
 main=timeline_meta.get('main_timeline_id') if timeline_meta else root_doc.get('id')
 selected=timeline_id or main;require(isinstance(selected,str) and selected,'No unambiguous timeline ID')
 require('/' not in selected and '\\' not in selected and selected not in ['.','..'],'Invalid timeline ID')
 if timeline_meta:
  valid={t['id'] for t in timeline_meta.get('timelines',[]) if not t.get('is_marked_delete')}
  require(selected in valid,'Selected timeline is absent or deleted')
 timeline_file=project/'Timelines'/selected/'draft_content.json'
 if timeline_file.exists():
  payload=timeline_file.read_bytes();doc,kind=decode_bytes(payload,cfg)
  require(doc.get('id')==selected,'Timeline file ID does not match metadata')
 else:
  require(root_doc.get('id')==selected,'Selected timeline file is missing');doc,kind=root_doc,root_kind
 targets=[{'relative':str(timeline_file.relative_to(project)),'encoding':kind,'sha256':sha(timeline_file)}] if timeline_file.exists() else []
 if root_doc.get('id')==selected:
  require(root_doc==doc,'Root and selected timeline differ; resolve the latest version before writing')
  targets.insert(0,{'relative':'draft_content.json','encoding':root_kind,'sha256':sha_bytes(root_bytes)})
 require(targets,'No writable file for the selected timeline')
 watches={x['relative']:x['sha256'] for x in targets}
 if meta_file.exists():watches[str(meta_file.relative_to(project))]=sha(meta_file)
 native_meta=project/'draft_meta_info.json'
 if native_meta.exists():watches['draft_meta_info.json']=sha(native_meta)
 require(root_file.read_bytes()==root_bytes,'Project changed while being read; retry from current state')
 fps,source=resolve_fps(doc,fps_override)
 return {'project':str(project),'timeline_id':selected,'main_timeline_id':main,'doc':doc,'targets':targets,'watches':watches,'locked':(project/'.locked').exists(),'fps':fps,'fps_source':source,'fps_candidates':fps_candidates(doc)}
def find_track(doc,track_id=None,name=None,kind=None):
 matches=[t for t in doc.get('tracks',[]) if (track_id is None or t['id']==track_id) and (name is None or t.get('name')==name) and (kind is None or t['type']==kind)]
 require(len(matches)==1,'Track selection must match exactly one track');return matches[0]
def find_segment(doc,segment_id):
 matches=[(t,s) for t,s in all_segments(doc) if s['id']==segment_id];require(len(matches)==1,'Segment ID must match exactly one segment');return matches[0]
def native_text(doc,segment):return json.loads(material_index(doc)[segment['material_id']][1]['content'])['text']
def time_range(seg,key='target_timerange'):
 value=seg.get(key) or {};return {'start':value.get('start',0),'duration':value.get('duration',0)}
def duration_of(doc):return max((time_range(s)['start']+time_range(s)['duration'] for _,s in all_segments(doc)),default=0)
def validate(doc,project=None,baseline=None):
 require(isinstance(doc.get('tracks'),list) and isinstance(doc.get('materials'),dict),'Unsupported draft structure')
 embedded_fps(doc)
 mats=material_index(doc);seen=set();missing=[];dangling=[]
 old_dangling=set()
 if baseline:
  om=material_index(baseline)
  old_dangling={r for _,s in all_segments(baseline) for r in s.get('extra_material_refs',[]) if r not in om}
 for track in doc['tracks']:
  require(track.get('id') and track.get('type'),'Track ID/type is missing')
  segments=sorted(track.get('segments',[]),key=lambda s:time_range(s)['start']);previous=0
  for s in segments:
   require(s['id'] not in seen,'Duplicate segment ID');seen.add(s['id'])
   tr=time_range(s);require(isinstance(tr['start'],int) and isinstance(tr['duration'],int),'Timing must use integer microseconds')
   require(tr['start']>=0 and tr['duration']>0,'Invalid segment time range')
   require(tr['start']>=previous-2,'Overlapping segments within the same track');previous=tr['start']+tr['duration']
   require(s['material_id'] in mats,'Unresolved primary material reference')
   for r in s.get('extra_material_refs',[]):
    if r not in mats and r not in old_dangling:dangling.append(r)
   if track['type']=='text':require(bool(native_text(doc,s).strip()),'Empty subtitle text')
 if baseline:require(not dangling,'An edit introduced dangling extra material references')
 if project:
  for category in ['videos','audios']:
   for m in doc['materials'].get(category,[]):
    if m.get('path') and not path_for_media(m['path'],project).is_file():missing.append(m['path'])
 return {'tracks':len(doc['tracks']),'segments':len(seen),'duration_s':doc.get('duration',0)/1e6,'missing_media':missing,'new_dangling_references':sorted(set(dangling))}
def inspect_project(args,cfg):
 state=read_project(args.project,cfg,args.timeline_id,getattr(args,'fps',None));doc=state['doc'];mats=material_index(doc)
 result={k:v for k,v in state.items() if k not in ['doc','watches']};result['validation']=validate(doc,args.project)
 result['tracks']=[]
 for t in doc['tracks']:
  track={k:t.get(k) for k in ['id','type','name']};track['segments']=[]
  for s in t.get('segments',[]):
   row={'id':s['id'],'material_id':s['material_id'],'target':time_range(s),'source':time_range(s,'source_timerange') if s.get('source_timerange') else None}
   if t['type']=='text':row['text']=native_text(doc,s)
   else:row['path']=mats.get(s['material_id'],('',{}))[1].get('path')
   track['segments'].append(row)
  result['tracks'].append(track)
 if args.out:save(args.out,result)
 return result
def preset_from(doc,segment_id):
 track,seg=find_segment(doc,segment_id);require(track['type']=='text','Style source must be a text segment')
 mat=copy.deepcopy(material_index(doc)[seg['material_id']][1]);mat.pop('id',None);mat['group_id']=''
 rich=json.loads(mat['content']);rich['text']=''
 for style in rich.get('styles',[]):style['range']=[0,0]
 mat['content']=json.dumps(rich,ensure_ascii=False,separators=(',',':'));mat['words']={};mat['current_words']={}
 spec=copy.deepcopy(seg)
 for key in ['id','material_id','target_timerange','source_timerange','render_index','track_render_index']:spec.pop(key,None)
 refs={};index=material_index(doc)
 for rid in seg.get('extra_material_refs',[]):
  require(rid in index,'Style has an unresolved reference');category,m=index[rid];refs.setdefault(category,[]).append(copy.deepcopy(m))
 return {'schema_version':1,'preset_name':'exported-native-subtitle-style','canvas':copy.deepcopy(doc.get('canvas_config',{})),'material_template':mat,'segment_template':spec,'referenced_materials':refs}
def load_style(path,cfg,font=None):
 if path is None:path=cfg.get('default_style')
 require(path and Path(path).is_file(),'Supply --style or configure default_style')
 data=read_json(path);require('material_template' in data and 'segment_template' in data,'Invalid native subtitle style preset')
 material=data['material_template'];rich=json.loads(material['content'])
 resolved_font=font or cfg.get('font_path')
 def font_path(value):
  if value=='${font_path}':require(resolved_font,'Style needs --font or configured font_path');return str(Path(resolved_font).resolve())
  return value
 for style in rich.get('styles',[]):
  if style.get('font',{}).get('path'):
   style['font']['path']=str(Path(font).resolve()) if font else font_path(style['font']['path'])
   require(Path(style['font']['path']).is_file(),'Style font file is unavailable; provide --font')
 if material.get('font_path'):material['font_path']=str(Path(font).resolve()) if font else font_path(material['font_path'])
 material['content']=json.dumps(rich,ensure_ascii=False,separators=(',',':'))
 return data,{'path':str(Path(path).resolve()),'sha256':sha(path)}
def material_for_text(template,text,id=None):
 mat=copy.deepcopy(template);mat['id']=id or uid();mat['group_id']=''
 rich=json.loads(mat['content']);rich['text']=text
 for s in rich.get('styles',[]):s['range']=[0,len(text.encode('utf-16-le'))//2]
 mat['content']=json.dumps(rich,ensure_ascii=False,separators=(',',':'));mat['words']={};mat['current_words']={};return mat
def import_style_refs(doc,preset,segment):
 mapping={}
 for category,values in preset.get('referenced_materials',{}).items():
  for row in values:
   m=copy.deepcopy(row);newid=uid();mapping[m['id']]=newid;m['id']=newid;doc['materials'].setdefault(category,[]).append(m)
 segment['extra_material_refs']=[mapping[r] for r in preset['segment_template'].get('extra_material_refs',[]) if r in mapping]
 require(len(segment['extra_material_refs'])==len(preset['segment_template'].get('extra_material_refs',[])),'Style references are incomplete')
def parse_srt(path):
 content=Path(path).read_text(encoding='utf-8-sig');cues=[]
 def stamp(x):
  h,m,s,ms=map(int,re.split('[:,.]',x));return ((h*60+m)*60+s)*1_000_000+ms*1000
 for block in re.split(r'\r?\n\s*\r?\n',content.strip()):
  lines=block.splitlines();require(len(lines)>=3,'Invalid SRT block')
  matches=re.findall(r'\d{2,}:\d{2}:\d{2}[,.]\d{3}',lines[1]);require(len(matches)==2,'Invalid SRT timestamp')
  start,end=map(stamp,matches);text='\n'.join(lines[2:]).strip();require(text and end>start>=0,'Invalid SRT caption')
  require(not cues or start>=cues[-1]['end'],'SRT captions overlap')
  cues.append({'start':start,'end':end,'text':text})
 require(cues,'No SRT captions');return cues
def depend(path):return {'path':str(Path(path).resolve()),'sha256':sha(path)}
def start_prepare(args,cfg):
 state=read_project(args.project,cfg,args.timeline_id,getattr(args,'fps',None));out=Path(args.out).resolve();require(not (out/'manifest.json').exists(),'Output already contains a prepared operation; use a new output directory')
 out.mkdir(parents=True,exist_ok=True);save(out/'before.json',state['doc']);return state,copy.deepcopy(state['doc']),out
def finish_prepare(state,doc,out,operation,dependencies,scope):
 check=validate(doc,state['project'],state['doc']);require(not check['missing_media'],'One or more project media files are missing; fix paths before preparing an edit')
 changed_tracks=[t['id'] for t in doc['tracks'] if t not in state['doc']['tracks']]
 require(set(changed_tracks)<=set(scope),'Edit changed an undeclared track')
 save(out/'candidate.json',doc)
 manifest={'schema_version':1,'operation_id':uid(),'status':'prepared','created_at':now(),'operation':operation,'project':state['project'],'timeline_id':state['timeline_id'],'main_timeline_id':state['main_timeline_id'],'fps':state['fps'],'fps_source':state['fps_source'],'targets':state['targets'],'watches':state['watches'],'dependencies':dependencies,'before_sha256':sha(out/'before.json'),'candidate_sha256':sha(out/'candidate.json'),'changed_track_ids':changed_tracks,'locked_at_prepare':state['locked'],'validation':check,'native_app_preview_verified':False}
 save(out/'manifest.json',manifest);return manifest
def build_subtitles(state,doc,args,cfg):
 fps=required_fps(state);preset,source=load_style(args.style,cfg,args.font);cues=parse_srt(args.srt)
 track_rows=[t for t in doc['tracks'] if t.get('name')==args.track_name]
 require(len(track_rows)<=1,'Duplicate subtitle track names; select a different name')
 if track_rows:
  track=track_rows[0];require(track['type']=='text' and not track.get('segments'),'Existing subtitle track is nonempty; use prepare-patch to preserve manual adjustments')
 else:
  track={'id':uid(),'type':'text','name':args.track_name,'flag':1,'is_default_name':False,'segments':[]};doc['tracks'].append(track)
 offset=us(args.offset);max_render=max((s.get('render_index',0) for _,s in all_segments(doc)),default=0)
 for i,c in enumerate(cues):
  start=frames(c['start']+offset,fps);end=frames(c['end']+offset,fps);require(end>start,'Caption is shorter than a frame')
  mat=material_for_text(preset['material_template'],c['text']);seg=copy.deepcopy(preset['segment_template'])
  seg.update(id=uid(),material_id=mat['id'],target_timerange={'start':start,'duration':end-start},render_index=max_render+i+1,track_render_index=doc['tracks'].index(track))
  import_style_refs(doc,preset,seg);doc['materials'].setdefault('texts',[]).append(mat);track['segments'].append(seg)
 require(duration_of(doc)<=state['doc']['duration']+2,'Subtitles extend beyond the existing timeline; verify the selected timeline or offset')
 return {'srt':depend(args.srt),'style':source,'cue_count':len(cues),'track_id':track['id']}
def prepare_subtitles(args,cfg):
 state,doc,out=start_prepare(args,cfg)
 result=build_subtitles(state,doc,args,cfg);save(out/'caption-source.json',result)
 return finish_prepare(state,doc,out,'subtitles',[result['srt'],result['style']],[result['track_id']])
def build_patch(state,doc,args):
 patch=read_json(args.patch);items=patch.get('edits',[]);require(items,'Patch has no edits');scope=set();before_words={}
 for item in items:
  track,seg=find_segment(doc,item['segment_id']);require(track['type']=='text','Subtitle patch targets text tracks only');scope.add(track['id']);before_words.setdefault(track['id'],norm(' '.join(native_text(state['doc'],s) for s in find_track(state['doc'],track_id=track['id'])['segments'])))
  mat=material_index(doc)[seg['material_id']][1];rich=json.loads(mat['content'])
  require('expected_text' in item and item['expected_text']==rich['text'],'Current caption differs from expected_text; preserve the current manual edit and rebase')
  for key in ['expected_start_us','expected_duration_us']:
   if key in item:require(item[key]==time_range(seg)[key.replace('expected_','').replace('_us','')],'Caption timing changed since patch was made')
  if 'text' in item:
   require(not mat.get('words') and not mat.get('current_words'),'Word-highlight caption needs a specialized word-aware edit; use a separate plain subtitle track')
   require(len(rich.get('styles',[]))<=1,'Multi-style caption needs a range-aware text edit; timing-only edits remain supported')
   if sum(other['material_id']==seg['material_id'] for _,other in all_segments(doc))>1:
    mat=copy.deepcopy(mat);mat['id']=uid();seg['material_id']=mat['id'];doc['materials']['texts'].append(mat)
   rich['text']=item['text'];require(rich['text'].strip(),'Patch would create an empty caption')
   for st in rich.get('styles',[]):st['range']=[0,len(rich['text'].encode('utf-16-le'))//2]
   mat['content']=json.dumps(rich,ensure_ascii=False,separators=(',',':'))
  tr=time_range(seg);fps=required_fps(state) if 'start_s' in item or 'end_s' in item else None;start=frames(us(item['start_s']),fps) if 'start_s' in item else tr['start'];end=frames(us(item['end_s']),fps) if 'end_s' in item else tr['start']+tr['duration'];seg['target_timerange']={'start':start,'duration':end-start}
 if patch.get('preserve_words',False):
  for tid in scope:require(before_words[tid]==norm(' '.join(native_text(doc,s) for s in find_track(doc,track_id=tid)['segments'])),'Boundary-only patch added, removed or reordered spoken words')
 require(duration_of(doc)<=state['doc']['duration']+2,'Subtitle patch extends the timeline')
 return scope
def prepare_patch(args,cfg):
 state,doc,out=start_prepare(args,cfg)
 scope=build_patch(state,doc,args)
 return finish_prepare(state,doc,out,'subtitle-patch',[depend(args.patch)],scope)
def prepare_style(args,cfg):
 state,doc,out=start_prepare(args,cfg);preset,source=load_style(args.style,cfg,args.font);track=find_track(doc,track_id=args.track_id,kind='text');index=material_index(doc)
 selection=set(args.segment_ids or [s['id'] for s in track['segments']]);require(selection and selection<={s['id'] for s in track['segments']},'Invalid style segment selection')
 # Copy-on-write for shared text materials keeps unrelated manual tracks intact.
 uses={s['material_id']:sum(other['material_id']==s['material_id'] for _,other in all_segments(doc)) for s in track['segments']}
 for seg in track['segments']:
  if seg['id'] not in selection:continue
  oldmat=index[seg['material_id']][1];text=json.loads(oldmat['content'])['text'];newmat=copy.deepcopy(oldmat);fresh=material_for_text(preset['material_template'],text,id=uid() if uses[oldmat['id']]>1 else oldmat['id']);newmat.update(fresh)
  if uses[oldmat['id']]>1:doc['materials']['texts'].append(newmat);seg['material_id']=newmat['id']
  else:oldmat.clear();oldmat.update(newmat)
  for k,v in preset['segment_template'].items():
   if k not in ['id','material_id','target_timerange','source_timerange','render_index','track_render_index','extra_material_refs']:seg[k]=copy.deepcopy(v)
  import_style_refs(doc,preset,seg)
 return finish_prepare(state,doc,out,'subtitle-style',[source],[track['id']])
def media_probe(path,cfg):
 ff=cfg.get('ffmpeg') or shutil.which('ffmpeg')
 if not ff:
  try:
   import imageio_ffmpeg
   ff=imageio_ffmpeg.get_ffmpeg_exe()
  except ImportError:raise DraftError('New media import needs ffmpeg or imageio-ffmpeg; existing-clip editing does not')
 r=subprocess.run([str(ff),'-hide_banner','-nostdin','-i',str(path)],capture_output=True,encoding='utf8',errors='replace',timeout=45);text=r.stderr
 video=next((line for line in text.splitlines() if 'Video:' in line),'');size=re.search(r'\b(\d{2,5})x(\d{2,5})\b',video);duration=re.search(r'Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)',text)
 require(size and duration,'Could not read video dimensions and duration from media')
 h,m,s=duration.groups();return {'width':int(size[1]),'height':int(size[2]),'duration_us':us(int(h)*3600+int(m)*60+float(s))}
def video_1x(seg,doc):
 tr=time_range(seg);sr=time_range(seg,'source_timerange');require(sr['duration'] and abs(sr['duration']-tr['duration'])<=2 and abs(seg.get('speed',1)-1)<1e-6,'Only constant 1x clips are supported for this edit')
 require(not seg.get('reverse') and not seg.get('common_keyframes') and not seg.get('keyframe_refs'),'Reverse/animated clips need a specialized edit')
 index=material_index(doc)
 for ref in seg.get('extra_material_refs',[]):
  category,m=index.get(ref,('',{}))
  if category=='speeds':require(not m.get('curve_speed') and abs(m.get('speed',1)-1)<1e-6,'Speed ramp is not supported')
  require(category not in ['material_animations','transitions'],'Animated or transition-linked clips need a specialized trim')
 return sr
def prepare_video(args,cfg):
 state,doc,out=start_prepare(args,cfg);fps=required_fps(state);plan=read_json(args.plan);deps=[depend(args.plan)];scope=set();maps=[]
 for op in plan.get('operations',[]):
  kind=op['type']
  if kind=='append_video':
   source=Path(op['path']).resolve();require(source.is_file(),'Video source does not exist');probe=media_probe(source,cfg);deps.append(depend(source));templates=read_json(SKILL/'assets/native-templates.json')
   track_id=op.get('track_id')
   if track_id:track=find_track(doc,track_id=track_id,kind='video')
   else:
    name=op.get('track_name','草稿操作导入视频');matches=[t for t in doc['tracks'] if t.get('name')==name]
    if matches:track=find_track(doc,name=name,kind='video')
    else:track={'id':uid(),'type':'video','name':name,'is_default_name':False,'flag':0,'segments':[]};doc['tracks'].append(track)
   source_in=frames(us(op.get('source_in_s',0)),fps);source_out=frames(us(op.get('source_out_s',probe['duration_us']/1e6)),fps);require(0<=source_in<source_out<=probe['duration_us']+round(1e6/fps),'Source trim is outside the video')
   start=frames(us(op['target_start_s']),fps) if 'target_start_s' in op else max((time_range(s)['start']+time_range(s)['duration'] for s in track['segments']),default=0)
   mat=copy.deepcopy(templates['video_material']);mid=uid();mat.update(id=mid,material_id=mid,path=str(source),media_path='',material_name=source.name,duration=probe['duration_us'],width=probe['width'],height=probe['height'])
   seg=copy.deepcopy(templates['video_segment']);seg.update(id=uid(),material_id=mid,source_timerange={'start':source_in,'duration':source_out-source_in},target_timerange={'start':start,'duration':source_out-source_in},track_render_index=doc['tracks'].index(track));doc['materials'].setdefault('videos',[]).append(mat);track['segments'].append(seg);scope.add(track['id'])
  elif kind=='move':
   track,seg=find_segment(doc,op['segment_id']);require(track['type']=='video','Move currently supports video segments');seg['target_timerange']['start']=frames(us(op['target_start_s']),fps);scope.add(track['id'])
  elif kind=='trim':
   track,seg=find_segment(doc,op['segment_id']);require(track['type']=='video','Trim supports video segments');oldsource=copy.deepcopy(video_1x(seg,doc));source_in=frames(us(op['source_in_s']),fps);source_out=frames(us(op['source_out_s']),fps)
   require(oldsource['start']<=source_in<source_out<=oldsource['start']+oldsource['duration']+2,'Trim must stay inside the current clip source range')
   seg['source_timerange']={'start':source_in,'duration':source_out-source_in};seg['target_timerange']['duration']=source_out-source_in
   if 'target_start_s' in op:seg['target_timerange']['start']=frames(us(op['target_start_s']),fps)
   scope.add(track['id'])
  elif kind=='sequence':
   track=find_track(doc,track_id=op['track_id'],kind='video');original={s['id']:copy.deepcopy(s) for s in track['segments']};new=[];cursor=frames(us(op.get('target_start_s',0)),fps);seen=set();mapping=[]
   require(op.get('keep'),'Sequence has no keep ranges')
   for keep in op['keep']:
    require(keep['segment_id'] in original,'Sequence source clip is absent');seg=copy.deepcopy(original[keep['segment_id']]);sr=video_1x(seg,doc);tr=time_range(seg);a=frames(us(keep['timeline_in_s']),fps);b=frames(us(keep['timeline_out_s']),fps)
    require(tr['start']<=a<b<=tr['start']+tr['duration']+2,'Keep range must be inside its original segment')
    if seg['id'] in seen:seg['id']=uid()
    seen.add(keep['segment_id']);seg['source_timerange']={'start':sr['start']+a-tr['start'],'duration':b-a};seg['target_timerange']={'start':cursor,'duration':b-a};new.append(seg);mapping.append({'old_start':a,'old_end':b,'new_start':cursor,'new_end':cursor+b-a});cursor+=b-a
   track['segments']=new;scope.add(track['id']);maps.append({'video_track_id':track['id'],'ranges':mapping})
   for tid in op.get('retime_text_tracks',[]):
    text=find_track(doc,track_id=tid,kind='text');scope.add(tid)
    for sub in text['segments']:
     tr=time_range(sub);a=tr['start'];b=a+tr['duration'];parts=[(max(a,r['old_start']),min(b,r['old_end']),r) for r in mapping if max(a,r['old_start'])<min(b,r['old_end'])]
     require(parts,'A subtitle would be removed by the sequence');parts.sort(key=lambda x:x[0]);require(abs(sum(y-x for x,y,_ in parts)-(b-a))<=2,'Cut crosses subtitle-bearing content; revise keep ranges')
     first,last=parts[0],parts[-1];na=first[2]['new_start']+a-first[2]['old_start'];nb=last[2]['new_start']+b-last[2]['old_start'];require(abs((nb-na)-(b-a))<=2,'Subtitle range is reordered or stretched by this sequence');sub['target_timerange']={'start':na,'duration':b-a}
  else:raise DraftError('Unsupported video operation: '+str(kind))
 require(scope,'Video plan contains no operations')
 for track in doc['tracks']:
  if track['id'] in scope:track['segments'].sort(key=lambda s:time_range(s)['start'])
 doc['duration']=duration_of(doc);save(out/'timeline-map.json',maps)
 return finish_prepare(state,doc,out,'video-edit',deps,scope)
def unchanged(path,expected):require(Path(path).is_file() and sha(path)==expected,'File changed after preparation: '+str(path))
def check_manifest(folder):
 folder=Path(folder).resolve();m=read_json(folder/'manifest.json');unchanged(folder/'before.json',m['before_sha256']);unchanged(folder/'candidate.json',m['candidate_sha256']);return folder,m
def metadata_update(project,base,doc,cfg,main):
 path=project/'draft_meta_info.json'
 if not path.exists() or base['duration']==doc['duration'] or main!=doc['id']:return None
 meta,kind=decode_bytes(path.read_bytes(),cfg)
 if 'tm_duration' not in meta:return None
 require(isinstance(meta['tm_duration'],(int,float)),'Unsupported draft metadata duration')
 meta['tm_duration']=doc['duration'];return {'relative':'draft_meta_info.json','encoding':kind,'data':meta,'sha256':sha(path)}
def apply(args,cfg):
 folder,m=check_manifest(args.prepared);project=Path(m['project']).resolve()
 if (folder/'receipt.json').exists():
  receipt=read_json(folder/'receipt.json');require(receipt['status']=='applied','An earlier write needs reconciliation')
  for relative,h in receipt['after_hashes'].items():unchanged(checked_child(project,relative),h)
  return {'status':'already_applied','receipt':str(folder/'receipt.json')}
 require(not (folder/'intent.json').exists(),'An earlier write has unknown status; inspect target hashes and backups before retrying')
 require(not (project/'.locked').exists(),'Project is open in Jianying; prepared files are ready, release the editor lock before applying')
 for relative,h in m['watches'].items():unchanged(checked_child(project,relative),h)
 for dep in m['dependencies']:unchanged(dep['path'],dep['sha256'])
 base=read_json(folder/'before.json');doc=read_json(folder/'candidate.json');validate(doc,project,base)
 targets=[dict(x,data=doc) for x in m['targets']];metadata=metadata_update(project,base,doc,cfg,m['main_timeline_id'])
 if metadata:targets.append(metadata)
 payloads={t['relative']:encode_data(t['data'],t['encoding'],cfg) for t in targets}
 backup=folder/'backup';require(not backup.exists(),'Backup directory already exists without a completed receipt; reconcile first')
 for t in targets:
  path=checked_child(project,t['relative']);unchanged(path,t['sha256']);dest=checked_child(backup,t['relative']);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(path,dest)
 save(folder/'intent.json',{'status':'writing','operation_id':m['operation_id'],'targets':[t['relative'] for t in targets],'before_hashes':{t['relative']:t['sha256'] for t in targets},'expected_after_hashes':{r:sha_bytes(p) for r,p in payloads.items()}})
 # Final comparison occurs after encoding/backups, immediately before atomic replacements.
 require(not (project/'.locked').exists(),'Editor acquired the project during preparation; no write performed')
 for relative,h in m['watches'].items():unchanged(checked_child(project,relative),h)
 for dep in m['dependencies']:unchanged(dep['path'],dep['sha256'])
 staged=[]
 try:
  for t in targets:
   path=checked_child(project,t['relative']);temp=path.with_name(path.name+'.'+m['operation_id']+'.staged');temp.write_bytes(payloads[t['relative']]);staged.append((temp,path,t))
  for temp,path,t in staged:os.replace(temp,path)
  for _,path,t in staged:
   require(path.read_bytes()==payloads[t['relative']],'Published file differs from staged bytes');got,_=decode_bytes(path.read_bytes(),cfg);require(got==t['data'],'Published draft failed readback')
 except BaseException:
  for t in targets:shutil.copy2(checked_child(backup,t['relative']),checked_child(project,t['relative']))
  save(folder/'failure.json',{'status':'rolled_back','at':now()});raise
 receipt={'status':'applied','operation_id':m['operation_id'],'at':now(),'project':str(project),'timeline_id':m['timeline_id'],'backup':str(backup),'before_hashes':{t['relative']:t['sha256'] for t in targets},'after_hashes':{t['relative']:sha(checked_child(project,t['relative'])) for t in targets},'validation':m['validation'],'changed_track_ids':m['changed_track_ids'],'native_app_preview_verified':False}
 save(folder/'receipt.json',receipt);return receipt
def restore(args,cfg):
 folder=Path(args.prepared).resolve();receipt=read_json(folder/'receipt.json');project=Path(receipt['project']).resolve();require(not (project/'.locked').exists(),'Close the project before restoring')
 if (folder/'restore-receipt.json').exists():
  for relative,h in receipt['before_hashes'].items():unchanged(checked_child(project,relative),h)
  return {'status':'already_restored'}
 for relative,h in receipt['after_hashes'].items():unchanged(checked_child(project,relative),h)
 for relative,h in receipt['before_hashes'].items():unchanged(checked_child(Path(receipt['backup']),relative),h)
 preserve=folder/'before-restore'
 for relative in receipt['after_hashes']:
  source=checked_child(project,relative);dest=checked_child(preserve,relative);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(source,dest)
 staged=[]
 try:
  for relative in receipt['before_hashes']:
   path=checked_child(project,relative);temp=path.with_name(path.name+'.restore-staged');temp.write_bytes(checked_child(Path(receipt['backup']),relative).read_bytes());staged.append((temp,path))
  for temp,path in staged:os.replace(temp,path)
  for relative,h in receipt['before_hashes'].items():unchanged(checked_child(project,relative),h)
 except BaseException:
  for relative in receipt['after_hashes']:shutil.copy2(checked_child(preserve,relative),checked_child(project,relative))
  raise
 result={'status':'restored','project':str(project),'at':now(),'exact_original_bytes_verified':True,'displaced_version_backup':str(preserve)};save(folder/'restore-receipt.json',result);return result
def doctor(args,cfg):
 result={'python':sys.executable,'skill_root':str(SKILL),'local_config':str(CONFIG),'codec_available':bool(cfg.get('codec_dir') and (Path(cfg['codec_dir'])/'videoeditor.dll').is_file()),'font_available':bool(cfg.get('font_path') and Path(cfg['font_path']).is_file()),'default_style_available':bool(cfg.get('default_style') and Path(cfg['default_style']).is_file())}
 if args.self_test:
  sample={'id':uid(),'probe':'native-codec-check','unicode':'字幕'};payload=encode_data(sample,'native',cfg);decoded,_=decode_bytes(payload,cfg);require(decoded==sample,'Native self-test failed');result['native_roundtrip_verified']=True
 return result
def parser():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--codec-dir');s=p.add_subparsers(dest='command',required=True)
 d=s.add_parser('doctor');d.add_argument('--self-test',action='store_true')
 def project_args(q):q.add_argument('--project',required=True);q.add_argument('--timeline-id');q.add_argument('--fps',help='Explicit frame rate for drafts without one, e.g. 30 or 30000/1001')
 q=s.add_parser('inspect');project_args(q);q.add_argument('--out')
 q=s.add_parser('verify');project_args(q)
 q=s.add_parser('export-style');project_args(q);q.add_argument('--segment-id',required=True);q.add_argument('--out',required=True)
 q=s.add_parser('prepare-subtitles');project_args(q);q.add_argument('--srt',required=True);q.add_argument('--style');q.add_argument('--font');q.add_argument('--track-name',default='草稿操作字幕');q.add_argument('--offset',type=float,default=0);q.add_argument('--out',required=True)
 q=s.add_parser('prepare-patch');project_args(q);q.add_argument('--patch',required=True);q.add_argument('--out',required=True)
 q=s.add_parser('prepare-style');project_args(q);q.add_argument('--track-id',required=True);q.add_argument('--segment-ids',nargs='*');q.add_argument('--style',required=True);q.add_argument('--font');q.add_argument('--out',required=True)
 q=s.add_parser('prepare-video');project_args(q);q.add_argument('--plan',required=True);q.add_argument('--out',required=True)
 for cmd in ['apply','restore']:
  q=s.add_parser(cmd);q.add_argument('--prepared',required=True)
 return p
def main(argv=None):
 args=parser().parse_args(argv);cfg=setting(args)
 if args.command=='doctor':result=doctor(args,cfg)
 elif args.command=='inspect':result=inspect_project(args,cfg)
 elif args.command=='verify':
  state=read_project(args.project,cfg,args.timeline_id,args.fps);result=validate(state['doc'],args.project);result.update(timeline_id=state['timeline_id'],locked=state['locked'],fps=state['fps'],fps_source=state['fps_source'],fps_candidates=state['fps_candidates'])
 elif args.command=='export-style':
  state=read_project(args.project,cfg,args.timeline_id,args.fps);result=preset_from(state['doc'],args.segment_id);require(not Path(args.out).exists(),'Style output already exists');save(args.out,result);result={'style':str(Path(args.out).resolve()),'sha256':sha(args.out)}
 elif args.command=='prepare-subtitles':result=prepare_subtitles(args,cfg)
 elif args.command=='prepare-patch':result=prepare_patch(args,cfg)
 elif args.command=='prepare-style':result=prepare_style(args,cfg)
 elif args.command=='prepare-video':result=prepare_video(args,cfg)
 elif args.command=='apply':result=apply(args,cfg)
 elif args.command=='restore':result=restore(args,cfg)
 print(json.dumps({'ok':True,'result':result},ensure_ascii=False,indent=2));return 0

if __name__=='__main__':
 if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf8')
 try:raise SystemExit(main())
 except (DraftError,OSError,ValueError,KeyError,subprocess.TimeoutExpired) as e:
  print(json.dumps({'ok':False,'error':str(e)},ensure_ascii=False));raise SystemExit(2)
