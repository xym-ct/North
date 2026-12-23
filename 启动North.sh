#!/bin/sh
set -eu
cd "$(dirname "$0")"
if ! python3 -c 'import sqlite3, sys; sys.exit(sys.version_info < (3, 9))' 2>/dev/null; then
    echo '请先安装包含 SQLite 的 Python 3.9 或更新版本。' >&2
    exit 1
fi
exec python3 -B north.py "$@"
