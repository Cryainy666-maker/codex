#!/usr/bin/env bash
# 解释器发现 + 运行包装器（POSIX shell）
# 用法：
#   ./run.sh doctor
#   ./run.sh prompt_workflow.py check --project <p> --stage draft
# 约定：找不到 >=3.9 的解释器时输出 MISSING 并 exit 3；不写 __pycache__（-B）。
set -u
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ "$#" -eq 0 ]; then set -- doctor; fi

candidates=()
for exe in python3 python py; do
  if command -v "$exe" >/dev/null 2>&1; then candidates+=("$exe"); fi
done
for f in \
  "$HOME"/AppData/Roaming/uv/python/*/python.exe \
  "$HOME"/.local/share/uv/python/*/bin/python3 \
  /usr/bin/python3 /usr/local/bin/python3; do
  [ -x "$f" ] && candidates+=("$f")
done

for exe in "${candidates[@]}"; do
  if "$exe" -c 'import sys;sys.exit(0 if sys.version_info>=(3,9) else 1)' >/dev/null 2>&1; then
    if [ "$1" = "doctor" ]; then
      exec "$exe" -B -X utf8 "$here/doctor.py"
    fi
    script="$1"
    if [ ! -f "$here/$script" ]; then
      printf '{"status":"MISSING","detail":"script not found: %s"}\n' "$script"
      exit 2
    fi
    shift
    exec "$exe" -B -X utf8 "$here/$script" "$@"
  fi
done

printf '{"status":"MISSING","detail":"no python >=3.9 found; install uv or python 3.9+"}\n'
exit 3
