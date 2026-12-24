"""Release-only self-update. The browser never supplies a URL, file path or archive."""
from contextlib import closing
import hashlib
import io
import http.client
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
import uuid
import zipfile

from feedback import Problem, VERSION

SOURCE = "https://api.github.com/repos/xym-ct/North/releases/latest"
LIMIT = 12 * 1024 * 1024
REQUIRED = {"north.py", "feedback.py", "updater.py", "launcher.py",
            "web/index.html", "web/style.css", "web/app.js", "web/coach.js",
            "vocabulary.py", "web/vocabulary.js", "progress_sync.py", "web/sync.js", "web/feedback.js", "web/update.js", "web/days.json"}


def version(value):
    if not isinstance(value, str) or not re.fullmatch(r"(?:0|[1-9][0-9]{0,4})(?:\.(?:0|[1-9][0-9]{0,4})){2}", value):
        raise Problem("无效的正式版本号。")
    return tuple(map(int, value.split(".")))


class GithubOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.startswith(("https://release-assets.githubusercontent.com/",
                                  "https://objects.githubusercontent.com/")):
            raise Problem("更新下载地址不在允许范围内。")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch(url, limit):
    req = urllib.request.Request(url, headers={"User-Agent":"North-Updater/"+VERSION,
                                               "Cache-Control":"no-cache"})
    try:
        with urllib.request.build_opener(GithubOnly()).open(req, timeout=25) as response:
            content = response.read(limit+1)
    except urllib.error.HTTPError as exc:
        if exc.code in (403, 429):
            raise Problem("GitHub 限制了访问频率，请稍后再试。") from exc
        raise Problem(f"GitHub 暂时无法提供更新（HTTP {exc.code}）。") from exc
    except (OSError, ValueError, http.client.HTTPException) as exc:
        raise Problem("无法安全连接 GitHub，请检查网络和 Python 证书。") from exc
    if len(content) > limit:
        raise Problem("更新文件超过大小限制。")
    return content


def latest():
    try:
        release = json.loads(fetch(SOURCE, 512*1024))
        if release["draft"] or release["prerelease"]:
            raise Problem("该版本不是正式版。")
        tag = release["tag_name"]
        if not tag.startswith("v"):
            raise Problem("无法识别版本标签。")
        number = tag[1:]
        newer = version(number) > version(VERSION)
        info = dict(current=VERSION, latest=number, available=newer,
                    notes=str(release.get("body") or "")[:1600])
        if not newer:
            return info
        name = f"North-{tag}.zip"
        url = f"https://github.com/xym-ct/North/releases/download/{tag}/{name}"
        asset = next(a for a in release["assets"] if a["name"] == name)
        digest = asset.get("digest") or ""
        if (asset["browser_download_url"] != url or asset["state"] != "uploaded"
                or not 0 < asset["size"] <= LIMIT or not re.fullmatch("sha256:[0-9a-f]{64}",digest)):
            raise Problem("更新包缺少有效的 GitHub 校验信息，已停止升级。")
        return dict(info, url=url, size=asset["size"], digest=digest[7:])
    except (KeyError, ValueError, TypeError, AttributeError, StopIteration) as exc:
        raise Problem("正式版信息或安装包不完整，请稍后再试。") from exc


def unpack(blob, info, dest):
    if len(blob) != info["size"] or hashlib.sha256(blob).hexdigest() != info["digest"]:
        raise Problem("更新包大小或 SHA-256 校验失败。")
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        files = set()
        total = 0
        for entry in archive.infolist():
            name = entry.filename
            parts = name.split("/")
            total += entry.file_size
            if (total > LIMIT * 3 or len(files) >= 256 or parts[0] != "North"
                    or len(parts)<2 or any(p in ("", ".", "..") or p.startswith(".") for p in parts)
                    or parts[1].casefold() == "data" or "\\" in name or ":" in name
                    or stat.S_IFMT(entry.external_attr >> 16) not in (0,stat.S_IFREG)):
                raise Problem("安装包包含不支持的路径或文件。")
            rel = "/".join(parts[1:])
            files.add(rel)
            target = dest / rel
            target.parent.mkdir(exist_ok=True, parents=True)
            with target.open("xb") as f:
                f.write(archive.read(entry))
        if not REQUIRED.issubset(files):
            raise Problem("安装包缺少运行文件。")


def backup(source, destination):
    with closing(sqlite3.connect(source)) as original, closing(sqlite3.connect(destination)) as copy:
        original.backup(copy)
        if copy.execute("PRAGMA quick_check").fetchone() != ("ok",):
            raise Problem("数据库备份检查未通过。")


def prepare(root, store, requested):
    info = latest()
    if not info["available"] or (info["latest"],info["digest"]) != (requested["latest"],requested["digest"]):
        raise Problem("发布版本已发生变化，请重新检查。")
    blob = fetch(info["url"], LIMIT)
    slots = root / ".north"
    slots.mkdir(exist_ok=True)
    ident = uuid.uuid4().hex
    with tempfile.TemporaryDirectory(dir=slots) as tmp:
        path = Path(tmp)
        code = path / "code"
        unpack(blob, info, code)
        backups = store.folder / "backups"
        backups.mkdir(exist_ok=True)
        snapshot = backups / ("before-"+info["latest"]+"-"+ident+".sqlite3")
        backup(store.path, snapshot)
        # Validate startup against a second copy; never run migrations on the recovery copy.
        probe = path / "probe"
        probe.mkdir()
        backup(snapshot, probe/"north.sqlite3")
        result = subprocess.run([sys.executable, "-B", "-E", "-s", "-c",
            "import north,sys; from pathlib import Path; "
            "assert north.VERSION==sys.argv[1] and len(north.DAYS)==90; "
            "s=north.server(Path(sys.argv[2])); s.store.load(); s.store.issues.list(); s.server_close()",
            info["latest"], str(probe)], cwd=code, timeout=20, capture_output=True)
        if result.returncode:
            raise Problem("新版启动自检失败，当前版本仍可使用。")
        code.rename(slots/ident)
    return dict(slot=ident, version=info["latest"], backup=snapshot.name)


def install(root, store, requested):
    try:
        return prepare(root, store, requested)
    except (OSError, sqlite3.Error, zipfile.BadZipFile, RuntimeError, subprocess.SubprocessError) as exc:
        raise Problem("无法下载、备份或验证新版，请检查磁盘空间和目录权限。") from exc
