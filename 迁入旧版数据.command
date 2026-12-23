#!/bin/bash
cd "$(dirname "$0")" || exit 1
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
echo "请先关闭新旧 North 服务，然后选择旧版程序文件夹（里面有 north.py 和 data）。"
old=$(/usr/bin/osascript -e 'POSIX path of (choose folder with prompt "请选择原来的 North 文件夹")') || exit 1
if python3 -B migrate.py "$old"; then
  exec python3 -B north.py
else
  read -r -p "迁入未完成，按回车退出。"
fi
