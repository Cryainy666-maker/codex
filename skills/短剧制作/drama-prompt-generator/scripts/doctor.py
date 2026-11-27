#!/usr/bin/env python3
"""环境自检：确认当前解释器能否运行本技能。只用标准库。

输出 JSON：
  {"status":"READY|UNSUPPORTED","python":..., "version":"3.12.15", "minimum":"3.9",
   "candidates":[...], "note":...}
退出码：0=READY，3=UNSUPPORTED。
解释器完全找不到时由 run.ps1 / run.sh 输出 {"status":"MISSING"} 并退出 3。
"""
import glob
import json
import os
import re
import shutil
import sys

MINIMUM = (3, 9)


def version_tuple(text):
    parts = []
    for chunk in str(text).split('.')[:3]:
        match = re.match(r'(\d+)', chunk)
        parts.append(int(match.group(1)) if match else 0)
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts)


def status_for(version, minimum=MINIMUM):
    return 'READY' if tuple(version) >= tuple(minimum) else 'UNSUPPORTED'


def discover():
    """返回可能可用的解释器路径（去重、保序），只做文件存在性检查，不执行。"""
    found = []
    if sys.executable:
        found.append(sys.executable)
    for name in ('python3', 'python', 'py'):
        path = shutil.which(name)
        if path:
            found.append(path)
    patterns = [
        os.path.expandvars(r'%APPDATA%\uv\python\cpython-*\python.exe'),
        os.path.expanduser('~/.local/share/uv/python/*/bin/python3'),
        os.path.expanduser('~/.pyenv/versions/*/bin/python3'),
        '/usr/bin/python3',
        '/usr/local/bin/python3',
    ]
    for pattern in patterns:
        for path in sorted(glob.glob(pattern)):
            found.append(path)
    seen, unique = set(), []
    for path in found:
        key = os.path.normcase(os.path.abspath(path))
        if key not in seen and os.path.exists(path):
            seen.add(key)
            unique.append(path)
    return unique


def main():
    current = '.'.join(str(x) for x in sys.version_info[:3])
    report = {
        'status': status_for(sys.version_info[:3]),
        'python': sys.executable,
        'version': current,
        'minimum': '%d.%d' % MINIMUM,
        'candidates': discover(),
        'note': ('ready: check/fingerprint/build/verify may run'
                 if status_for(sys.version_info[:3]) == 'READY'
                 else 'unsupported: do not claim any program check passed'),
    }
    print(json.dumps(report, ensure_ascii=False))
    return 0 if report['status'] == 'READY' else 3


if __name__ == '__main__':
    sys.exit(main())
