import unittest, json
from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory
from pathlib import Path
from roundbook import RoundBook
from bench import exercise


class Race(unittest.TestCase):
    def setUp(self):
        d=TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path=Path(d.name)/'round.db'
        self.b=RoundBook(self.path)
        self.net=('finney',1,1)
        self.first=[[0,'aa',2],[1,'bb',4]]
        self.b.sync(*self.net,10,self.first)

    def test_completion_after_reassignment(self):
        x,y=self.b.lease(2)
        self.b.sync(*self.net,11,[[0,'cc',11],self.first[1]])
        self.assertFalse(self.b.finish(x['ticket'],100))
        self.assertTrue(self.b.finish(y['ticket'],9))
        self.assertEqual(self.b.status()['pending'],[0])
        with self.assertRaises(ValueError): self.b.release(*self.net,11)
        self.assertTrue(self.b.finish(self.b.lease()[0]['ticket'],9))
        self.assertEqual(self.b.release(*self.net,11)['preview'],{0:65535,1:65535})

    def test_same_key_new_birth(self):
        for t in self.b.lease(2): self.b.finish(t['ticket'],1)
        state=self.b.sync(*self.net,15,[self.first[0],[1,'bb',14]])
        self.assertEqual(state['pending'],[1])

    def test_restart(self):
        x,y=self.b.lease(2)
        self.b.finish(x['ticket'],5)
        gate=RoundBook(self.path)
        self.assertEqual(gate.restart_workers(),1)
        self.assertFalse(gate.finish(y['ticket'],50))
        self.assertEqual(gate.lease()[0]['uid'],1)
        self.assertEqual(gate.status()['ready'],1)

    def test_concurrent_dequeue(self):
        with ThreadPoolExecutor(8) as pool:
            results=list(pool.map(lambda _:self.b.lease(),range(20)))
        self.assertEqual(sorted(t['uid'] for tasks in results for t in tasks),[0,1])

    def test_duplicate_response(self):
        ticket=self.b.lease()[0]['ticket']
        with ThreadPoolExecutor(6) as pool:
            self.assertEqual(sum(pool.map(lambda _:self.b.finish(ticket,2),range(12))),1)

    def test_cancel_retry(self):
        ticket=self.b.lease()[0]['ticket']
        self.assertTrue(self.b.abandon(ticket))
        replacement=self.b.lease()[0]
        self.assertFalse(self.b.finish(ticket,0.5))
        self.assertTrue(self.b.finish(replacement['ticket'],1))

    def test_empty_checkpoint_and_forks(self):
        for args in [('test',1,1,12,self.first),('finney',1,2,12,self.first),
                     (*self.net,9,self.first),(*self.net,10,[self.first[0]]),(*self.net,14,[])]:
            with self.assertRaises(ValueError):self.b.sync(*args)
        self.b.sync(*self.net,10,self.first[::-1])
        self.assertEqual(self.b.status()['total'],2)

    def test_score_safety(self):
        ticket=self.b.lease()[0]['ticket']
        for bad in [-1,True,float('inf'),float('nan')]:
            with self.assertRaises(ValueError):self.b.finish(ticket,bad)
        self.assertTrue(self.b.finish(ticket,0))
        self.b.finish(self.b.lease()[0]['ticket'],0)
        with self.assertRaises(ValueError):self.b.release(*self.net,10)

    def test_removed_and_returned(self):
        x,y=self.b.lease(2)
        self.b.sync(*self.net,11,[self.first[0]])
        self.b.sync(*self.net,12,self.first)
        self.assertFalse(self.b.finish(y['ticket'],3))
        self.assertTrue(self.b.finish(x['ticket'],2))
        self.b.finish(self.b.lease()[0]['ticket'],4)
        with self.assertRaises(ValueError):self.b.release(*self.net,11)

    def test_recorded_race(self):
        stats=exercise(json.loads(Path('cases/sn1.json').read_text()))
        self.assertEqual((stats['reuse'],stats['evaluate'],stats['late'],stats['stale']),(237,19,11,[32]))
