"""Validate source-bound 1x keep intervals and map retained speech/caption anchors."""
from pathlib import Path
import argparse,json,sys,unicodedata
from preflight import digest

def integer(value,label):
 if isinstance(value,bool)or not isinstance(value,int):raise ValueError(f'{label}: integer microseconds required')
 return value

def validate(inventory,plan,for_write=False):
 if inventory.get('schema_version')!=1 or plan.get('schema_version')!=1:raise ValueError('Unsupported schema_version')
 sources=inventory['sources'];ref=inventory.get('reference')
 for row in [*sources.values(),*([ref]if ref else [])]:
  if not Path(row['path']).is_file()or digest(row['path'])!=row['sha256']:raise ValueError(f'SOURCE_CHANGED: {row["path"]}')
 if not isinstance(plan.get('target_timeline_name'),str)or not plan['target_timeline_name'].strip():raise ValueError('Target timeline name required')
 if for_write and plan.get('pending_questions'):raise ValueError('PENDING_USER_DECISION')
 mapped=[];cursor=0;ids=set()
 for seg in plan.get('segments',[]):
  sid=seg.get('source_id');key=seg.get('id')
  if not isinstance(key,str)or not key or key in ids:raise ValueError('Invalid/duplicate segment ID')
  ids.add(key)
  if sid not in sources:raise ValueError(f'Unknown source: {sid}')
  speed=seg.get('speed',1)
  if isinstance(speed,bool)or not isinstance(speed,(int,float))or speed!=1:raise ValueError('UNSUPPORTED_SPEED: use numeric 1 or a verified native retime adapter')
  a=integer(seg['source_in_us'],'source_in_us');b=integer(seg['source_out_us'],'source_out_us')
  if not 0<=a<b<=sources[sid]['duration_us']:raise ValueError(f'SOURCE_RANGE_INVALID: {key}')
  if not isinstance(seg.get('reason'),str)or not seg['reason'].strip():raise ValueError(f'Edit reason required: {key}')
  mapped.append(dict(seg,target_start_us=cursor,target_end_us=cursor+b-a));cursor+=b-a
 if not mapped:raise ValueError('No retained segments')
 def pieces(sid,a,b):
  result=[]
  for seg in mapped:
   if seg['source_id']!=sid:continue
   lo=max(a,seg['source_in_us']);hi=min(b,seg['source_out_us'])
   if hi>lo:result.append(dict(start_us=seg['target_start_us']+lo-seg['source_in_us'],end_us=seg['target_start_us']+hi-seg['source_in_us'],source_start_us=lo,source_end_us=hi,covered_us=hi-lo))
  return result
 def interval(row):
  sid=row['source_id'];a=integer(row['start_us'],'start_us');b=integer(row['end_us'],'end_us')
  if sid not in sources or not 0<=a<b<=sources[sid]['duration_us']:raise ValueError('Anchor source/range invalid')
  return pieces(sid,a,b),b-a
 def complete_once(spans,length):
  ordered=sorted(spans,key=lambda r:r['start_us'])
  if sum(x['covered_us']for x in spans)!=length:return False
  # A retained source interval must map continuously; gaps are not patched by adding unrelated footage.
  return all(x['end_us']==y['start_us']and x['source_end_us']==y['source_start_us']for x,y in zip(ordered,ordered[1:]))
 words={}
 for word in plan.get('speech_words',[]):
  wid=word.get('id')
  if not isinstance(wid,str)or not wid or wid in words:raise ValueError('Invalid/duplicate word ID')
  spans,length=interval(word);decision=word.get('decision','keep')
  if decision=='remove':
   if spans or not word.get('reason'):raise ValueError(f'REMOVED_WORD_STILL_RETAINED_OR_UNEXPLAINED: {wid}')
   words[wid]=dict(word,removed=True);continue
  if decision!='keep' or not complete_once(spans,length):raise ValueError(f'SPEECH_CUT_OR_REPEATED: {wid}')
  words[wid]=dict(word,target_start_us=min(x['start_us']for x in spans),target_end_us=max(x['end_us']for x in spans),removed=False)
 if for_write and not words:
  review=plan.get('speech_review',{})
  if review.get('status')!='reviewed_no_speech' or not review.get('reason'):raise ValueError('SPEECH_ANCHORS_OR_ACTUAL_NO_SPEECH_REVIEW_REQUIRED')
 captions=[];caption_ids=set();caption_words=set()
 for cue in plan.get('captions',[]):
  cid=cue.get('id');wids=cue.get('word_ids')
  if not isinstance(cid,str)or not cid or cid in caption_ids:raise ValueError('Invalid/duplicate caption ID')
  caption_ids.add(cid)
  if not isinstance(cue.get('text'),str)or not cue['text'].strip():raise ValueError(f'Caption text required: {cid}')
  if not isinstance(wids,list)or not wids or len(set(wids))!=len(wids):raise ValueError(f'Caption needs unique word IDs: {cid}')
  if any(w not in words or words[w]['removed']for w in wids):raise ValueError(f'CAPTION_WORD_MISSING_OR_REMOVED: {cid}')
  if caption_words.intersection(wids):raise ValueError(f'CAPTION_WORD_REUSED: {cid}')
  caption_words.update(wids)
  selected=[words[w]for w in wids]
  def canon(s):return ''.join(c for c in unicodedata.normalize('NFC',s).casefold()if c.isalnum())
  if canon(cue['text'])!=canon(' '.join(w.get('canonical_text',w.get('text',''))for w in selected)):raise ValueError(f'CAPTION_TEXT_WORD_MISMATCH: {cid}')
  if any(x['target_end_us']>y['target_start_us']for x,y in zip(selected,selected[1:])):raise ValueError(f'CAPTION_WORD_ORDER_INVALID: {cid}')
  captions.append(dict(cue,speech_start_us=selected[0]['target_start_us'],speech_end_us=selected[-1]['target_end_us']))
 for protected in plan.get('protected_source_ranges',[]):
  spans,length=interval(protected)
  if not complete_once(spans,length):raise ValueError('PROTECTED_RANGE_CUT_OR_REPEATED')
 return dict(schema_version=1,status='STRUCTURE_PASS',target_timeline_name=plan['target_timeline_name'],duration_us=cursor,segments=mapped,speech_words=list(words.values()),caption_speech_bounds=captions,for_write=for_write,speech_anchor_check='CHECKED_DECLARED_WORDS'if words else 'NOT_SUPPLIED',pending_questions=plan.get('pending_questions',[]),limits=['Only current file identity and declared 1x intervals/word anchors checked.','Not a native writer or frame quantizer; no proof of correct ASR, complete speech, actual media perception, caption appearance or artistic similarity.'])

def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--inventory',required=True);ap.add_argument('--plan',required=True);ap.add_argument('--output',required=True);ap.add_argument('--for-write',action='store_true');a=ap.parse_args()
 out=Path(a.output).expanduser().resolve()
 if out.exists():raise ValueError(f'Output already exists: {out}')
 inventory=json.loads(Path(a.inventory).read_text('utf-8-sig'));plan=json.loads(Path(a.plan).read_text('utf-8-sig'));result=validate(inventory,plan,a.for_write);result.update(inventory_sha256=digest(a.inventory),plan_sha256=digest(a.plan))
 out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf-8');print(json.dumps(dict(status=result['status'],duration_us=result['duration_us'],segments=len(result['segments']),output=str(out)),ensure_ascii=False))

if __name__=='__main__':
 try:main()
 except (ValueError,KeyError,OSError,json.JSONDecodeError)as e:print(str(e),file=sys.stderr);raise SystemExit(1)
