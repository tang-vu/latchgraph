"""Deterministic two-worker race replay across captured Finney metagraphs."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
from roundbook import RoundBook
from latchgraph import assess


def exercise(case):
    check = assess(case)
    with TemporaryDirectory() as d:
        path=Path(d)/'round.db'
        gate=RoundBook(path)
        # A synthetic genesis sentinel is shared only within this paired capture.
        # capture.py already checks both real network registration heights agree.
        prefix=(case['network'],case['netuid'],0)
        gate.sync(*prefix,case['start'],case['before'])
        work=gate.lease(65536)
        values=dict(case['scores'])
        # Even UIDs finish first. Odd UIDs return after refresh and a restart.
        for t in work:
            if t['uid']%2==0:
                if not gate.finish(t["ticket"],values.get(t["uid"],0)): raise RuntimeError("unexpected lost lease")
        gate=RoundBook(path)
        gate.sync(*prefix,case['end'],case['after'])
        late=0
        for t in work:
            if t['uid']%2:
                late+=not gate.finish(t['ticket'],values.get(t['uid'],0))
        report=gate.status()
        expected=[r['uid'] for r in check['rows'] if r['reason'] not in ('stable','removed')]
        if report['pending']!=expected:
            raise ValueError("replay disagreed with independent two-snapshot check")
        return dict(sn=case['netuid'],before=len(work),after=report['total'],reuse=report['ready'],
                    evaluate=len(expected),late=late,stale=check['stale'],exposed=check['exposed'])


if __name__=='__main__':
    result=[exercise(json.loads(p.read_text())) for p in sorted(Path('cases').glob('sn*.json'))]
    print(*result,sep='\n')
    print({k:sum(r[k] for r in result) for k in ('before','after','reuse','evaluate','late')})
