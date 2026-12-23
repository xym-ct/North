from contextlib import closing
import hashlib
from io import BytesIO
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from zipfile import ZipFile

import migrate
import north
import updater


def package(changes=None):
    stream = BytesIO()
    with ZipFile(stream, "w") as archive:
        files = {name:(north.ROOT/name).read_bytes() for name in updater.REQUIRED}
        files["feedback.py"] = files["feedback.py"].replace(north.VERSION.encode(),b"9.8.7")
        files.update(changes or {})
        for name,content in files.items():
            archive.writestr("North/"+name,content)
    return stream.getvalue()


def release(blob):
    return dict(draft=False,prerelease=False,tag_name="v9.8.7",assets=[dict(
        browser_download_url="https://github.com/xym-ct/North/releases/download/v9.8.7/North-v9.8.7.zip",
        state="uploaded",name="North-v9.8.7.zip",size=len(blob),
        digest="sha256:"+hashlib.sha256(blob).hexdigest())])


class UpdateTest(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.store = north.Store(self.root/"data")
        self.store.save(dict(data={"0":{"fail":"保留我"}}, rev=0))
        self.store.issues.change(dict(id=0,rev=0,description="保留草稿",context=dict(
            day=1,page="编程练习",model=north.MODELS[0],connection="未检测",request="未请求")))

    def install(self, blob, tamper=False):
        meta=json.dumps(release(blob)).encode()
        with patch("updater.fetch",side_effect=[meta,meta,blob+b"!" if tamper else blob]):
            return updater.install(self.root,self.store,updater.latest())

    def test_versions(self):
        self.assertGreater(updater.version("2.10.0"),updater.version("2.9.1"))
        for version in ("3.0.0-rc", "0.1", "3.1.0/../x"):
            with self.assertRaises(north.Problem):
                updater.version(version)
        with patch("updater.fetch",return_value=b'{"draft":false,"prerelease":false,"tag_name":"v1.0.0"}'):
            self.assertFalse(updater.latest()["available"])

    def test_unsafe_package(self):
        for blob,tamper in [(package(),True),(package({"../outside":"x"}),False),
                            (package({"data/north.sqlite3":"x"}),False),
                            (package({"north.py":"raise ValueError()"}),False)]:
            with self.assertRaises(north.Problem):
                self.install(blob,tamper)
        self.assertFalse((self.root/".north/active.json").exists())
        self.assertEqual(self.store.load()["rev"],1)

    def test_prepare(self):
        result=self.install(package())
        self.assertTrue((self.root/".north"/result["slot"]/"north.py").is_file())
        with closing(sqlite3.connect(self.root/"data/backups"/result["backup"])) as db:
            self.assertIn("保留我",db.execute("select body from progress").fetchone()[0])
            self.assertEqual(db.execute("select description from issues").fetchone()[0],"保留草稿")

    def test_migration(self):
        target=self.root/"new"
        target.mkdir()
        self.store.export(1)
        migrate.migrate(self.root,target)
        copied=north.Store(target/"data")
        self.assertEqual(copied.load(),self.store.load())
        self.assertEqual(copied.issues.list(),self.store.issues.list())
        self.assertEqual(len(list((target/"data/exports").glob("*.md"))),1)
        with self.assertRaises(ValueError):
            migrate.migrate(self.root,target)
