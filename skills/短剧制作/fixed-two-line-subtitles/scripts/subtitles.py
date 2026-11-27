# /// script
# requires-python = ">=3.10,<3.14"
# dependencies = ["faster-whisper==1.2.1", "av==15.1.0", "Pillow>=11,<14", "fonttools>=4.50,<5"]
# ///
"""Local audio to SRT/ASS, or canonical text to an explicitly untimed layout."""
from pathlib import Path
import argparse, functools, hashlib, json, math, re, shutil, sys, tempfile, unicodedata

ROOT = Path(__file__).resolve().parent.parent
WEAK = set('a de y el la un una que me te se lo los las con mi su sus por en the of to and an is are was were be been being am have has had do does did will would can could should must he ha hemos habeis han habia habias habiamos habiais habian hube hubiste hubo hubimos hubisteis hubieron habre habras habra habremos habreis habran habria habrias habriamos habriais habrian haya hayas hayamos hayais hayan hubiera hubieras hubieramos hubierais hubieran hubiese hubieses hubiesemos hubieseis hubiesen hay estoy estas esta estamos estais estan estaba estabas estabamos estabais estaban estare estaras estara estaremos estareis estaran seria serias seriamos serais serian soy eres es somos sois son fui fuiste fue fuimos fuisteis fueron era eras eramos erais eran voy vas va vamos vais van ir iba ibas ibamos ibais iban'.split())
CJK = re.compile(r'[\u3400-\u9fff\uf900-\ufaff\u3040-\u30ff\uac00-\ud7af]')
CLOSE = set('，。！？；：、,.!?;:)]}»”’')
OPEN = set('([{«“‘¿¡')

def weak_word(word):
    normalized=''.join(c for c in unicodedata.normalize('NFD',word.casefold()) if unicodedata.category(c)!='Mn')
    return normalized.strip(',.!?;:，。！？；：') in WEAK

def read_json(path):
    return json.loads(Path(path).read_text('utf-8-sig'))

def plain(text):
    if not isinstance(text, str) or not text.strip():
        raise ValueError('Nonempty spoken text is required')
    if any(unicodedata.category(c) == 'Cc' and c not in '\r\n\t' for c in text):
        raise ValueError('Control characters are not valid spoken text')
    return re.sub(r'\s+', ' ', text).strip()

def identity(text):
    return ''.join(text.split())

def load_style(path):
    p = read_json(path)
    for key in ('width','height','font_size_px','max_line_width_px','bottom_margin_px'):
        value = p[key]
        if isinstance(value, bool) or not isinstance(value, (int,float)) or not math.isfinite(value) or value <= 0:
            raise ValueError('Invalid positive style field: '+key)
    if p['max_lines'] != 2 or p['max_line_width_px'] > p['width'] or p['bottom_margin_px']+p['font_size_px']*3 > p['height']:
        raise ValueError('Style must use two lines within the canvas')
    for key in ('outline_px','shadow_px','lead_ms','tail_ms','pause_split_ms'):
        if isinstance(p[key],bool) or not isinstance(p[key],(int,float)) or not math.isfinite(p[key]) or p[key] < 0:
            raise ValueError('Invalid nonnegative style field: '+key)
    if p['pause_split_ms']==0:
        raise ValueError('pause_split_ms must be positive')
    if not 0 <= p['shadow_opacity'] <= 1:
        raise ValueError('Invalid shadow opacity')
    return p

def load_font(text, size):
    from PIL import ImageFont
    from fontTools.ttLib import TTFont
    name = 'NotoSansCJKsc-Regular.otf' if CJK.search(text) or any(c in text for c in '\\{}') else 'NotoSans-Regular.ttf'
    path = ROOT/'assets'/name
    with TTFont(path) as tt:
        cmap = tt.getBestCmap()
        missing = sorted({c for c in text+ass_text(text) if not c.isspace() and ord(c) not in cmap})
        if missing:
            raise ValueError('Font has no glyph for: '+repr(''.join(missing))+'; supply text/font support before export')
        family = (tt['name'].getDebugName(16) or tt['name'].getDebugName(1))
    return ImageFont.truetype(str(path), round(size)), path, family

