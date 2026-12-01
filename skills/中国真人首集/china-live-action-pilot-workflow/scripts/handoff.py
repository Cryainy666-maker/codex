"""Inspect real reference images using the installed asset skill's decoder."""

import argparse
import importlib.util
import json
import os
from pathlib import Path
import sys


def probe_references(skills_root, images, for_upload):
    script = skills_root / 'drama-asset-workflow' / 'scripts' / 'media_check.py'
    spec = importlib.util.spec_from_file_location('pilot_asset_media_check', script)
    if not script.is_file() or spec is None or spec.loader is None:
        raise ValueError(f'找不到资产技能的图片检查工具，请核 --skills-root：{script}')
    decoder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(decoder)
    rows = []
    ids = set()
    for ref_id, purpose, filename in images:
        ref_id, purpose = ref_id.strip(), purpose.strip()
        if not ref_id or not purpose or ref_id in ids:
            raise ValueError(f'每项须有唯一编号和具体用途：{ref_id!r}')
        ids.add(ref_id)
        path = Path(filename).expanduser().resolve(strict=True)
        info = decoder.inspect_image(path)
        width, height = info['width'], info['height']
        if for_upload and not (2 * height <= 5 * width and 2 * width <= 5 * height):
            raise ValueError(f'{ref_id} 原图 {width}×{height}，超出剧梦九梦参考图比例 0.4–2.5')
        rows.append({'id': ref_id, 'purpose': purpose, 'file': str(path),
                     'sha256': info['subject_sha256'], 'width': width, 'height': height,
                     'format': info['format']})
    return {'status': 'images_decoded', 'checked_for_upload_ratio': for_upload, 'images': rows}


def main():
    parser = argparse.ArgumentParser(description='核对本段实际图片、用途、文件摘要与尺寸')
    parser.add_argument('--image', metavar=('编号', '具体用途', '实图路径'), nargs=3,
                        action='append', required=True)
    parser.add_argument('--for-upload', action='store_true', help='另外核九梦上传比例')
    codex_root = Path(os.environ.get('CODEX_HOME') or Path.home() / '.codex')
    parser.add_argument('--skills-root', type=Path, default=codex_root / 'skills')
    args = parser.parse_args()
    try:
        result = probe_references(args.skills_root, args.image, args.for_upload)
    except (OSError, ValueError) as error:
        print(json.dumps({'status': 'blocked', 'error': str(error)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
