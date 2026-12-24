"""Offline preflight for validator score batches. Never submits an extrinsic."""
import argparse
import json
from math import isfinite
from pathlib import Path
import sys


def integer(v, upper=2**63-1):
    if type(v) is not int or not 0 <= v <= upper:
        raise ValueError('Expected a non-negative integer in range')
    return v


def snapshot(rows, block):
    table, keys = {}, set()
    if not isinstance(rows, list) or not rows:
        raise ValueError('Empty metagraph')
    for uid, hotkey, birth in rows:
        integer(uid, 65535)
        integer(birth,block)
        if not isinstance(hotkey,str) or not hotkey.strip():
            raise ValueError('Missing hotkey')
        if uid in table or hotkey in keys:
            raise ValueError('Duplicate identity in snapshot')
        table[uid]=(hotkey,birth)
        keys.add(hotkey)
    return table


def quantize(weights):
    """Match SDK normalize() only. Does not implement subnet-specific clipping."""
    top=max(weights.values(),default=0)
    return {u:q for u,w in weights.items() if top and (q:=round(w/top*65535))}


def assess(case):
    integer(case['netuid'],65535)
    start,end=integer(case['start']),integer(case['end'])
    if end<=start: raise ValueError('Expected ordered, distinct block numbers')
    pre=snapshot(case['before'],start)
    post=snapshot(case['after'],end)
    scores={}
    for uid,value in case['scores']:
        integer(uid,65535)
        if uid not in pre or uid in scores: raise ValueError('Unknown or duplicate scored UID')
        if type(value) not in (float,int) or not isfinite(value) or value<0:
            raise ValueError('Invalid score')
        scores[uid]=value
    raw=quantize(scores)
    if not raw: raise ValueError('No positive scores')
    kept={}
    rows=[]
    for uid in sorted(pre.keys() | post.keys()):
        a,b=pre.get(uid),post.get(uid)
        if a is None: reason='new'
        elif b is None: reason='removed'
        elif a[0]!=b[0]: reason='reassigned'
        elif a[1]!=b[1]: reason='re-registered'
        else:
            reason='stable'
            if uid in scores: kept[uid]=scores[uid]
        rows.append(dict(uid=uid,before=a,after=b,reason=reason,score=scores.get(uid,0),
                         units=raw.get(uid,0),at_risk=uid not in kept and scores.get(uid,0)>0))
    clean=quantize(kept)
    dropped=[r for r in rows if r['at_risk']]
    for r in rows: r['retained']=clean.get(r['uid'],0)
    return dict(netuid=case['netuid'],start=start,end=end,source=case.get('source','User input'),
                network=case.get('network','unspecified'),status='HOLD' if dropped else 'CLEAR',
                stale=[r['uid'] for r in dropped],churn=sum(r['reason']!='stable' for r in rows),
                exposed=sum(r['units'] for r in dropped)/sum(raw.values()),raw_units=sum(raw.values()),
                retained_units=sum(clean.values()),rows=rows)


def render(case,out,stress=False):
    views=[assess(case)]
    if stress:
        # A transparent control. Keep historical identities and vary just the score policy.
        views.append(assess(dict(case,scores=[[u,1] for u,k,r in case['before']],
                                 source="Stress test • uniform simulated scores, same snapshots")))
    template=Path(__file__).with_name('report.html').read_text()
    payload=json.dumps(views,ensure_ascii=True,separators=(',',':')).replace('<','\\u003c')
    Path(out).write_text(template.replace('/* ENGINE */',Path(__file__).with_name('assess.js').read_text()).replace('/* REPORT */null',payload))
    return views


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('round',nargs='?',default='sn1.json',help='metagraph pair and bound scores')
    p.add_argument('--html',default='report.local.html')
    p.add_argument('--json',dest='result')
    p.add_argument('--stress',action='store_true',help='add a uniform-score counterfactual')
    args=p.parse_args(argv)
    try:
        case=json.loads(Path(args.round).read_text())
        reports=render(case,args.html,args.stress)
        if args.result: Path(args.result).write_text(json.dumps(reports[0],indent=2)+'\n')
    except (ValueError,TypeError,KeyError,OverflowError,OSError) as err:
        print(f'Invalid input: {err}',file=sys.stderr)
        return 2
    for r in reports:
        print(f"{r['status']} · SN{r['netuid']} · {r['churn']} changes · {len(r['stale'])} stale scores · {r['exposed']:.3%} of raw u16 mass · {r['source']}")
    return int(reports[0]['status']=='HOLD')


if __name__=='__main__': sys.exit(main())
