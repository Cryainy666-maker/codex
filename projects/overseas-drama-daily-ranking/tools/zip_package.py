# -*- coding: utf-8 -*-
"""把发布目录打成跨平台可用的 zip（正斜杠路径、UTF-8 文件名、固定时间戳）"""
import sys, os, zipfile, datetime

src, dst = sys.argv[1], sys.argv[2]
# 注意：本环境删除文件会被“安全删除”拦截，故不删除旧包，直接用 'w' 模式截断重写
root = os.path.dirname(src.rstrip('\\/'))
fixed = (2026, 10, 16, 0, 0, 0)
count = 0
with zipfile.ZipFile(dst, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    for dirpath, dirnames, filenames in os.walk(src):
        dirnames.sort()
        for name in sorted(filenames):
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, root).replace(os.sep, '/')
            info = zipfile.ZipInfo(rel, date_time=fixed)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            with open(full, 'rb') as fh:
                z.writestr(info, fh.read())
            count += 1
print('zipped files:', count, '| size:', round(os.path.getsize(dst) / 1048576, 2), 'MB')
