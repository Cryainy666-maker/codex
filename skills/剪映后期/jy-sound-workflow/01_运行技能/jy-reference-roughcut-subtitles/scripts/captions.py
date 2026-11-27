"""Lay out canonical speech anchors without splitting or inventing word timing."""
from pathlib import Path
from fractions import Fraction
import argparse,json,math,re,sys,unicodedata

def number(v,name):
 if isinstance(v,bool)or not isinstance(v,int):raise ValueError(name+' must be integer microseconds')
 return v
def norm(s):return ''.join(c for c in unicodedata.normalize('NFD',s.casefold())if unicodedata.category(c)!='Mn'and c.isalnum())
WEAK={'a','de','y','el','la','un','una','que','me','te','se','lo','los','las','con','mi','su','sus','por','en','the','of','to','and','a','an'}
def layout(data,profile,font):
 limit=profile['max_lines'];width=profile['max_line_width_px'];fps=Fraction(str(profile['fps']))
 if not data.get('utterances'):raise ValueError('No utterances supplied')
 if isinstance(limit,bool)or not isinstance(limit,int)or limit<1 or width<=0 or fps<=0:raise ValueError('Invalid layout profile')
 duration=number(data['duration_us'],'duration_us');allanchors=[];ids=set();cues=[];lastend=0
 def wrap(text):
  ws=text.split();dp={len(ws):(0,[])}
  for i in range(len(ws)-1,-1,-1):
   opts=[]
   for j in range(i+1,len(ws)+1):
    line=' '.join(ws[i:j]);px=font.getlength(line)
    if px>width:break
    rest,lines=dp[j];opts.append((rest+(width-px)**2+(width**2 if j<len(ws)and norm(ws[j-1])in WEAK else 0),[line]+lines))
   if not opts:raise ValueError('TOKEN_TOO_WIDE: use an appropriate text box/font; do not silently shrink')
   dp[i]=min(opts,key=lambda x:x[0])
  return dp[0][1]
 for u in data['utterances']:
  aa=u['anchors']
  if not aa:raise ValueError('Utterance has no anchors')
  for a in aa:
   if not isinstance(a.get('id'),str)or not a['id']or a['id']in ids:raise ValueError('Duplicate/invalid anchor id')
   ids.add(a['id']);start=number(a['start_us'],'start_us');end=number(a['end_us'],'end_us')
   if not 0<=start<end<=duration or start<lastend:raise ValueError('Speech anchors overlap or are out of order/range')
   if not isinstance(a.get('text'),str)or not a['text'].strip():raise ValueError('Anchor canonical text required')
   lastend=end;allanchors.append(a)
  if ''.join(u['text'].split())!=''.join(''.join(a['text'].split())for a in aa):raise ValueError('CANONICAL_TEXT_ANCHOR_MISMATCH')
  dp={len(aa):(0,[])}
  for i in range(len(aa)-1,-1,-1):
   opts=[]
   for j in range(i+1,len(aa)+1):
    if any(a.get('break_after')for a in aa[i:j-1]):break
    text=' '.join(a['text']for a in aa[i:j]);lines=wrap(text)
    if len(lines)>limit:break
    if j not in dp:continue
    count=len(text.split());gap=(aa[j]['start_us']-aa[j-1]['end_us'])/1e6 if j<len(aa)else 0
    cost=10+(35 if j<len(aa)and norm(text.split()[-1])in WEAK else 0)
    if len(u['text'].split())>3 and count<3:cost+=25*(3-count)**2
    if i>0 and count<4 and norm(text.split()[0])in WEAK:cost+=40
    if j<len(aa):cost-=(7 if text[-1]in '.!?'else 4 if text[-1]in ',;:'else 0)+min(.7,max(0,gap))*4
    cost+=sum((1-font.getlength(line)/width)**2 for line in lines)
    rest,chunks=dp[j];opts.append((cost+rest,[(i,j,text,lines)]+chunks))
   if opts:dp[i]=min(opts,key=lambda x:x[0])
  if 0 not in dp:raise ValueError('ANCHOR_REFINEMENT_REQUIRED: a timed phrase cannot fit; obtain real internal word anchors')
  for i,j,text,lines in dp[0][1]:
   a=aa[i:j];cues.append(dict(id=f'c{len(cues)+1:04d}',utterance_id=u['id'],text='\n'.join(lines),anchor_ids=[x['id']for x in a],speech_start_us=a[0]['start_us'],speech_end_us=a[-1]['end_us'],lead_us=u.get('lead_us',0),tail_us=u.get('tail_us',0),template_segment_id=u.get('template_segment_id'),line_widths_px=[font.getlength(line)for line in lines]))
 def frame_floor(us):return round(math.floor(Fraction(us,1000000)*fps)*Fraction(1000000,1)/fps)
 def frame_ceil(us):return round(math.ceil(Fraction(us,1000000)*fps)*Fraction(1000000,1)/fps)
 for i,c in enumerate(cues):
  prev=cues[i-1]['speech_end_us']if i else 0;nxt=cues[i+1]['speech_start_us']if i+1<len(cues)else duration
  lead=number(c.pop('lead_us'),'lead_us');tail=number(c.pop('tail_us'),'tail_us')
  if lead<0 or tail<0:raise ValueError('Negative display padding')
  c['start_us']=max(0,frame_floor(c['speech_start_us']-min(lead,max(0,(c['speech_start_us']-prev)//3))))
  c['end_us']=min(duration,frame_ceil(c['speech_end_us']+min(tail,max(0,(nxt-c['speech_end_us'])//3))))
  if i and cues[i-1]['end_us']>c['start_us']:
   boundary=round(Fraction(prev+c['speech_start_us'],2000000)*fps)*Fraction(1000000,1)/fps
   cues[i-1]['end_us']=c['start_us']=round(boundary)
  if c['start_us']>=c['end_us']:raise ValueError('Caption collapsed after quantization')
 expected=''.join(''.join(u['text'].split())for u in data['utterances']);actual=''.join(''.join(c['text'].split())for c in cues)
 if expected!=actual:raise ValueError('Text loss or duplication')
 return dict(schema_version=1,status='CAPTION_LAYOUT_MODEL_PASS',duration_us=duration,cues=cues,max_lines=limit,canonical_text=expected,profile=profile,limits=['Font measurement and explicit line count are not native rendering proof.','Anchor truth and semantic breaks require source review; no timing is invented inside atomic phrases.'])
def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--input',required=True);ap.add_argument('--profile',required=True);ap.add_argument('--output',required=True);ap.add_argument('--srt');a=ap.parse_args();out=Path(a.output)
 if out.exists()or(a.srt and Path(a.srt).exists()):raise ValueError('Output already exists')
 data=json.loads(Path(a.input).read_text('utf-8-sig'));profile=json.loads(Path(a.profile).read_text('utf-8-sig'))
 from PIL import ImageFont
 font=ImageFont.truetype(str(Path(profile['font_path']).expanduser()),profile['measurement_size_px']);result=layout(data,profile,font)
 out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(result,ensure_ascii=False,indent=2),'utf-8')
 if a.srt:
  def tc(us):
   ms=round(us/1000);return f'{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02},{ms%1000:03}'
  p=Path(a.srt);p.parent.mkdir(parents=True,exist_ok=True);p.write_text('\n\n'.join(f'{i+1}\n{tc(c["start_us"])} --> {tc(c["end_us"])}\n{c["text"]}'for i,c in enumerate(result['cues']))+'\n','utf-8-sig')
 print(json.dumps(dict(status=result['status'],captions=len(result['cues']),output=str(out)),ensure_ascii=False))
if __name__=='__main__':
 try:main()
 except (ValueError,KeyError,OSError,ImportError,AssertionError)as e:print(str(e),file=sys.stderr);raise SystemExit(1)
