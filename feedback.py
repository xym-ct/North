"""Local issue drafts. Neither the training database row nor raw logs enter a report."""
from contextlib import closing
from datetime import datetime
from functools import lru_cache
import platform
import sqlite3
import subprocess


class Problem(Exception):
    pass


PAGES = ("编程练习", "英语口语", "训练打卡", "本地教练", "90 天计划", "学习复盘", "面试项目")
CONNECTIONS = ("未检测", "已连接，模型可用", "已连接，未安装所选模型", "检测失败")
REQUESTS = ("未请求", "等待响应", "成功", "已取消", "超时", "请求失败", "连接失败", "模型忙")
VERSION = "2.3.0"


@lru_cache(maxsize=1)
def environment():
    system, cpu = platform.system(), platform.machine()
    if system == "Darwin":
        system = "macOS " + platform.mac_ver()[0]
        try:
            cpu, size = subprocess.check_output(
                ["/usr/sbin/sysctl", "-n", "machdep.cpu.brand_string", "hw.memsize"],
                text=True, timeout=2).strip().splitlines()
            cpu += f" · {round(int(size) / 2**30)} GB"
        except (OSError, subprocess.SubprocessError, ValueError):
            pass
    return f"{system} · {cpu} · Python {platform.python_version()}"


def snapshot(obj, models):
    day = obj["day"]
    if type(day) is not int or not 1 <= day <= 90:
        raise Problem("训练天数无效。")
    # Accept only enumerated values, never arbitrary browser or exception text.
    fields = {"page": PAGES, "model": models, "connection": CONNECTIONS, "request": REQUESTS}
    if any(obj[k] not in choices for k, choices in fields.items()):
        raise Problem("诊断信息格式不正确。")
    location = (f"Day {day} · " if obj["page"] in PAGES[:4] else "") + obj["page"]
    return (f"North {VERSION} · {environment()}\n页面　{location}\n"
            f"模型　{obj['model']}\nOllama　{obj['connection']}\n本页最近的教练请求　{obj['request']}")


class Feedback:
    def __init__(self, path, models):
        self.path = path
        self.models = models
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS issues (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                rev INTEGER NOT NULL, created TEXT NOT NULL, description TEXT NOT NULL,
                diagnostic TEXT NOT NULL, exported INTEGER NOT NULL DEFAULT 0)""")

    def list(self):
        with closing(sqlite3.connect(self.path)) as db:
            db.row_factory = sqlite3.Row
            return {"items": [dict(row) for row in db.execute("SELECT * FROM issues ORDER BY id DESC")]}

    def change(self, obj, delete=False):
        ident, rev = obj["id"], obj["rev"]
        if type(ident) is not int or type(rev) is not int:
            raise Problem("问题编号无效。")
        with closing(sqlite3.connect(self.path)) as db, db:
            db.row_factory = sqlite3.Row
            if delete:
                cursor = db.execute("DELETE FROM issues WHERE id=? AND rev=?", (ident, rev))
            else:
                text = obj["description"]
                if not isinstance(text, str) or not text.strip() or len(text) > 4000:
                    raise Problem("请填写 1 到 4000 字的问题描述。")
                if ident == 0 and rev == 0:
                    cursor = db.execute("""INSERT INTO issues(rev,created,description,diagnostic)
                        VALUES(1,?,?,?)""", (datetime.now().astimezone().isoformat(timespec="seconds"),
                                            text, snapshot(obj["context"], self.models)))
                    ident = cursor.lastrowid
                else:
                    cursor = db.execute("""UPDATE issues SET rev=rev+1, description=?, exported=0
                        WHERE id=? AND rev=?""", (text, ident, rev))
            if not cursor.rowcount:
                raise Problem("问题已在其他窗口修改，请复制描述后刷新。")
            return {} if delete else dict(db.execute("SELECT * FROM issues WHERE id=?", (ident,)).fetchone())

    def export(self, obj):
        items = obj["items"]
        if not isinstance(items, list) or not items:
            raise Problem("请至少选择一个问题。")
        now = datetime.now().astimezone()
        lines = ["# North 问题报告", now.isoformat(timespec="seconds"), f"共 {len(items)} 条"]
        with closing(sqlite3.connect(self.path)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("BEGIN IMMEDIATE")
            seen = set()
            for item in items:
                ident, rev = item["id"], item["rev"]
                if type(ident) is not int or type(rev) is not int or ident in seen:
                    raise Problem("选择的问题无效。")
                seen.add(ident)
                row = db.execute("SELECT * FROM issues WHERE id=? AND rev=?", (ident, rev)).fetchone()
                if row is None:
                    raise Problem("问题已变更，请关闭窗口后重新选择。")
                # Indent the user's text so Markdown viewers treat links/HTML as literal text.
                lines.extend(["", f"## 问题 {ident} · {row['created']}", "", "### 问题描述", ""])
                lines.extend("    "+line for line in row["description"].splitlines())
                if obj.get("diagnostics") is True:
                    lines.extend(["", "### 记录时的环境", "", row["diagnostic"].replace("\n","  \n")])
                db.execute("UPDATE issues SET exported=1 WHERE id=?", (ident,))
            folder = self.path.parent / "exports"
            folder.mkdir(exist_ok=True)
            name = now.strftime("North-feedback-%Y%m%d-%H%M%S-%f.md")
            body = "\n".join(lines)+"\n"
            with (folder/name).open("x", encoding="utf8") as f:
                f.write(body)
        return dict(text=body, file="data/exports/"+name)
