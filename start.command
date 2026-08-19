#!/bin/sh
set -eu
SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
cd "$SCRIPT_DIR"

if command -v python3 >/dev/null 2>&1; then
  exec python3 offline_server.py
fi
if command -v python >/dev/null 2>&1; then
  exec python offline_server.py
fi

echo "未找到 Python 3。请安装 Python 3.9 或更高版本后重试。"
printf "按回车键退出……"
read answer
exit 1
