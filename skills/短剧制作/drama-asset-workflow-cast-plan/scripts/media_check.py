"""Actual PNG/Windows native/optional Pillow decoding. Never certifies image meaning."""
import hashlib
import json
import os
import posixpath
import re
import struct
import subprocess
import zipfile
import zlib
import wave
from pathlib import Path
from xml.etree import ElementTree

MAX_BYTES = 256 * 1024 * 1024
MAX_PIXELS = 64 * 1024 * 1024


def inspect_wav(path):
    """Validate supported PCM WAVE container/payload only, never listening quality."""
    path=Path(path)
    if not path.is_file() or not 0 < path.stat().st_size <= MAX_BYTES:
        raise ValueError('WAV absent, empty or exceeds validation budget')
    data=path.read_bytes()
    if len(data)<12 or data[:4]!=b'RIFF' or data[8:12]!=b'WAVE' or int.from_bytes(data[4:8],'little')+8>len(data):
        raise ValueError('Invalid or truncated RIFF/WAVE container')
    # wave.getnframes() floors data_size / frame_size. Inspect the declared
    # chunks too so an otherwise readable final partial sample is not ignored.
    limit=int.from_bytes(data[4:8],'little')+8
    pos=12;fmt=None;data_size=None
    while pos<limit:
        if pos+8>limit:raise ValueError('Truncated WAV chunk header')
        kind=data[pos:pos+4];size=int.from_bytes(data[pos+4:pos+8],'little')
        start=pos+8;end=start+size
        if end>limit:raise ValueError('WAV chunk extends beyond declared RIFF container')
        if kind==b'fmt ':
            if fmt is not None or size<16:raise ValueError('Invalid or duplicate WAV format chunk')
            fmt=struct.unpack('<HHIIHH',data[start:start+16])
        elif kind==b'data':
            if data_size is not None or fmt is None:raise ValueError('Invalid WAV data chunk order or duplication')
            data_size=size
        # Common PCM writers omit an odd final data padding byte; the actual
        # sample frames remain complete. Other chunks still need RIFF padding.
        pos=end+(size&1)
        if end==limit and kind==b'data':pos=end
        if pos>limit:raise ValueError('Missing WAV chunk padding')
    if fmt is None or data_size is None:raise ValueError('WAV format/data chunk absent')
    _,declared_channels,declared_rate,declared_byte_rate,declared_align,bits=fmt
    frame_size=declared_channels*((bits+7)//8)
    if (not frame_size or declared_align!=frame_size or declared_byte_rate!=declared_rate*frame_size or
            data_size%frame_size):
        raise ValueError('WAV PCM size/alignment/rate must describe complete sample frames')
    try:
        with wave.open(str(path),'rb') as stream:
            channels,width,rate,frames=stream.getnchannels(),stream.getsampwidth(),stream.getframerate(),stream.getnframes()
            expected=channels*width*frames
            if not channels or not width or not rate or not frames or expected>MAX_BYTES:
                raise ValueError('WAV has no usable frames or exceeds validation budget')
            payload=stream.readframes(frames)
            if len(payload)!=expected:raise ValueError('WAV frame payload is truncated')
    except (wave.Error,EOFError,OSError) as exc:
        raise ValueError('Unsupported or invalid WAV container: '+str(exc)) from exc
    return {'format':'WAV','channels':channels,'sample_width':width,'sample_rate':rate,'frames':frames,
            'container_verified':True,'quality_verified_by_tool':False,'subject_sha256':hashlib.sha256(data).hexdigest()}


def windows_decode(path):
    if os.name!='nt':raise ValueError('Native Windows decoder unavailable')
    script=r'''
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Drawing
$stream=$null;$image=$null;$bitmap=$null;$graphics=$null
try {
  $stream=[System.IO.File]::OpenRead($env:DRAMA_IMAGE_VALIDATE_PATH)
  $image=[System.Drawing.Image]::FromStream($stream,$false,$true)
  if ([long]$image.Width*$image.Height -gt 67108864) { throw 'Image exceeds validation pixel budget' }
  $format='UNKNOWN'
  foreach ($name in @('Jpeg','Png','Gif','Bmp','Tiff')) {
    if ($image.RawFormat.Guid -eq [System.Drawing.Imaging.ImageFormat]::$name.Guid) { $format=$name.ToUpperInvariant() }
  }
  if ($format -eq 'Jpeg') { $format='JPEG' }
  $bitmap=New-Object System.Drawing.Bitmap($image.Width,$image.Height)
  $graphics=[System.Drawing.Graphics]::FromImage($bitmap)
  $graphics.DrawImageUnscaled($image,0,0)
  @{format=$format;width=$image.Width;height=$image.Height;decoded=$true;decoder='Windows-GDI+'} | ConvertTo-Json -Compress
} finally {
  if($graphics){$graphics.Dispose()};if($bitmap){$bitmap.Dispose()};if($image){$image.Dispose()};if($stream){$stream.Dispose()}
}
'''
    env=dict(os.environ,DRAMA_IMAGE_VALIDATE_PATH=str(Path(path).resolve()))
    run=subprocess.run(['powershell.exe','-NoLogo','-NoProfile','-NonInteractive','-Command',script],
        env=env,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=30,creationflags=0x08000000)
    if run.returncode:raise ValueError('Native image decode failed: '+run.stderr.strip()[:500])
    result=json.loads(run.stdout)
    if not result.get('decoded') or result.get('format')=='UNKNOWN':raise ValueError('Native decoder did not identify the image')
    return result


def png_decode(data):
    if not data.startswith(b'\x89PNG\r\n\x1a\n'):
        raise ValueError('Not a PNG signature')
    pos = 8
    header = None
    compressed = bytearray()
    ended = False
    palette = None
    transparency = None
    idat_started=False
    idat_ended=False
    while pos < len(data):
        if pos + 12 > len(data):
            raise ValueError('Truncated PNG chunk')
        size = struct.unpack('!I', data[pos:pos+4])[0]
        kind = data[pos+4:pos+8]
        if not re.fullmatch(rb'[A-Za-z]{2}[A-Z][A-Za-z]',kind):
            raise ValueError('Invalid PNG chunk name or reserved bit')
        end = pos + 12 + size
        if end > len(data):
            raise ValueError('Truncated PNG payload')
        payload = data[pos+8:pos+8+size]
        if zlib.crc32(kind + payload) & 0xffffffff != struct.unpack('!I', data[pos+8+size:end])[0]:
            raise ValueError('PNG CRC mismatch')
        if header is None and kind != b'IHDR':
            raise ValueError('PNG must start with IHDR')
        if idat_started and kind!=b'IDAT':idat_ended=True
        if kind == b'IHDR':
            if header is not None or len(payload) != 13:
                raise ValueError('Invalid PNG IHDR')
            header = struct.unpack('!2I5B', payload)
        elif kind == b'PLTE':
            if palette is not None or transparency is not None or idat_started or header[3] in (0,4) or not payload or len(payload) % 3 or len(payload) > 768:
                raise ValueError('Invalid PNG palette')
            palette = len(payload) // 3
            if header[3] == 3 and palette > 1 << header[2]:
                raise ValueError('PNG palette exceeds indexed bit depth')
        elif kind == b'tRNS':
            depth, color = header[2:4]
            if transparency is not None or idat_started:
                raise ValueError('PNG tRNS must be unique and precede IDAT')
            if color == 0:
                if len(payload) != 2 or int.from_bytes(payload, 'big') >= 1 << depth:
                    raise ValueError('Invalid grayscale PNG transparency')
            elif color == 2:
                if len(payload) != 6 or any(v >= 1 << depth for v in struct.unpack('!3H', payload)):
                    raise ValueError('Invalid RGB PNG transparency')
            elif color == 3:
                if palette is None or not 1 <= len(payload) <= palette:
                    raise ValueError('Indexed PNG transparency requires its preceding palette')
            else:
                raise ValueError('PNG transparency chunk is forbidden for alpha/unknown color type')
            transparency = payload
        elif kind == b'IDAT':
            if idat_ended:raise ValueError('PNG IDAT chunks must be consecutive')
            idat_started=True
            compressed.extend(payload)
        elif kind == b'IEND':
            if payload or end != len(data):
                raise ValueError('Invalid PNG end or trailing bytes')
            ended = True
            break
        elif kind[:1].isupper() and kind not in (b'cHRM',):
            raise ValueError('Unsupported critical PNG chunk: ' + repr(kind))
        pos = end
    if not header or not ended or not compressed:
        raise ValueError('Incomplete PNG')
    w, h, depth, color, compression, filtering, interlace = header
    depths = {0:(1,2,4,8,16), 2:(8,16), 3:(1,2,4,8), 4:(8,16), 6:(8,16)}
    channels = {0:1, 2:3, 3:1, 4:2, 6:4}
    if not w or not h or w*h > MAX_PIXELS or depth not in depths.get(color, ()) or compression or filtering:
        raise ValueError('Invalid or oversized PNG geometry/encoding')
    if interlace not in (0,1):raise ValueError('Invalid PNG interlace value')
    if interlace:
        raise ValueError('Interlaced PNG needs a full optional decoder')
    if color == 3 and palette is None:
        raise ValueError('Indexed PNG missing palette')
    stride = (w * depth * channels[color] + 7) // 8
    expected = (stride + 1) * h
    if expected > MAX_BYTES:
        raise ValueError('Decoded image exceeds validation budget')
    try:
        decoder = zlib.decompressobj()
        raw = decoder.decompress(bytes(compressed), expected + 1)
    except zlib.error as exc:
        raise ValueError('PNG compressed pixel stream is invalid: ' + str(exc)) from exc
    if len(raw) != expected or not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:
        raise ValueError('PNG scanline stream is truncated or oversized')
    previous = bytearray(stride)
    bpp = max(1, (depth * channels[color] + 7) // 8)
    for y in range(h):
        start = y * (stride+1)
        filt = raw[start]
        if filt > 4:
            raise ValueError('Invalid PNG row filter')
        row = bytearray(raw[start+1:start+1+stride])
        for x in range(stride):
            left = row[x-bpp] if x >= bpp else 0
            up = previous[x]
            corner = previous[x-bpp] if x >= bpp else 0
            if filt == 1: predictor = left
            elif filt == 2: predictor = up
            elif filt == 3: predictor = (left + up) // 2
            elif filt == 4:
                p = left + up - corner
                distances = [abs(p-left), abs(p-up), abs(p-corner)]
                predictor = (left, up, corner)[distances.index(min(distances))]
            else: predictor = 0
            row[x] = (row[x] + predictor) & 255
        if color == 3:
            mask = (1 << depth)-1
            if any(((row[(x*depth)//8] >> (8-depth-(x*depth)%8)) & mask) >= palette for x in range(w)):
                raise ValueError('PNG palette index out of range')
        previous = row
    return dict(format='PNG', width=w, height=h, decoded=True, decoder='stdlib-png/1')


def inspect_image(path):
    path = Path(path)
    if not path.is_file() or not 0 < path.stat().st_size <= MAX_BYTES:
        raise ValueError('Image absent, empty or larger than validation budget')
    data = path.read_bytes()
    try:
        result = png_decode(data)
    except ValueError as png_error:
        if data.startswith(b'\x89PNG\r\n\x1a\n') and 'Interlaced PNG' not in str(png_error):
            raise
        native_error=None
        if os.name=='nt':
            try:
                result=windows_decode(path)
                result['subject_sha256']=hashlib.sha256(data).hexdigest()
                return result
            except (OSError,ValueError,subprocess.SubprocessError) as exc:native_error=str(exc)
        try:
            from PIL import Image
        except ImportError:
            raise ValueError(str(png_error) + '; '+str(native_error or 'No native decoder')+'; optional Pillow unavailable; no technical pass inferred') from png_error
        try:
            with Image.open(path) as im:
                if im.width*im.height > MAX_PIXELS:
                    raise ValueError('Image exceeds validation pixel budget')
                im.verify()
            with Image.open(path) as im:
                im.load()
                result = dict(format=im.format, width=im.width, height=im.height, decoded=True, decoder='Pillow')
        except Exception as exc:
            raise ValueError('Image decoding failed: ' + str(exc)) from exc
    result['subject_sha256'] = hashlib.sha256(data).hexdigest()
    return result


def check_reference_aspect(width, height):
    """Inclusive Jiumeng reference bounds, without floating-point rounding."""
    if any(type(value) is not int or value <= 0 for value in (width, height)):
        raise ValueError('Positive integer image width and height required')
    if width * 5 < height * 2 or width * 2 > height * 5:
        raise ValueError(f'ASSET_REFERENCE_ASPECT_RATIO: {width}x{height}; '
                         'reference width/height must be within [0.4, 2.5]')


def target_spec(plan=None, kind=None, *, require_geometry=False, reference_asset=True):
    plan = plan or {}
    if not isinstance(plan,dict):raise ValueError('Plan must be an object')
    if not isinstance(plan.get('target_spec', {}), dict):
        raise ValueError('target_spec must be an object')
    import math
    import unicodedata
    spec = dict(plan.get('target_spec', {}))
    text = unicodedata.normalize('NFKC',str(plan.get('target_specification', '')))
    pixel_word=r'(?:(?:px|pixels?|p[ií]xel(?:es)?)(?![A-Za-z])|像素)'
    unit=r'(?:'+pixel_word+r')?'
    number=r'[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?'
    pair_pattern=r'(?<![\d.])('+number+r')\s*'+unit+r'\s*(?:[xX×*]|\b(?:by|por)\b)\s*('+number+r')\s*'+unit+r'(?![\d.])'
    pair_matches=list(re.finditer(pair_pattern,text,re.I))
    if any(not re.fullmatch(r'\d{1,9}',v) for match in pair_matches for v in match.groups()):
        raise ValueError('Text pixel dimensions must be positive decimal integers')
    sizes={tuple(map(int,m.groups())) for m in pair_matches}
    # Collect each named axis, including a trailing single-axis qualification.
    # Finding one complete pair must not hide another explicit width/height.
    axis_name=r'宽(?:度)?|高(?:度)?|\b(?:width|height|ancho|anchura|alto|altura)\b'
    axis_pattern=r'('+axis_name+r')\s*[:：=]?\s*('+number+r')\s*'+unit+r'(?![\d.])'
    axis_matches=list(re.finditer(axis_pattern,text,re.I))
    suffix_pattern=r'(?<![\d.])('+number+r')\s*'+unit+r'\s*('+axis_name+r')'
    suffix_matches=list(re.finditer(suffix_pattern,text,re.I))
    # A number belongs to one adjacent axis expression. Resolve left-to-right
    # before collecting values so "width 32px height 18px" cannot also bind
    # that same 32px to height (or invert the suffix form).
    axis_tokens=[]
    candidates=[(m,False) for m in axis_matches]+[(m,True) for m in suffix_matches]
    for match,suffix in sorted(candidates,key=lambda x:(x[0].start(),-x[0].end())):
        if not any(match.start()<m.end() and m.start()<match.end() for m,_ in axis_tokens):
            axis_tokens.append((match,suffix))
    axes={'width':set(),'height':set()}
    axis_values=[(m[2],m[1]) if suffix else (m[1],m[2]) for m,suffix in axis_tokens]
    for name,value in axis_values:
        if not re.fullmatch(r'\d{1,9}',value):raise ValueError('Text pixel dimensions must be positive decimal integers')
        key='width' if name.lower() in ('宽','宽度','width','ancho','anchura') else 'height'
        axes[key].add(int(value))
    if any(len(v)>1 for v in axes.values()):raise ValueError('Conflicting textual image axis specifications')
    if axes['width'] and axes['height']:
        sizes.add((next(iter(axes['width'])),next(iter(axes['height']))))
    for w,h in sizes:
        if (axes['width'] and axes['width']!={w}) or (axes['height'] and axes['height']!={h}):
            raise ValueError('Conflicting textual image axis specifications')
    for key,values in axes.items():
        if values:
            value=next(iter(values))
            if not value or key in spec and spec[key]!=value:raise ValueError('Structured target contradicts textual pixel specification')
            spec[key]=value
    # Any explicit pixel token or axis marker must belong to a recognized form.
    # Mask accepted spans before checking, rather than ignoring the rest of a
    # string once a single complete pair was found.
    remainder=list(text)
    for match in pair_matches+[m for m,_ in axis_tokens]:
        remainder[match.start():match.end()]=' '*(match.end()-match.start())
    remainder=''.join(remainder)
    ratio_matches=re.findall(r'(?<![\d.])('+number+r')\s*(?:[:：]|\bto\b)\s*('+number+r')(?![\d.])',text,re.I)
    if any(not re.fullmatch(r'\d{1,9}',v) for pair in ratio_matches for v in pair):
        raise ValueError('Text aspect ratio must contain positive decimal integers')
    ratios={tuple(map(int,m)) for m in ratio_matches}
    if re.search(r'(?<![A-Za-z_])'+pixel_word+r'|\d\s*(?:px|pixels?|p[ií]xel(?:es)?|像素)|(?:'+axis_name+r')\s*[:：=]?\s*\d',remainder,re.I):
        raise ValueError('Explicit pixel target could not be parsed; use width x height or structured target_spec consistently')
    if any(not a or not b for a,b in sizes|ratios):raise ValueError('Text specification must be positive')
    ratios={(a//math.gcd(a,b),b//math.gcd(a,b)) for a,b in ratios}
    if len(sizes)>1 or len(ratios)>1:raise ValueError('Conflicting textual image specifications')
    if sizes:
        w,h=next(iter(sizes))
        if any(k in spec and spec[k]!=v for k,v in (('width',w),('height',h))):
            raise ValueError('Structured target contradicts textual pixel specification')
        spec.update(width=w,height=h)
    if ratios:
        ratio=next(iter(ratios))
        if 'aspect_ratio' in spec:
            row=spec['aspect_ratio']
            if not isinstance(row,list) or len(row)!=2 or any(type(v) is not int or v<=0 for v in row):raise ValueError('Invalid structured aspect ratio')
            if row[0]*ratio[1]!=row[1]*ratio[0]:raise ValueError('Structured target contradicts textual aspect ratio')
        spec['aspect_ratio']=list(ratio)
    formats={{'JPG':'JPEG','TIF':'TIFF'}.get(x.upper(),x.upper()) for x in re.findall(r'\b(PNG|JPEG|JPG|WEBP|GIF|BMP|TIFF|TIF)\b',text,re.I)}
    if len(formats)>1:raise ValueError('Conflicting textual image formats')
    if 'format' in spec:
        if not isinstance(spec['format'],str) or not spec['format'].strip():raise ValueError('Nonempty target format required')
        spec['format']={'JPG':'JPEG','TIF':'TIFF'}.get(spec['format'].upper(),spec['format'].upper())
    if formats:
        fmt=next(iter(formats))
        if 'format' in spec and spec['format']!=fmt:raise ValueError('Structured target contradicts textual format')
        spec['format']=fmt
    for key in ('width','height'):
        if key in spec and (type(spec[key]) is not int or spec[key] <= 0):
            raise ValueError('Positive integer '+key+' required')
    if ('width' in spec) != ('height' in spec):
        raise ValueError('Width and height must be specified together')
    if 'aspect_ratio' in spec and (not isinstance(spec['aspect_ratio'], list) or len(spec['aspect_ratio']) != 2 or any(type(x) is not int or x <= 0 for x in spec['aspect_ratio'])):
        raise ValueError('aspect_ratio must contain two positive integers')
    if 'aspect_ratio' in spec:
        a,b=spec['aspect_ratio'];g=math.gcd(a,b);spec['aspect_ratio']=[a//g,b//g]
        if 'width' in spec and spec['width']*b!=spec['height']*a:raise ValueError('Pixel dimensions contradict target aspect ratio')
    # Only the requirement's own scene specification can opt into approximate 16:9.
    spec.pop('_near_scene_16_9', None)
    if (kind == 'scene' and spec.get('aspect_ratio') == [16, 9] and 'width' not in spec
            and '接近16:9' in (part.strip() for part in text.split(';'))):
        spec['_near_scene_16_9'] = True
    if require_geometry and 'width' not in spec and 'aspect_ratio' not in spec:
        raise ValueError('Explicit target aspect_ratio or width/height required before generation')
    if reference_asset and 'width' in spec:
        check_reference_aspect(spec['width'], spec['height'])
    if reference_asset and 'aspect_ratio' in spec:
        check_reference_aspect(*spec['aspect_ratio'])
    return spec


def validate_image(path, spec, *, reference_asset=False):
    info = inspect_image(path)
    if reference_asset:
        check_reference_aspect(info['width'], info['height'])
    if 'width' in spec and (info['width'],info['height']) != (spec['width'],spec['height']):
        raise ValueError('Actual pixels differ from target: '+str(info))
    if 'aspect_ratio' in spec:
        a,b=spec['aspect_ratio']
        target_scaled = info['height'] * a
        difference = abs(info['width'] * b - target_scaled)
        if difference and (not spec.get('_near_scene_16_9') or 100 * difference > target_scaled):
            raise ValueError('Actual aspect ratio differs from target: '+str(info))
    if spec.get('format') and info['format'].upper() != str(spec['format']).upper():
        raise ValueError('Actual format differs from target')
    return info


def validate_document(path):
    path = Path(path)
    if not path.stat().st_size:
        raise ValueError('Empty source document')
    if path.suffix.lower() == '.docx':
        try:
            with zipfile.ZipFile(path) as doc:
                members=doc.infolist()
                names=[m.filename for m in members]
                if len(names)!=len(set(names)) or sum(m.file_size for m in members)>MAX_BYTES:
                    raise ValueError('DOCX duplicate members or decoded size exceeds budget')
                if doc.testzip() is not None:
                    raise ValueError('Invalid DOCX container CRC')
                ct_ns='{http://schemas.openxmlformats.org/package/2006/content-types}'
                rel_ns='{http://schemas.openxmlformats.org/package/2006/relationships}'
                content=ElementTree.fromstring(doc.read('[Content_Types].xml'))
                rels=ElementTree.fromstring(doc.read('_rels/.rels'))
                if content.tag!=ct_ns+'Types' or rels.tag!=rel_ns+'Relationships':
                    raise ValueError('Invalid DOCX package XML roots')
                main_types={'http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument',
                            'http://purl.oclc.org/ooxml/officeDocument/relationships/officeDocument'}
                main=[r for r in rels.findall(rel_ns+'Relationship') if r.get('Type') in main_types]
                if len(main)!=1 or main[0].get('TargetMode','Internal')!='Internal':
                    raise ValueError('DOCX requires one internal main document relationship')
                target=main[0].get('Target','')
                if not target or '\\' in target or ':' in target or '?' in target or '#' in target:
                    raise ValueError('Invalid DOCX main document target')
                part=posixpath.normpath(target.lstrip('/'))
                if part.startswith('../') or part=='.':raise ValueError('Invalid DOCX main document target')
                overrides=[r for r in content.findall(ct_ns+'Override') if r.get('PartName')=='/'+part]
                if len(overrides)!=1 or overrides[0].get('ContentType')!='application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml':
                    raise ValueError('DOCX main document content type is invalid')
                xml=ElementTree.fromstring(doc.read(part))
                word_namespaces=('http://schemas.openxmlformats.org/wordprocessingml/2006/main',
                                 'http://purl.oclc.org/ooxml/wordprocessingml/main')
                ns=next(('{'+n+'}' for n in word_namespaces if xml.tag=='{'+n+'}document'),None)
                if ns is None or len(xml.findall(ns+'body'))!=1:
                    raise ValueError('DOCX requires a WordprocessingML document and body')
                body=xml.find(ns+'body')
                texts=[t.text or '' for paragraph in body.iter(ns+'p') for t in paragraph.iter(ns+'t')]
                if not ''.join(texts).strip():raise ValueError('DOCX document text is empty')
        except (zipfile.BadZipFile,KeyError,ElementTree.ParseError,RuntimeError,zlib.error) as exc:
            raise ValueError('Invalid DOCX source: '+str(exc)) from exc
    elif path.suffix.lower() in ('.txt','.md'):
        if not path.read_text(encoding='utf-8-sig').strip():
            raise ValueError('Source text is blank')