def break_positions(text):
    for i in range(1,len(text)):
        left,right=text[i-1],text[i]
        if right in CLOSE or left in OPEN:
            continue
        if left.isspace() or right.isspace() or CJK.match(left) or CJK.match(right):
            yield i

def make_wrapper(font, width):
    def measure(text):
        return max(font.getlength(text),font.getlength(ass_text(text)))
    @functools.lru_cache(maxsize=4096)
    def wrap(text):
        text = plain(text)
        if measure(text) <= width:
            return [text]
        choices=[]
        for i in break_positions(text):
            a,b=text[:i].rstrip(),text[i:].lstrip()
            if not a or not b:
                continue
            wa,wb=measure(a),measure(b)
            if max(wa,wb) <= width:
                weak = weak_word(a.split()[-1])
                choices.append((abs(wa-wb)/width+(1.5 if weak else 0),[a,b]))
        return min(choices,key=lambda v:v[0])[1] if choices else None
    return wrap

def chunks(anchors, wrap):
    dp={len(anchors):(0,None)}
    for i in range(len(anchors)-1,-1,-1):
        choices=[]
        for j in range(i+1,len(anchors)+1):
            if any(a.get('break_after') for a in anchors[i:j-1]):
                break
            text=''.join(a['text'] for a in anchors[i:j]).strip()
            lines=wrap(text)
            if not lines:
                break
            if j not in dp:
                continue
            words=text.split()
            weak=weak_word(words[-1])
            penalty=1+(1.5 if weak and j<len(anchors) else 0)
            if j<len(anchors):
                penalty += 0 if text[-1] in '.!?。！？' else .25 if text[-1] in ',;:，；：' else .6
            rest,_=dp[j]
            choices.append((penalty+rest,(i,j,lines)))
        if choices:
            dp[i]=min(choices,key=lambda v:v[0])
    if 0 not in dp:
        raise ValueError('ANCHOR_REFINEMENT_REQUIRED: an atomic phrase/word cannot fit two lines; obtain finer real anchors, do not shrink the font')
    result=[];at=0
    while at<len(anchors):
        item=dp[at][1];result.append(item);at=item[1]
    return result

def text_anchors(text):
    # Preserve original spacing; CJK permits character boundaries without inserting spaces.
    tokens=re.findall(r'\s*(?:[\u3400-\u9fff\uf900-\ufaff\u3040-\u30ff\uac00-\ud7af]|[^\s\u3400-\u9fff\uf900-\ufaff\u3040-\u30ff\uac00-\ud7af]+)',text)
    result=[]
    for t in tokens:
        if result and t[0] in CLOSE:
            result[-1]['text']+=t
        else:
            result.append({'text':t})
    return result

def get_text(path):
    if Path(path).suffix.lower()=='.json':
        us=read_json(path)['utterances']
        return [dict(id=u.get('id',f'u{i+1}'),text=plain(u['text']),speaker=u.get('speaker')) for i,u in enumerate(us)]
    return [dict(id=f'u{i+1}',text=plain(t)) for i,t in enumerate(Path(path).read_text('utf-8-sig').splitlines()) if t.strip()]

def validate_timed(data):
    duration=data['duration']
    if isinstance(duration,bool) or not isinstance(duration,(int,float)) or not math.isfinite(duration) or duration<=0:
        raise ValueError('A finite positive audio duration is required')
    last=0
    for u in data['utterances']:
        if not u['anchors'] or identity(u['text']) != identity(''.join(a['text'] for a in u['anchors'])):
            raise ValueError('Canonical text and speech anchors disagree')
        for a in u['anchors']:
            start,end=a['start'],a['end']
            if any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) for v in (start,end)) or not 0<=last<=start<end<=duration:
                raise ValueError('Speech anchors overlap, reverse, or exceed duration')
            plain(a['text']);last=end
    if not data['utterances']:
        raise ValueError('No speech supplied')

