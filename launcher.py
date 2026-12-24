"""Stable entry point. Keep the installation lock across upgrades on every OS."""
from contextlib import closing
import importlib
import json
import os
from pathlib import Path
import re
import sqlite3
import sys
import webbrowser

ROOT = Path(__file__).resolve().parent


def write_state(path, state):
    tmp = path.with_suffix(".tmp")
    with tmp.open("w",encoding="utf-8") as f:
        json.dump(state, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def acquire(lock):
    """The OS releases the lock on close, including after a process crash."""
    if os.name == "nt":
        import msvcrt
        if lock.tell() == 0:
            lock.write(b"0")
            lock.flush()
        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)


def run():
    os.umask(0o077)
    slots = ROOT / ".north"
    slots.mkdir(exist_ok=True)
    with (slots/"running.lock").open("a+b") as lock:
        try:
            acquire(lock)
        except PermissionError:
            sys.exit("目录已被锁定，请检查已有 North 窗口或目录权限。")
        except BlockingIOError:
            sys.exit("这个目录已有 North 在运行，请使用原来的终端地址。")
        serve(slots)


def load_app(directory, data, port):
    # Use a fresh set of application modules, without replacing the terminal
    # process or reinterpreting paths with non-ASCII characters and spaces.
    for name in ("north", "updater", "feedback", "progress_sync", "vocabulary"):
        sys.modules.pop(name, None)
    sys.path.insert(0, str(directory))
    try:
        importlib.invalidate_caches()
        import north
    finally:
        sys.path.pop(0)
    if north.ROOT != directory:
        raise RuntimeError("程序目录与所选版本不一致。")
    app = north.server(data, port)
    try:
        app.store.load()
        app.store.issues.list()
        app.install_root = ROOT
        return north.VERSION, app
    except Exception:
        app.server_close()
        raise


def serve(slots):
    marker = slots/"active.json"
    state = json.loads(marker.read_text(encoding="utf-8")) if marker.exists() else {}
    port = 0
    data = ROOT/"data"
    while True:
        active = state.get("slot")
        try:
            directory = ROOT
            if active:
                if not re.fullmatch("[0-9a-f]{32}",active) or not (slots/active/"north.py").is_file():
                    raise RuntimeError("未找到已安装的版本。请检查 .north 目录。")
                directory = slots/active
            version, app = load_app(directory, data, port)
        except Exception:
            if not state.get("pending"):
                raise
            source = data/"backups"/state["backup"]
            with closing(sqlite3.connect(source.as_uri()+"?mode=ro",uri=True)) as old, \
                    closing(sqlite3.connect(data/"north.sqlite3")) as db:
                old.backup(db)
            state = {"slot":state.get("previous")}
            write_state(marker,state)
            print("新版启动失败，已恢复升级前的数据和版本。", flush=True)
            continue
        with app:
            if state.get("pending"):
                state["pending"] = False
                write_state(marker,state)
            url = "http://"+app.host
            print("North "+version+"  "+url+"   按 Control+C 退出",flush=True)
            if not port and "--no-browser" not in sys.argv:
                webbrowser.open(url)
            port = app.server_port
            try:
                app.serve_forever(poll_interval=.1)
            except KeyboardInterrupt:
                return
        if not app.upgrade:
            return
        state = dict(app.upgrade, previous=active, pending=True)
        write_state(marker,state)
