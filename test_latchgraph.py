import unittest,random,json,tempfile
from pathlib import Path
from latchgraph import assess,quantize,render,main


class Guard(unittest.TestCase):
    def setUp(self):
        self.c=dict(netuid=1,start=30,end=40,before=[[2,"A",1],[7,"B",11]],after=[[2,"A",1],[7,"B",11]],scores=[[2,1],[7,3]])

    def test_retained(self):
        self.c['after'].reverse()
        self.assertEqual(assess(self.c)['status'],'CLEAR')
    def test_recycled(self):
        self.c['after'][1]=[7,'C',35]
        r=assess(self.c)
        self.assertAlmostEqual(r['exposed'],.75,places=4)
        self.assertEqual([x['retained'] for x in r['rows']],[65535,0])
    def test_reregistration(self):
        self.c['after'][0][2]=31
        self.assertEqual(assess(self.c)['stale'],[2])
    def test_swapped(self):
        self.c['after']=[[7,'A',34],[2,'B',35]]
        self.assertEqual(assess(self.c)['retained_units'],0)
    def test_removed(self):
        self.c['after'].pop()
        self.assertEqual(assess(self.c)['rows'][1]['reason'],'removed')
    def test_rounding(self):
        self.assertEqual(quantize({3:1,4:.5,7:.0000001}),{3:65535,4:32768})
    def test_no_positive(self):
        for v in [-1,float('nan'),0,float('inf'),True]:
            with self.assertRaises(ValueError): assess(dict(self.c,scores=[[2,v]]))
    def test_input(self):
        for overrides in [dict(start=50),dict(after=[[2,'B',50]]),dict(scores=[[19,2]]),
                          dict(scores=[[2,1],[2,2]]),dict(after=[[2,'A',1],[3,'A',2]])]:
            with self.assertRaises(ValueError): assess(dict(self.c,**overrides))
    def test_html(self):
        with tempfile.TemporaryDirectory() as d:
            dest=Path(d)/'report.html'
            render(dict(self.c,source='</script><script>oops'),dest)
            self.assertNotIn('</script><script>oops',dest.read_text())
    def test_replay(self):
        with tempfile.TemporaryDirectory() as d:
            base,stress=render(json.loads(Path('sn1.json').read_text()),Path(d)/'x',True)
            self.assertEqual((base['churn'],base['stale'],stress['exposed']),(10,[],10/256))
    def test_sdk_parity(self):
        try: from bittensor.intents.weights import normalize
        except ImportError: self.skipTest('Install the optional Bittensor SDK')
        rng=random.Random(8)
        for _ in range(150):
            w={i:rng.random()**8 for i in range(256)}
            u,v=normalize(list(w),list(w.values()))
            self.assertEqual(quantize(w),dict(zip(u,v)))


if __name__=='__main__':unittest.main()
