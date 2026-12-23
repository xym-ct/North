"""Exchange whitelisted progress snapshots via a user-managed private directory."""
from contextlib import closing
import json
import os
from pathlib import Path
import re
import sqlite3
import tempfile
import threading
import uuid

from feedback import Problem
from updater import backup

LIMIT = 8 * 1024 * 1024
DEVICE = re.compile('[0-9a-f]{32}')
FILE = re.compile(r'north-progress-([0-9a-f]{32})\.json')
GRADES = ('独立', '提示', '参考', '部分')
SPOKEN = ('', '照读', '看词', '脱稿', '追问')
DIVIDER = '\n\n—— 另一台设备的记录 ——\n\n'


def valid(key, value):
    if re.fullmatch('(stage|build|show)[012]', key):
        return type(value) is bool
    if re.fullmatch('month(30|60|90)', key):
        return isinstance(value, str)
    day, _, field = key.partition('/')
    if not re.fullmatch('[1-8]?[0-9]', day):
        return False
    if field in ('test0', 'test1', 'test2', 'guided'):
        return type(value) is bool
    if field in ('fail', 'redo'):
        return isinstance(value, str)
    if field in ('first', 'last'):
        return value in GRADES
    if field == 'spoken':
        return value in SPOKEN
    if field in ('seconds', 'hints'):
        return type(value) is int and 0 <= value <= (3 if field == 'hints' else 2**53-1)
    if field == 'history' and isinstance(value, list):
        return all(isinstance(h, dict) and set(h) <= {'grade','spoken','seconds','at','notes','redo'}
                   and h.get('grade') in GRADES and h.get('spoken', '') in SPOKEN
                   and valid(day+'/seconds', h.get('seconds', 0))
                   and all(isinstance(h.get(k, ''), str) for k in ('notes','redo'))
                   and re.fullmatch(r'[0-9T:.Z+-]{10,35}', h.get('at', '')) for h in value)
    return False


def project(data):
    fields = {}
    for key, value in data.items():
        if '/' not in key and valid(key, value):
            fields[key] = value
        elif key.isdecimal() and isinstance(value, dict):
            for name, item in value.items():
                path = key+'/'+name
                if valid(path, item):
                    fields[path] = item
    return fields


def empty():
    return dict(schema=1, seen={}, fields={})


def record(doc, actor, before, after):
    changed = {k for k in before.keys() | after.keys() if before.get(k) != after.get(k)}
    if changed:
        seq = doc['seen'][actor] = doc['seen'].get(actor, 0) + 1
        for key in changed:
            if key in after:
                doc['fields'][key] = {actor: [seq, after[key]]}
            else:
                doc['fields'].pop(key, None)


def validate(doc):
    seen = doc['seen']
    if doc['schema'] != 1 or len(seen) > 128 or any(
            not DEVICE.fullmatch(a) or type(v) is not int or not 0 < v < 2**53
            for a, v in seen.items()):
        raise ValueError
    for key, versions in doc['fields'].items():
        if not versions:
            raise ValueError
        for actor, pair in versions.items():
            seq, value = pair
            if type(seq) is not int or not 0 < seq <= seen[actor] or not valid(key, value):
                raise ValueError
    return dict(schema=1, seen=seen, fields=doc['fields'])


def merge(a, b):
    # A missing version is a deletion only if the peer has already observed it.
    result = empty()
    for src, peer in ((a,b), (b,a)):
        for actor, seq in src['seen'].items():
            result['seen'][actor] = max(seq, result['seen'].get(actor, 0))
        for key, versions in src['fields'].items():
            for actor, pair in versions.items():
                other = peer['fields'].get(key, {}).get(actor)
                if other and other[0] == pair[0] and other != pair:
                    raise ValueError
                if pair == other or pair[0] > peer['seen'].get(actor, 0):
                    result['fields'].setdefault(key, {})[actor] = pair
    return result


def materialize(data, doc):
    for key in project(data):
        root, _, name = key.partition('/')
        if name:
            del data[root][name]
        else:
            del data[root]
    conflicts = 0
    for key, versions in doc['fields'].items():
        values = [versions[a][1] for a in sorted(versions)]
        root, _, name = key.partition('/')
        target = data.setdefault(root, {}) if name else data
        if name == 'history':
            unique = {json.dumps(h, sort_keys=True): h for entries in values for h in entries}
            value = sorted(unique.values(), key=lambda h: (h['at'], json.dumps(h, sort_keys=True)))
        elif name in ('fail', 'redo') or not name and root.startswith('month'):
            notes = list(dict.fromkeys(filter(None, values)))
            conflicts += int(len(notes) > 1)
            value = DIVIDER.join(notes)
        else:
            value = max(values) if type(values[0]) in (bool, int) else values[-1]
        target[name or root] = value
    for day, row in data.items():
        if day.isdecimal() and isinstance(row, dict) and row.get('history'):
            entries = row['history']
            last = entries[-1]
            row.update(first=entries[0]['grade'], last=last['grade'],
                       spoken=last.get('spoken',''), seconds=last.get('seconds',0))
    return conflicts


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',',':')).encode()


def atomic(path, raw):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(raw)
            f.close()
            os.replace(tmp, path)
        finally:
            f.close()
            tmp.unlink(missing_ok=True)


