from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
import json

import north
import migrate


def tick(store):
    result = store.sync.exchange()
    if result.get('changed'):
        store.sync.apply(store.load()['rev'])
    return result


def edit(store, **changes):
    state = store.load()
    state['data'].update(changes)
    store.save(state)


class TestSync(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.share = self.root/'私人 同步'
        self.share.mkdir()
        self.a, self.b = [north.Store(self.root/name/'data') for name in ('a','b')]

    def connect(self):
        for store in (self.a, self.b):
            store.sync.configure(str(self.share))
            tick(store)

    def test_opt_in_scope_backup_and_migration(self):
        edit(self.a, **{'0':dict(code='SECRET', question='SECRET', coach=['SECRET'],
                                 test0=True, hints=1, guided=True, redo='检查返回值'),
                       'stage0':True,'month30':'阶段小结','model':'SECRET'})
        self.assertEqual(tick(self.a), {'path':''})
        self.assertFalse(list(self.share.iterdir()))
        self.connect()
        self.assertTrue(list((self.a.folder/'backups').glob('before-sync-*.sqlite3')))
        for f in self.share.iterdir():
            self.assertNotIn(b'SECRET',f.read_bytes())
        self.assertEqual(self.b.load()['data'], {'0':dict(test0=True,hints=1,guided=True,
            redo='检查返回值'),'stage0':True,'month30':'阶段小结'})
        other = self.root/'c'
        other.mkdir()
        migrate.migrate(self.a.folder.parent,other)
        copy = north.Store(other/'data')
        self.assertFalse(copy.sync.path)
        edit(copy,show2=True)
        copy.sync.configure(str(self.share))
        tick(copy)
        tick(self.b)
        self.assertTrue(self.b.load()['data']['show2'])

    def test_disconnect_restart_and_disable(self):
        self.connect()
        away = self.share.rename(self.root/'away')
        edit(self.a,stage0=True)
        with self.assertRaises(north.Problem):
            tick(self.a)
        self.a = north.Store(self.a.folder)
        away.rename(self.share)
        tick(self.a)
        tick(self.b)
        self.assertTrue(self.b.load()['data']['stage0'])
        self.a.sync.configure('')
        edit(self.a,stage0=False)
        tick(self.a)
        tick(self.b)
        self.assertTrue(self.b.load()['data']['stage0'])
        self.a.sync.configure(str(self.share))
        tick(self.a)
        tick(self.b)
        self.assertFalse(self.b.load()['data']['stage0'])

    def test_concurrent_attempts_and_notes(self):
        self.connect()
        for i, store in enumerate((self.a, self.b)):
            entry = dict(at=f'2026-01-0{i+1}T00:00:00.000Z', grade=['提示','独立'][i],
                         spoken='看词', seconds=12+i)
            edit(store, **{'0':{'history':[entry], 'test'+str(i):True,
                                'fail':['边界','超时'][i], 'code':str(i)}})
        for store in (self.a,self.b,self.a,self.b,self.a):
            tick(store)
        for i, store in enumerate((self.a,self.b)):
            row=store.load()['data']['0']
            self.assertTrue(row['test0'] and row['test1'])
            self.assertEqual(row['code'],str(i))
            self.assertEqual(len(row['history']),2)
            self.assertEqual((row['first'],row['last'],row['seconds']),('提示','独立',13))
            self.assertIn('边界',row['fail'])
            self.assertIn('超时',row['fail'])
        row['fail']='整理完毕'
        edit(self.b, **{'0':row})
        tick(self.b)
        tick(self.a)
        self.assertEqual(self.a.load()['data']['0']['fail'],'整理完毕')
        state=self.a.load()
        tick(self.a)
        self.assertEqual(self.a.load(),state)

    def test_bad_files_and_stale_page(self):
        for path in ['relative',str(self.a.folder),str(self.root/'missing')]:
            with self.assertRaises(north.Problem):
                self.a.sync.configure(path)
        self.connect()
        for i,key in enumerate(['0/last','0/code','0/history','0/test0']):
            actor=str(i)*32
            (self.share/f'north-progress-{actor}.json').write_text(json.dumps(
                dict(schema=1,seen={actor:1},fields={key:{actor:[1,'<script>']}})))
        edit(self.a,build1=True)
        tick(self.a)
        self.assertEqual(self.b.sync.exchange()['skipped'],4)
        edit(self.b,build2=True)
        with self.assertRaises(north.Problem):
            self.b.sync.apply(0)
        tick(self.b)
        self.assertEqual(self.b.load()['data'],dict(build1=True,build2=True))

    def test_out_of_order_delivery_between_distinct_folders(self):
        second = self.root/'second'
        second.mkdir()
        self.a.sync.configure(str(self.share))
        self.b.sync.configure(str(second))
        edit(self.a,stage0=True)
        tick(self.a)
        source = next(self.share.iterdir())
        dest = second/source.name
        stale = source.read_bytes()
        dest.write_bytes(stale)
        tick(self.b)
        edit(self.b,stage0=False)
        tick(self.b)
        reply = second/f'north-progress-{self.b.sync.actor}.json'
        (self.share/reply.name).write_bytes(reply.read_bytes())
        tick(self.a)
        self.assertFalse(self.a.load()['data']['stage0'])
        dest.write_bytes(stale)
        tick(self.b)
        self.assertFalse(self.b.load()['data']['stage0'])
        self.b.save(dict(rev=self.b.load()['rev'],data={}))
        tick(self.b)
        (self.share/reply.name).write_bytes(reply.read_bytes())
        tick(self.a)
        self.assertEqual(self.a.load()['data'],{})
