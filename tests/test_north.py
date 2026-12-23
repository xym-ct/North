import datetime
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import north


class TestNorth(unittest.TestCase):
    def setUp(self):
        space = tempfile.TemporaryDirectory()
        self.addCleanup(space.cleanup)
        self.store = north.Store(Path(space.name))

    def test_persistence_and_export(self):
        data={"0":{"last":"提示","first":"部分","spoken":"看词","seconds":45,"redo":"测边界",
                   "question":"隐私","code":"隐私","coach":[{"text":"隐私"}]}}
        self.store.save(dict(data=data,rev=0))
        self.assertEqual(north.Store(self.store.folder).load()["data"],data)
        out=self.store.export(1)
        self.assertEqual((self.store.folder/"exports"/Path(out["file"]).name).read_text(encoding="utf-8"),out["text"])
        self.assertIn("Day 2 ",out["text"])
        self.assertIn("测边界",out["text"])
        self.assertNotIn("隐私",out["text"])
        with self.assertRaises(north.Problem):
            self.store.save(dict(data={},rev=0))

    def test_plan(self):
        self.assertEqual(len(north.DAYS),90)
        self.assertIn("Day 1 ",self.store.export(0)["text"])
        data={str(i):{"last":"独立","spoken":"脱稿"} for i in range(90)}
        self.assertIn("结业复盘",north.summary(data,datetime.datetime.now()))
        data["29"]["last"]="部分"
        self.assertIn("Day 30 ",north.summary(data,datetime.datetime.now()))

    @patch("north.ollama")
    def test_local_contract(self,call):
        obj=dict(day=0,mode="hint",model=north.MODELS[0],code="attempt",question="what")
        call.side_effect=[dict(models=[dict(name=obj["model"])]),dict(message=dict(content="第一问？第二问？"))]
        self.assertEqual(north.coach(obj)["text"],"第一问？")
        payload=call.call_args.args[1]
        self.assertEqual(payload["keep_alive"],0)
        self.assertIn("attempt",payload["messages"][-1]["content"])
        self.assertIn("ONU",payload["messages"][-1]["content"])
        obj["model"]="unknown:cloud"
        with self.assertRaises(north.Problem):
            north.coach(obj)

    @patch("north.ollama")
    def test_code_filter(self,call):
        model=north.MODELS[1]
        call.side_effect=[dict(models=[dict(name=model)]),dict(message=dict(content="int main() {}"))]
        with self.assertRaises(north.Problem):
            north.coach(dict(day=1,mode="review",model=model,code="x",question=""))
