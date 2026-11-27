"""Create a plaintext Jianying caption-only candidate; never writes the source draft."""
from pathlib import Path
import argparse,copy,json,uuid,sys
def patch(base,layout,scope):
 if not isinstance(base.get('tracks'),list)or not isinstance(base.get('materials',{}).get('texts'),list):raise ValueError('UNSUPPORTED_NATIVE_SCHEMA')
 new=copy.deepcopy(base);allowed=scope['segment_ids']
 if not isinstance(allowed,list)or not allowed or len(set(allowed))!=len(allowed):raise ValueError('Explicit unique caption segment scope required')
 segments={s['id']:(t,s)for t in new['tracks']for s in t.get('segments',[])};mats={m['id']:m for m in new['materials']['texts']}
 if any(x not in segments or segments[x][0]['type']!='text'for x in allowed):raise ValueError('Scope includes unknown/non-text segment')
 tids={segments[x][0]['id']for x in allowed}
 if len(tids)!=1:raise ValueError('Select one text track per operation')
 track=segments[allowed[0]][0];newsegs=[];created=[];last=0;used=set();limit=layout['max_lines']
 if not layout.get('cues')or isinstance(limit,bool)or not isinstance(limit,int)or limit<1:raise ValueError('Nonempty captions and valid line limit required')
 for cue in layout['cues']:
  tid=cue['template_segment_id']
  if tid not in allowed:raise ValueError('Cue template outside authorized scope')
  template=segments[tid][1];material=mats[template['material_id']];rich=json.loads(material['content'])
  if len(rich.get('styles',[]))!=1 or material.get('words')or material.get('current_words')or template.get('common_keyframes'):raise ValueError('UNSUPPORTED_DYNAMIC_CAPTION_STYLE: use a verified per-word/animation adapter')
  for ref in template.get('extra_material_refs',[]):
   match=[x for ls in new['materials'].values()if isinstance(ls,list)for x in ls if isinstance(x,dict)and x.get('id')==ref]
   if len(match)!=1 or match[0].get('animations'):raise ValueError('UNSUPPORTED_CAPTION_ANIMATION')
  start,end=cue['start_us'],cue['end_us'];text=cue['text']
  if isinstance(start,bool)or isinstance(end,bool)or not isinstance(start,int)or not isinstance(end,int)or not last<=start<end<=base['duration']:raise ValueError('Caption range/order invalid')
  if not 1<=len(text.splitlines())<=limit or not text.strip():raise ValueError('Caption line limit/text invalid')
  last=end;s=copy.deepcopy(template);m=copy.deepcopy(material);s['id']=str(uuid.uuid4()).upper();m['id']=str(uuid.uuid4()).upper();s['material_id']=m['id'];s['target_timerange']=dict(start=start,duration=end-start);rich['text']=text;rich['styles'][0]['range']=[0,len(text.encode('utf-16-le'))//2];m['content']=json.dumps(rich,ensure_ascii=False,separators=(',',':'));newsegs.append(s);created.append(m);used.add(tid)
 retained=[s for s in track['segments']if s['id']not in allowed]
 # Do not introduce overlap with unrelated retained titles/captions on this track.
 for s in retained:
  a=s['target_timerange'].get('start',0);b=a+s['target_timerange']['duration']
  if any(c['start_us']<b and c['end_us']>a for c in layout['cues']):raise ValueError('CAPTION_OVERLAPS_UNSCOPED_TEXT')
 original_ids={segments[x][1]['material_id']for x in allowed};track['segments']=sorted(retained+newsegs,key=lambda s:s['target_timerange'].get('start',0));referenced={s['material_id']for t in new['tracks']for s in t.get('segments',[])}
 new['materials']['texts']=[m for m in new['materials']['texts']if m['id']not in original_ids or m['id']in referenced]+created
 if ''.join(''.join(c['text'].split())for c in layout['cues'])!=layout['canonical_text']:raise ValueError('Layout canonical text mismatch')
 # Verify scoped text changes cannot mutate picture, audio, other track metadata or duration.
 expected=copy.deepcopy(base)
 for doc in [new,expected]:
  doc['materials']['texts']=None
  for t in doc['tracks']:
   if t['id']in tids:t['segments']=None
 if new!=expected:raise ValueError('Unexpected non-caption mutation')
 return newsegs,created
def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--base',required=True);ap.add_argument('--captions',required=True);ap.add_argument('--scope',required=True);ap.add_argument('--output',required=True);a=ap.parse_args();out=Path(a.output)
 if out.exists():raise ValueError('Output already exists')
 base=json.loads(Path(a.base).read_text('utf-8-sig'));layout=json.loads(Path(a.captions).read_text('utf-8-sig'));scope=json.loads(Path(a.scope).read_text('utf-8-sig'))
 # Rebuild once in patch, exposing an owned candidate document without in-place source modification.
 candidate=copy.deepcopy(base)
 segs,mats=patch(base,layout,scope);allowed=set(scope['segment_ids']);track=next(t for t in candidate['tracks']if any(s['id']in allowed for s in t.get('segments',[])));oldm={s['material_id']for s in track['segments']if s['id']in allowed};track['segments']=sorted([s for s in track['segments']if s['id']not in allowed]+segs,key=lambda s:s['target_timerange'].get('start',0));refs={s['material_id']for t in candidate['tracks']for s in t.get('segments',[])};candidate['materials']['texts']=[m for m in candidate['materials']['texts']if m['id']not in oldm or m['id']in refs]+mats
 out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(candidate,ensure_ascii=False,indent=2),'utf-8');print(json.dumps(dict(status='PLAINTEXT_CAPTION_CANDIDATE_READY_NOT_COMMITTED',captions=len(segs),output=str(out))))
if __name__=='__main__':
 try:main()
 except (ValueError,KeyError,OSError,TypeError)as e:print(str(e),file=sys.stderr);raise SystemExit(1)
