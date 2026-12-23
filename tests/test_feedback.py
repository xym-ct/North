from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import north
import feedback


class TestFeedback(TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.store = north.Store(self.folder)
        self.issues = self.store.issues
        self.context = dict(page="本地教练", day=3, model=north.MODELS[0],
                            connection="已连接，模型可用", request="超时", code="SECRET")
        self.store.save(dict(rev=0, data={"2":{"question":"SECRET","speech":"SECRET","code":"SECRET"}}))

    def create(self, text):
        return self.issues.change(dict(id=0, rev=0, description=text, context=self.context))

    def test_reopen_edit_export_delete(self):
        a, b = self.create("第一个问题"), self.create("第二个问题")
        reopened = north.Store(self.folder)
        self.assertEqual(reopened.issues.list()["items"],[b,a])
        self.assertNotIn("第一个问题",self.store.export(1)["text"])
        self.assertEqual(self.store.load()["rev"],1)
        single=self.issues.export(dict(items=[a],diagnostics=False))
        self.assertIn("第一个问题",single["text"])
        self.assertNotIn("第二个问题",single["text"])
        self.assertNotIn("本地教练",single["text"])
        self.assertEqual([i["exported"] for i in self.issues.list()["items"]],[0,1])
        updated=self.issues.change(dict(a,description="补充描述"))
        self.assertEqual(updated["exported"],0)
        self.assertEqual(updated["diagnostic"],a["diagnostic"])
        batch=self.issues.export(dict(items=[updated,b],diagnostics=True))
        for text in ("补充描述","第二个问题","Day 3","超时",north.MODELS[0]):
            self.assertIn(text,batch["text"])
        self.assertNotIn("SECRET",batch["text"])
        self.assertEqual((self.folder/"exports"/Path(batch["file"]).name).read_text(encoding="utf-8"),batch["text"])
        self.issues.change(b,delete=True)
        self.assertEqual(len(self.issues.list()["items"]),1)

    def test_stale_and_invalid(self):
        a, b = self.create("a"), self.create("b")
        self.issues.change(dict(b,description="modified"))
        for items in ([],[a,b],[a,a]):
            with self.assertRaises(north.Problem):
                self.issues.export(dict(items=items))
        self.assertFalse(any(x["exported"] for x in self.issues.list()["items"]))
        with self.assertRaises(north.Problem):
            self.issues.change(b,delete=True)
        for text in ("   ","a"*4001):
            with self.assertRaises(north.Problem):
                self.create(text)
        self.context["request"]="secret raw error"
        with self.assertRaises(north.Problem):
            self.create("a")

    def test_mac_spec(self):
        feedback.environment.cache_clear()
        self.addCleanup(feedback.environment.cache_clear)
        with patch("feedback.platform.system",return_value="Darwin"), \
                patch("feedback.platform.mac_ver",return_value=("26.0",None,None)), \
                patch("feedback.subprocess.check_output",return_value="Apple M5 Pro\n25769803776\n"):
            self.assertIn("Apple M5 Pro · 24 GB",self.create("测试")["diagnostic"])