def transcribe(path, model_name, language, cache):
    from faster_whisper import WhisperModel
    from faster_whisper.audio import decode_audio
    audio=decode_audio(str(path),sampling_rate=16000)
    if len(audio)==0:
        raise ValueError('Empty audio')
    model=WhisperModel(model_name,device='cpu',compute_type='int8',download_root=str(cache))
    segments,info=model.transcribe(audio,language=language,word_timestamps=True,vad_filter=True,condition_on_previous_text=False,beam_size=5)
    raw=[];words=[]
    for segment in segments:
        raw.append(dict(start=segment.start,end=segment.end,text=segment.text))
        for word in segment.words or []:
            words.append(dict(text=word.word,start=word.start,end=word.end,probability=word.probability))
        if segment.words:
            words[-1]['break_after']=True
        if segment.text.strip() and not segment.words:
            raise ValueError('ASR supplied text without word times; cannot invent alignment')
    anchors=[];prefix='';merged=0
    for word in words:
        if not 0<=word['start']<=word['end']<=len(audio)/16000:
            raise ValueError('ASR word timing lies outside the actual audio')
        if anchors and (word['start']<anchors[-1]['end'] or word['start']==word['end']):
            anchors[-1]['text']+=word['text'];anchors[-1]['end']=max(anchors[-1]['end'],word['end']);anchors[-1]['break_after']=word.get('break_after',False);merged+=1
        elif word['start']==word['end']:
            prefix+=word['text'];merged+=1
        else:
            word['text']=prefix+word['text'];prefix='';anchors.append(word)
    if prefix or not anchors:
        raise ValueError('No speech recognized; no synchronized subtitles were produced')
    utterances=[dict(id='u1',text=''.join(a['text'] for a in anchors).strip(),anchors=anchors)]
    return dict(duration=len(audio)/16000,timing_source='faster-whisper 1.2.1, real audio word timestamp estimates; not human-verified',language=info.language,utterances=utterances,asr_segments=raw,asr_words=words,merged_atomic_timing_groups=merged)

def make_cues(utterances, wrap, timed, p, duration=None):
    cues=[]
    for u in utterances:
        aa=[dict(a) for a in u['anchors']] if timed else text_anchors(u['text'])
        if timed:
            for left,right in zip(aa,aa[1:]):
                if right['start']-left['end'] >= p['pause_split_ms']/1000:
                    left['break_after']=True
        for i,j,lines in chunks(aa,wrap):
            # Preserve the original paragraph for editors; model line breaks belong only to ASS/preview.
            c=dict(id=f'c{len(cues)+1:04d}',utterance_id=u['id'],text=plain(''.join(a['text'] for a in aa[i:j])),layout_lines=lines)
            if timed:
                c.update(speech_start=aa[i]['start'],speech_end=aa[j-1]['end'])
            cues.append(c)
    if timed:
        for i,c in enumerate(cues):
            prev=cues[i-1]['speech_end'] if i else 0
            nxt=cues[i+1]['speech_start'] if i+1<len(cues) else duration
            c['start']=max(0,c['speech_start']-min(p['lead_ms']/1000,max(0,(c['speech_start']-prev)/3)))
            c['end']=min(duration,c['speech_end']+min(p['tail_ms']/1000,max(0,(nxt-c['speech_end'])/3)))
            # ASS has centisecond precision. Quantize to a shared representation for both files.
            c['start']=round(c['start']*100)/100;c['end']=round(c['end']*100)/100
            if c['end']<=c['start'] or (i and cues[i-1]['end']>c['start']):
                raise ValueError('Caption collapses/overlaps at centisecond precision; review the real anchors')
    if identity(''.join(u['text'] for u in utterances))!=identity(''.join(c['text'] for c in cues)):
        raise ValueError('Subtitle text was lost, duplicated, or reordered')
    return cues

