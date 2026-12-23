#!/bin/sh
set -eu
if [ "$#" -ne 1 ]; then
    echo '请停止新旧服务，然后运行 sh 迁入旧版数据.sh "/旧版 North 目录"' >&2
    exit 1
fi
script_dir=$(dirname "$0")
python3 -B "$script_dir/migrate.py" "$1"
exec sh "$script_dir/启动North.sh"
