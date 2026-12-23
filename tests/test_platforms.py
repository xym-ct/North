"""Run the distributed launchers in a real directory on each supported OS."""
import http.client
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import north
from zipfile import ZipFile

from feedback import VERSION
from package_release import ROOT, build
from tests.test_updater import package, release


class PlatformTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name) / "North 中文 path"
        base.mkdir()
        archive = base / "build.zip"
        build(ROOT, archive)
        with ZipFile(archive) as z:
            self.assertNotIn("North/personal.json", z.namelist())
            self.assertFalse(any(n.startswith("North/data/") for n in z.namelist()))
            z.extractall(base)
        self.root = base / "North"
        self.env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
        self.log = base / "stdout.txt"

    def start(self):
        if os.name == "nt":
            cmd = ["cmd.exe","/d","/c","启动North.bat","--no-browser"]
        elif sys.platform == "darwin":
            cmd = ["bash","启动North.command","--no-browser"]
        else:
            cmd = ["sh","启动North.sh","--no-browser"]
        with self.log.open("wb") as out:
            proc = subprocess.Popen(cmd, cwd=self.root, env=self.env, stdin=subprocess.DEVNULL,
                                    stdout=out, stderr=subprocess.STDOUT)
        self.addCleanup(self.stop,proc)
        return self.wait_version(VERSION)

    def stop(self, proc):
        if proc.poll() is None:
            if os.name == "nt":
                subprocess.run(["taskkill","/PID",str(proc.pid),"/T","/F"], check=False)
            else:
                proc.terminate()
            proc.wait(timeout=10)

    def wait_version(self, version, occurrences=1):
        for _ in range(200):
            text = self.log.read_text(encoding="utf8",errors="replace")
            ports = re.findall(r"North "+re.escape(version)+r"  http://127\.0\.0\.1:(\d+)", text)
            if len(ports)>=occurrences:
                return int(ports[-1])
            time.sleep(.1)
        self.fail(text)

    def post(self, port, path, **args):
        conn = http.client.HTTPConnection("127.0.0.1",port,timeout=15)
        try:
            conn.request("POST","/"+path,json.dumps(args),{
                "Content-Type":"application/json", "Origin":f"http://127.0.0.1:{port}"})
            res = conn.getresponse()
            obj = json.loads(res.read())
            self.assertEqual(res.status,200,obj)
            return obj
        finally:
            conn.close()

    def test_no_reverse_dns_at_startup(self):
        with patch("socket.getfqdn", side_effect=AssertionError("unexpected host lookup")):
            with north.server(self.root/"data") as server:
                self.assertEqual(server.server_name, "127.0.0.1")
                self.assertTrue(server.server_port > 0)

    def test_launcher_and_lock(self):
        port = self.start()
        duplicate = subprocess.run([sys.executable,"-B","north.py","--no-browser"],
                                   cwd=self.root, env=self.env, capture_output=True,timeout=10)
        self.assertNotEqual(duplicate.returncode,0)
        self.assertIn(b"North",duplicate.stderr)
        self.assertEqual(self.post(port,"state")["version"],VERSION)
        self.post(port,"save",rev=0,data={"0":{"fail":"中文记录"}})
        result = self.post(port,"export",rev=1)
        self.assertIn("中文记录",(self.root/result["file"]).read_text(encoding="utf-8"))

    def upgrade(self, fail):
        changes = {}
        if fail:
            changes["north.py"] = (ROOT/"north.py").read_text(encoding="utf-8")+"""
if sys.argv[0] != "-c":
    raise RuntimeError("test rollback")
"""
        blob = package(changes)
        (self.root/"test-meta").write_text(json.dumps(release(blob)),encoding="utf8")
        (self.root/"test-zip").write_bytes(blob)
        with (self.root/"updater.py").open("a",encoding="utf8") as f:
            f.write('\ndef fetch(url, limit): return Path("test-meta" if url==SOURCE else "test-zip").read_bytes()\n')
        port = self.start()
        self.post(port,"save",rev=0,data={"0":{"fail":"保留"}})
        self.post(port,"issue/save",id=0,rev=0,description="问题",context={
            "day":1,"page":"编程练习","model":"qwen2.5-coder:7b","connection":"未检测","request":"未请求"})
        info = self.post(port,"updates/check")
        self.post(port,"updates/install",rev=1,latest=info["latest"],digest=info["digest"])
        expected = VERSION if fail else info["latest"]
        self.assertEqual(port,self.wait_version(expected,2 if fail else 1))
        state = self.post(port,"state")
        self.assertEqual(state["version"],expected)
        self.assertEqual(state["data"]["0"]["fail"],"保留")
        self.assertEqual(self.post(port,"issues")["items"][0]["description"],"问题")

    def test_upgrade(self):
        self.upgrade(False)

    def test_rollback(self):
        self.upgrade(True)