def clock(seconds, ass=False):
    units=round(seconds*(100 if ass else 1000));base=100 if ass else 1000
    h,rem=divmod(units,3600*base);m,rem=divmod(rem,60*base);s,f=divmod(rem,base)
    return f'{h}:{m:02}:{s:02}.{f:02}' if ass else f'{h:02}:{m:02}:{s:02},{f:03}'

def ass_text(text):
    # ASS has no portable literal backslash/braces escape; use visible fullwidth equivalents.
    return text.replace('\\','＼').replace('{','｛').replace('}','｝').replace('\n',r'\N')

def write_ass(path,cues,p,family):
    shadow_alpha=round((1-p['shadow_opacity'])*255)
    margin=round((p['width']-p['max_line_width_px'])/2)
    head=f'''[Script Info]
; Generated by fixed-two-line-subtitles 1.0.1
ScriptType: v4.00+
PlayResX: {p['width']}
PlayResY: {p['height']}
LayoutResX: {p['width']}
LayoutResY: {p['height']}
WrapStyle: 2
ScaledBorderAndShadow: yes
YCbCr Matrix: None

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{family},{p['font_size_px']},&H00FFFFFF,&H00FFFFFF,&H00000000,&H{shadow_alpha:02X}000000,0,0,0,0,100,100,0,0,1,{p['outline_px']},{p['shadow_px']},2,{margin},{margin},{round(p['bottom_margin_px'])},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
'''
    rows=[]
    for c in cues:
        layout_text='\n'.join(c.get('layout_lines',c['text'].splitlines()))
        rows.append(f'Dialogue: 0,{clock(c["start"],True)},{clock(c["end"],True)},Default,,0,0,0,,{ass_text(layout_text)}')
    path.write_text(head+'\n'.join(rows)+'\n','utf-8-sig')

def preview(path,cues,p,font):
    from PIL import Image,ImageDraw
    chosen=max(cues,key=lambda c:len(c['text']))
    im=Image.new('RGB',(round(p['width']),round(p['height'])),'#30343b');d=ImageDraw.Draw(im)
    lines=chosen.get('layout_lines',chosen['text'].splitlines());height=p['font_size_px']*1.3
    y=p['height']-p['bottom_margin_px']-len(lines)*height
    for line in lines:
        d.text((p['width']/2,y),line,font=font,fill='white',stroke_width=math.ceil(p['outline_px']),stroke_fill='black',anchor='mt');y+=height
    im.save(path)

