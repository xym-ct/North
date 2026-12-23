#!/bin/bash
cd "$(dirname "$0")" || exit 1
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
if ! python3 -c 'import sys,sqlite3; assert sys.version_info >= (3,9)' 2>/dev/null; then
  echo "需要 Python 3.9 或更新版本，请安装 https://www.python.org/downloads/macos/"
  read -r -p "回车退出"
  exit 1
fi
exec python3 -B north.py "$@"