class Replica:
    def __init__(self, store):
        self.store = store
        self.config = store.folder.parent/'.north'/'sync.json'
        self.lock = threading.Lock()
        self.pending = None
        self.path = self.actor = ''
        if self.config.is_file():
            try:
                cfg = json.loads(self.config.read_bytes())
                if (DEVICE.fullmatch(cfg['actor']) and isinstance(cfg['path'], str)
                        and (not cfg['path'] or Path(cfg['path']).is_absolute())):
                    self.actor, self.path = cfg['actor'], cfg['path']
            except (OSError, ValueError, KeyError, TypeError):
                pass
        if self.actor:
            with closing(sqlite3.connect(store.path)) as db:
                if not db.execute("SELECT 1 FROM sqlite_master WHERE name='replica'").fetchone():
                    self.actor = self.path = ''

    def configure(self, path):
        if not isinstance(path, str) or not path and not self.actor:
            raise Problem('请检查同步路径。')
        if not self.lock.acquire(False):
            raise Problem('正在同步，请稍后再试。')
        try:
            actor = self.actor or uuid.uuid4().hex
            if path:
                folder = Path(path)
                if not folder.is_absolute() or not folder.is_dir():
                    raise Problem('请输入已存在的同步文件夹的绝对路径。')
                folder = folder.resolve()
                if folder.is_relative_to(self.store.folder.parent.resolve()) or '.git' in folder.parts:
                    raise Problem('请选择 North 安装目录以外的私人文件夹。')
                path = str(folder)
                snapshots = self.store.folder/'backups'
                snapshots.mkdir(exist_ok=True)
                backup(self.store.path, snapshots/f'before-sync-{uuid.uuid4().hex}.sqlite3')
                with closing(sqlite3.connect(self.store.path)) as db, db:
                    db.execute('BEGIN IMMEDIATE')
                    db.execute('CREATE TABLE IF NOT EXISTS replica (id INTEGER PRIMARY KEY, body BLOB)')
                    row = db.execute('SELECT body FROM replica WHERE id=1').fetchone()
                    doc = json.loads(row[0]) if row else empty()
                    before = {}
                    materialize(before, doc)
                    record(doc, actor, project(before), project(json.loads(db.execute(
                        'SELECT body FROM progress WHERE id=1').fetchone()[0])))
                    db.execute('INSERT OR REPLACE INTO replica VALUES (1,?)', (encode(doc),))
            self.config.parent.mkdir(exist_ok=True)
            atomic(self.config, encode(dict(actor=actor, path=path)))
            self.actor, self.path, self.pending = actor, path, None
            return dict(path=path)
        finally:
            self.lock.release()

    def saved(self, db, old, data):
        if self.actor:
            doc = self.read(db)
            record(doc, self.actor, project(old), project(data))
            db.execute('UPDATE replica SET body=? WHERE id=1', (encode(doc),))

    @staticmethod
    def read(db):
        return json.loads(db.execute('SELECT body FROM replica WHERE id=1').fetchone()[0])

    def exchange(self):
        # No write transaction while the filesystem/provider may be stalled.
        if not self.lock.acquire(False):
            raise Problem('正在同步，请稍后再试。')
        try:
            if not self.path:
                return dict(path='')
            folder = Path(self.path)
            with closing(sqlite3.connect(self.store.path)) as db:
                local = self.read(db)
                raw = encode(local)
            if len(raw) > LIMIT:
                raise Problem('进度文件超过 8 MB，已暂停同步。')
            own = folder/f'north-progress-{self.actor}.json'
            if own.is_symlink() or not own.exists() or own.stat().st_size != len(raw) or own.read_bytes() != raw:
                atomic(own, raw)
            remote, peers, skipped = empty(), 0, 0
            for file in folder.iterdir():
                if file == own or not FILE.fullmatch(file.name):
                    continue
                try:
                    if file.is_symlink() or not file.is_file() or peers >= 64:
                        raise ValueError
                    with file.open('rb') as stream:
                        chunk = stream.read(LIMIT+1)
                    if len(chunk) > LIMIT:
                        raise ValueError
                    candidate = merge(remote, validate(json.loads(chunk)))
                    if len(encode(candidate)) > LIMIT:
                        raise ValueError
                    remote = validate(candidate)
                    peers += 1
                except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
                    skipped += 1
            self.pending = remote
            return dict(path=self.path, peers=peers, skipped=skipped, changed=merge(local, remote) != local)
        except OSError:
            raise Problem('同步目录不可用，本机照常保存，将自动重试。')
        finally:
            self.lock.release()

    def apply(self, rev):
        remote = self.pending
        if not self.path or remote is None:
            return {}
        with closing(sqlite3.connect(self.store.path)) as db, db:
            db.execute('BEGIN IMMEDIATE')
            current, body = db.execute('SELECT rev,body FROM progress WHERE id=1').fetchone()
            if current != rev:
                raise Problem('另一个窗口已更新进度，请备份后刷新。')
            local = self.read(db)
            doc = validate(merge(local, remote))
            if doc == local:
                return {}
            data = json.loads(body)
            conflicts = materialize(data, doc)
            raw = encode(doc)
            if max(len(raw), len(encode(data))) > LIMIT - 1024:
                raise Problem('合并后超过容量限制，已保留本机记录。')
            db.execute('UPDATE replica SET body=? WHERE id=1', (raw,))
            if data == json.loads(body):
                return {}
            db.execute('UPDATE progress SET rev=rev+1,body=? WHERE id=1', (encode(data).decode(),))
            return dict(data=data, rev=rev+1, conflicts=conflicts)