def run(args):
    source=Path(args.input).expanduser().resolve(strict=True)
    out=Path(args.output).expanduser().resolve()
    if out.exists():
        raise ValueError('Output already exists; originals and previous results are preserved')
    p=load_style(args.profile)
    timed=args.mode!='text'
    data=(transcribe(source,args.model,args.language,Path(args.cache_dir).expanduser()) if args.mode=='audio' else read_json(source)) if timed else dict(utterances=get_text(source))
    if timed:
        validate_timed(data)
    if not data['utterances']:
        raise ValueError('No confirmed spoken text supplied')
    text=''.join(u['text'] for u in data['utterances'])
    font,font_path,family=load_font(text,p['font_size_px'])
    cues=make_cues(data['utterances'],make_wrapper(font,p['max_line_width_px']),timed,p,data.get('duration'))
    replacements=[]
    for c in cues:
        widths=[max(font.getlength(line),font.getlength(ass_text(line))) for line in c['layout_lines']]
        if not 1<=len(widths)<=2 or max(widths)>p['max_line_width_px']:
            raise ValueError('Layout check failed')
        c['line_widths_px']=widths
        if any(x in c['text'] for x in ('\\','{','}')):
            replacements.append(c['id'])
    report=dict(schema_version=1,version='1.0.1',status='TIMED_ASR_REVIEW_REQUIRED' if timed else 'UNTIMED_AWAITING_AUDIO',input_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),input_name=source.name,timing_source=data.get('timing_source','supplied word timestamps; source truth must be reviewed') if timed else None,duration=data.get('duration'),language=data.get('language'),font=font_path.name,font_family=family,profile=p,cues=cues,srt_manual_line_breaks=False,native_rendering_verified=False,ass_visible_control_replacements=replacements,limits=['SRT/text are single paragraphs; native editor wrapping is unverified.','Layout preview is not native editor rendering proof.','ASR text/timing requires source review.' if timed else 'No audio: no synchronized SRT/ASS was produced.','ASS pixels are not calibrated Jianying UI units.'])
    out.parent.mkdir(parents=True,exist_ok=True)
    # The temporary directory is created inside the verified output parent and only contains this run's files.
    with tempfile.TemporaryDirectory(prefix='.subtitle-',dir=out.parent) as tmp_name:
        tmp=Path(tmp_name).resolve()
        if not tmp.is_relative_to(out.parent):
            raise ValueError('Temporary path escaped output parent')
        (tmp/('captions.json' if timed else 'captions.untimed.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2),'utf-8')
        (tmp/'source-record.json').write_text(json.dumps(data,ensure_ascii=False,indent=2),'utf-8')
        (tmp/'style.json').write_text(json.dumps(p,ensure_ascii=False,indent=2),'utf-8')
        (tmp/'fonts').mkdir();shutil.copy2(font_path,tmp/'fonts'/font_path.name);shutil.copy2(ROOT/'assets/OFL.txt',tmp/'fonts/OFL.txt')
        preview(tmp/'layout-preview.png',cues,p,font)
        if timed:
            srt='\n\n'.join(f'{i+1}\n{clock(c["start"])} --> {clock(c["end"])}\n{c["text"]}' for i,c in enumerate(cues))+'\n'
            (tmp/'captions.srt').write_text(srt,'utf-8-sig');write_ass(tmp/'captions.ass',cues,p,family)
        else:
            (tmp/'字幕排版稿.txt').write_text('待实际音频对齐；以下编号不是时间码。每条正文为一个自然段，不插手动换行。\n\n'+'\n\n'.join(f'[{i+1}]\n{c["text"]}' for i,c in enumerate(cues))+'\n','utf-8')
            (tmp/'待对齐说明.txt').write_text('没有音频，本次仅完成原句排版。请提供最终音频后生成真实时间字幕。本目录没有SRT/ASS同步交付。\n','utf-8')
        tmp.rename(out)
    return dict(status=report['status'],captions=len(cues),output=str(out),synchronized=timed,ass_control_replacements=replacements)

def main():
    # Keep Chinese paths and subtitle text readable when uv launches Python on Windows.
    for stream in (sys.stdout,sys.stderr):
        if hasattr(stream,'reconfigure'):
            stream.reconfigure(encoding='utf-8')
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='mode',required=True)
    for mode in ('audio','text','timed'):
        p=sub.add_parser(mode)
        p.add_argument('--input',required=True);p.add_argument('--output',required=True)
        p.add_argument('--profile',default=str(ROOT/'style.json'))
        if mode=='audio':
            p.add_argument('--language');p.add_argument('--model',default='small')
            p.add_argument('--cache-dir',default=str(Path.home()/'.cache/fixed-two-line-subtitles/models'))
    try:
        print(json.dumps(run(parser.parse_args()),ensure_ascii=False))
    except Exception as exc:
        print(json.dumps(dict(status='FAILED',error=str(exc)),ensure_ascii=False),file=sys.stderr)
        return 1
    return 0

if __name__=='__main__':
    raise SystemExit(main())
