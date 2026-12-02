"""Windows episode filename renamer; preview by default, no media processing."""
import argparse
from collections import defaultdict
from datetime import datetime
import json
import os
from pathlib import Path
import re
import stat
import uuid

VIDEO_EXTENSIONS = {'.mp4', '.mov', '.mkv', '.m4v', '.webm', '.avi', '.ts'}
DEFAULT_LOG_DIR = Path.home() / '.local' / 'state' / 'episode-file-renamer'


def fingerprint(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 1024:
        raise ValueError(f'不是普通文件，跳过链接/目录：{path.name}')
    return [info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns]


def episode(stem, prefix):
    for pattern in [rf'{re.escape(prefix)}-(\d+)(?:-[A-Za-z0-9]+)*', r'\d+-(\d+)', r'(\d+)', r'(?:EP|E)(\d+)',
                    r'第(\d+)集', r'.+_(\d+)_j_[^_]+']:
        match = re.fullmatch(pattern, stem, flags=re.IGNORECASE)
        if match:
            number = int(match[1])
            if number > 0:
                return number
    return None


def exists(path):
    return os.path.lexists(path)


def make_plan(folder, prefix, mapping=None):
    folder = Path(folder).resolve(strict=True)
    if not folder.is_dir() or not re.fullmatch(r'[0-9]+', prefix):
        raise ValueError('需要实际文件夹和纯数字编号')
    mapping = {} if mapping is None else mapping
    if not isinstance(mapping, dict) or any(not isinstance(k, str) or not isinstance(v, str)
                                            for k, v in mapping.items()):
        raise ValueError('映射必须是原文件名到目标文件名的JSON对象')
    entries = {p.name: p for p in folder.iterdir()}
    if set(mapping) - set(entries):
        raise ValueError('映射中的源文件不存在：' + ', '.join(sorted(set(mapping) - set(entries))))
    rows, skipped, groups, targets = [], [], defaultdict(list), set()
    for name, source in sorted(entries.items()):
        if name not in mapping and (source.is_dir() or source.suffix.lower() not in VIDEO_EXTENSIONS):
            skipped.append(name)
            continue
        stamp = fingerprint(source)
        number = episode(source.stem, prefix)
        if number is not None:
            groups[number].append(name)
        if name in mapping:
            target_name = mapping[name]
        elif re.fullmatch(rf'{re.escape(prefix)}-\d+(?:-[A-Za-z0-9]+)*', source.stem):
            target_name = name
        elif number is not None:
            target_name = f'{prefix}-{number}{source.suffix}'
        else:
            raise ValueError(f'无法确定集数，请按用户说明提供映射：{name}')
        if (not target_name or target_name != Path(target_name).name
                or re.search(r'[<>:"/\\|?*\x00-\x1f]', target_name)
                or target_name.endswith((' ', '.'))
                or not target_name.startswith(prefix + '-')
                or Path(target_name).suffix != source.suffix
                or target_name == prefix + '-' + source.suffix):
            raise ValueError(f'目标名称须为当前编号开头的单一文件名，保留原扩展名：{target_name}')
        target = folder / target_name
        unchanged = name.casefold() == target_name.casefold()
        if target_name.casefold() in targets:
            raise ValueError(f'目标重名，未改动任何文件：{target_name}')
        targets.add(target_name.casefold())
        if not unchanged and exists(target):
            raise ValueError(f'目标已存在，未改动任何文件：{target_name}')
        rows.append({'source': str(source), 'target': str(target), 'episode': number,
                     'fingerprint': stamp, 'unchanged': unchanged})
    for number, names in groups.items():
        all_unchanged = all(r['unchanged'] for r in rows if Path(r['source']).name in names)
        if len(names) > 1 and not all_unchanged and not all(name in mapping for name in names):
            raise ValueError(f'重复第{number}集，按用户说明逐个提供映射：' + ', '.join(names))
    rows.sort(key=lambda r: (r['episode'] is None, r['episode'] or 0, r['source']))
    return {'folder': str(folder), 'prefix': prefix, 'files': rows, 'skipped': skipped}


def rename_exclusive(source, target):
    if os.name != 'nt':
        raise OSError('本脚本的无覆盖改名只支持Windows')
    if exists(target):
        raise FileExistsError(str(target))
    os.rename(source, target)  # Windows rename refuses an existing destination, including races.


def apply_plan(plan, log_dir=DEFAULT_LOG_DIR):
    changes = [r for r in plan['files'] if not r['unchanged']]
    if not changes:
        return {'status': 'NO_CHANGES', 'renamed': 0, 'plan': plan}
    for row in plan['files']:
        if fingerprint(Path(row['source'])) != row['fingerprint']:
            raise ValueError('源文件已变化，需重新预览：' + row['source'])
        if not row['unchanged'] and exists(row['target']):
            raise FileExistsError(row['target'])
    log_dir = Path(log_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    log = log_dir / (datetime.now().strftime('%Y%m%d-%H%M%S-') + uuid.uuid4().hex[:8] + '.json')
    report = {'status': 'PLANNED', 'plan': plan, 'completed': [], 'rollback_errors': []}

    def save():
        log.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')

    save()
    try:
        for row in changes:
            if fingerprint(Path(row['source'])) != row['fingerprint']:
                raise ValueError('源文件已变化：' + row['source'])
            rename_exclusive(row['source'], row['target'])
            report['completed'].append(row)
            save()
        for row in changes:
            if exists(row['source']) or fingerprint(Path(row['target'])) != row['fingerprint']:
                raise ValueError('改名后验证失败：' + row['target'])
        report['status'] = 'VERIFIED'
        report['renamed'] = len(changes)
        save()
    except Exception as exc:
        report['error'] = str(exc)
        for row in reversed(report['completed']):
            try:
                if fingerprint(Path(row['target'])) != row['fingerprint']:
                    raise ValueError('目标已被外部改动，不自动撤回')
                rename_exclusive(row['target'], row['source'])
            except Exception as rollback_error:
                report['rollback_errors'].append({'file': row['target'], 'error': str(rollback_error)})
        report['status'] = 'PARTIAL_ERROR' if report['rollback_errors'] else 'ROLLED_BACK'
        save()
        raise RuntimeError(f'{report["status"]}；详情：{log}；{exc}') from exc
    return {'status': report['status'], 'renamed': len(changes), 'log': str(log), 'plan': plan}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder')
    parser.add_argument('prefix', help='本批用户给定的纯数字编号')
    parser.add_argument('--apply', action='store_true', help='实际改名；不加时仅预览')
    parser.add_argument('--mapping', type=Path, help='用户指定的原文件名到完整目标名JSON映射')
    parser.add_argument('--log-dir', type=Path, default=DEFAULT_LOG_DIR)
    args = parser.parse_args()
    try:
        mapping = json.loads(args.mapping.read_text(encoding='utf-8-sig')) if args.mapping else None
        plan = make_plan(args.folder, args.prefix, mapping)
        result = apply_plan(plan, args.log_dir) if args.apply else {'status': 'PREVIEW', 'plan': plan}
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (OSError, ValueError, RuntimeError) as exc:
        print(json.dumps({'status': 'ERROR', 'error': str(exc)}, ensure_ascii=False))
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
