#!/usr/bin/env bash
# 一键打包干净的对外分发 ZIP（自动剔除 .DS_Store、__pycache__、.env、trade-data 等私人文件）
# 用法：./pack.sh [版本号，默认 v1.1]
set -euo pipefail
VER="${1:-v1.1}"
SRC="$(cd "$(dirname "$0")" && pwd)"
OUT_DIR="$(dirname "$SRC")"
OUT_ZIP="$OUT_DIR/trade-assistant-${VER}.zip"

python3 - "$SRC" "$OUT_ZIP" "$VER" <<'PY'
import os, sys, zipfile
from pathlib import Path

src = Path(sys.argv[1])
out_zip = Path(sys.argv[2])
ver = sys.argv[3]
root_name = f"trade-assistant-{ver}"

EXCLUDE_DIRS = {"__pycache__", ".git", ".venv", "venv", "trade-data", "node_modules"}
EXCLUDE_FILES = {".DS_Store", ".env", "Thumbs.db"}
EXCLUDE_SUFFIX = {".pyc", ".pyo", ".zip"}

count = 0
with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as z:
    for dirpath, dirnames, filenames in os.walk(src):
        dirnames[:] = [d for d in sorted(dirnames) if d not in EXCLUDE_DIRS]
        for fn in sorted(filenames):
            if fn in EXCLUDE_FILES or Path(fn).suffix.lower() in EXCLUDE_SUFFIX:
                continue
            full = Path(dirpath) / fn
            rel = full.relative_to(src)
            z.write(full, f"{root_name}/{rel.as_posix()}")
            count += 1

print(f"已打包 {count} 个文件 -> {out_zip} ({out_zip.stat().st_size // 1024} KB)")
PY
