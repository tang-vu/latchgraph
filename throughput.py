"""Reproducible local write benchmark, no RPC, synthetic response order."""
from pathlib import Path
from roundbook import RoundBook
from tempfile import TemporaryDirectory
from statistics import median
from time import perf_counter_ns
import json, sys, sqlite3, platform

def measure(path, case, width):
    q = RoundBook(path,task='benchmark-v1')
    identity = ('finney',case['netuid'],0,case['start'])
    q.sync(*identity, case['before'])
    leases = q.lease(65536)
    scores = dict(case['scores'])
    batch = [(j['ticket'],scores.get(j['uid'],0)) for j in leases]
    started = perf_counter_ns()
    if width == 1:
        accepted=[q.finish(t,v) for t,v in batch]
    else:
        accepted=[]
        for pos in range(0,len(batch),width):
            accepted.extend(q.finish_many(batch[pos:pos+width]))
    elapsed = (perf_counter_ns()-started)/1e6
    if not all(accepted) or len(accepted)!=len(leases):
        raise RuntimeError('A result was dropped')
    # The timing excludes the independent reopen, release and equality check.
    result = RoundBook(path,task='benchmark-v1').release(*identity)
    return elapsed, result

def run(rounds=7):
    case=json.loads(Path(__file__).with_name('cases').joinpath('sn120.json').read_text())
    n=len(case['before'])
    sizes=[1,32,n]
    timings={k:[] for k in sizes}
    baseline=None
    with TemporaryDirectory(dir='.') as d:
        for r in range(rounds+1):
            for width in (sizes if r%2 else sizes[::-1]):
                ms, result = measure(Path(d)/f'bench-{r}-{width}.db',case,width)
                if baseline is None: baseline=result
                if result!=baseline: raise RuntimeError('release mismatch')
                if r: timings[width].append(round(ms,3))
    ms={k:median(v) for k,v in timings.items()}
    return dict(netuid=case['netuid'],height=case['start'],count=n,rounds=rounds,
        sqlite=sqlite3.sqlite_version,python=platform.python_version(),os=platform.system(),
        metric='milliseconds for local result writes only',measurements=timings,medians=ms,
        speedup=round(ms[1]/ms[n],2),identical_release=True)

if __name__=='__main__':
    print(json.dumps(run(),indent=2))
