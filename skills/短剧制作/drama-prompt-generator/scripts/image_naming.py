"""Local image naming contract; no network or automatic conversion."""
import os, re, subprocess, json, shutil, hashlib
from pathlib import Path, PureWindowsPath

def planned_filename(req):
    """Return a safe planned basename; this does not create or convert a file."""
    code, short = req.get('formal_prompt_code'), req.get('short_name')
    for value in (code, short):
        if (not isinstance(value, str) or not value or value != value.strip()
            or value.endswith('.') or any(ord(c) < 32 or c in '<>:"/\\|?*_' for c in value)
            or value in ('.','..') or re.fullmatch(r'(?i:con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\..*)?', value)):
            raise ValueError('Code and short name must be safe single Windows components without underscores')
    prefixes = {'character':'C','scene':'S','prop':'P','animal':'A','group':'G'}
    prefix = prefixes.get(req.get('kind'))
    if prefix is None or not re.fullmatch(prefix+r'[1-9][0-9]*', code):
        raise ValueError('Use the compact image code for the actual asset kind, starting at 1')
    if req.get('kind') == 'character':
        adopted = req.get('adopted_character_name')
        if not isinstance(adopted, str) or not adopted.strip() or not short.startswith(adopted):
            raise ValueError('Character short name must start with the explicitly bound adopted name')
        tail = short[len(adopted):]
    else:
        tail = short
    if tail and not re.search(r'[\u3400-\u9fff]', tail):
        raise ValueError('State or non-character short name must contain Chinese characters')
    if tail and not re.fullmatch(r'[\u3400-\u9fff0-9 ，。、“”‘’（）《》·—-]+', tail):
        raise ValueError('Except for the adopted character name, short name uses Chinese, numbers and suitable punctuation')
    version, ext = req.get('planned_version'), req.get('planned_extension')
    if not isinstance(version, str) or not re.fullmatch(r'v[0-9]{2,}', version) or int(version[1:]) < 1:
        raise ValueError('Version must be vNN with a positive number')
    if ext not in ('.png','.jpg','.jpeg','.gif','.bmp','.tif','.tiff','.webp'):
        raise ValueError('Use a supported lowercase image extension')
    return f'{code}_{short}_{version}{ext}'



EXTENSIONS={'PNG':'.png','JPEG':'.jpg','GIF':'.gif','BMP':'.bmp','TIFF':'.tif','WEBP':'.webp'}

def decoded_extension(path):
    path=Path(path)
    try:
        from PIL import Image
        with Image.open(path) as im:
            im.load(); fmt=im.format
    except ImportError:
        if os.name!='nt': raise ValueError('IMAGE_DECODER_UNAVAILABLE')
        script=r"""Add-Type -AssemblyName System.Drawing; $image=[System.Drawing.Image]::FromFile($env:CODEX_PROMPT_IMAGE_INPUT); try { $map=@{Png='PNG';Jpeg='JPEG';Gif='GIF';Bmp='BMP';Tiff='TIFF'}; foreach ($name in $map.Keys) { if ($image.RawFormat.Guid -eq [System.Drawing.Imaging.ImageFormat]::$name.Guid) { Write-Output $map[$name]; exit 0 } }; exit 2 } finally { $image.Dispose() }"""
        env=dict(os.environ,CODEX_PROMPT_IMAGE_INPUT=str(path))
        result=subprocess.run(['powershell','-NoProfile','-NonInteractive','-Command',script],env=env,capture_output=True,text=True)
        if result.returncode: raise ValueError('IMAGE_DECODER_UNAVAILABLE_OR_INVALID')
        fmt=result.stdout.strip().upper()
    except Exception as exc: raise ValueError('IMAGE_DECODE_FAILED') from exc
    if fmt not in EXTENSIONS: raise ValueError('IMAGE_FORMAT_UNSUPPORTED')
    original=path.suffix.lower()
    if fmt=='JPEG' and original=='.jpeg': return '.jpeg'
    if fmt=='TIFF' and original=='.tiff': return '.tiff'
    return EXTENSIONS[fmt]

def copy_image(src,target,sha):
    target=Path(target);target.parent.mkdir(parents=True,exist_ok=True)
    if target.exists():
        if not target.is_file() or hashlib.sha256(target.read_bytes()).hexdigest()!=sha: raise ValueError('IMAGE_WORK_COPY_CONFLICT')
        return
    created=False
    try:
        with Path(src).open('rb') as inp, target.open('xb') as out:
            created=True
            shutil.copyfileobj(inp,out)
        if hashlib.sha256(target.read_bytes()).hexdigest()!=sha: raise ValueError('IMAGE_WORK_COPY_CHANGED')
    except Exception:
        if created and target.is_file(): target.unlink()
        raise
