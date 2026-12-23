"""Stable entry point for a folder installation. Swap a pointer, never replace personal files."""
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import webbrowser
from contextlib import closing

ROOT = Path(__file__).resolve().parent


def write_state(path, state):
    tmp = path.with_suffix(".tmp")
    with tmp.open("w",encoding="utf-8") as f:
        json.dump(state, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def restart(port):
    os.execv(sys.executable, [sys.executable, "-B", str(ROOT/"north.py"), "--no-browser",
                              "--resume", str(port)])


def run():
    import fcntl
    os.umask(0o077)
    slots = ROOT / ".north"
    slots.mkdir(exist_ok=True)
    lock = (slots/"running.lock").open("a")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        sys.exit("这个目录已有 North 在运行，请使用原来的终端地址。")
    marker = slots/"active.json"
    state = json.loads(marker.read_text()) if marker.exists() else {}
    port = int(sys.argv[sys.argv.index("--resume")+1]) if "--resume" in sys.argv else 0
    active = state.get("slot")
    if active:
        if not re.fullmatch("[0-9a-f]{32}",active) or not (slots/active/"north.py").is_file():
            sys.exit("未找到已安装的版本。请检查 .north 目录。")
        sys.path.insert(0,str(slots/active))
    data = ROOT/"data"
    try:
        import north
        app = north.server(data, port)
        app.store.load()
        app.store.issues.list()
        app.install_root = ROOT
    except Exception:
        if not state.get("pending"):
            raise
        # Nothing from the candidate has served a browser yet.
        source = data/"backups"/state["backup"]
        with closing(sqlite3.connect(source.as_uri()+"?mode=ro",uri=True)) as old, \
                closing(sqlite3.connect(data/"north.sqlite3")) as db:
            old.backup(db)
        write_state(marker, {"slot":state.get("previous")})
        restart(port)
    if state.get("pending"):
        state["pending"] = False
        write_state(marker,state)
    with app:
        url = "http://"+app.host
        print("North "+north.VERSION+"  "+url+"   按 Control+C 退出",flush=True)
        if "--no-browser" not in sys.argv:
            webbrowser.open(url)
        try:
            app.serve_forever(poll_interval=.1)
        except KeyboardInterrupt:
            return
    if app.upgrade:
        write_state(marker,dict(app.upgrade, previous=active, pending=True))
        restart(app.server_port)
