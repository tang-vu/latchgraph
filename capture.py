"""Collect a read-only Bittensor metagraph pair. Never opens a wallet."""
import argparse
import json
from pathlib import Path
from bittensor import Subtensor


def extract(g):
    return [[n.uid,n.hotkey,n.block_at_registration] for n in g.neurons]


def capture(netuid, lookback=300, end=None, network='finney'):
    with Subtensor(network) as chain:
        def fetch(height):
            g=chain.subnets.metagraph(netuid,block=height,commitments=False)
            if not g or height is not None and g.block != height:
                raise ValueError(f"Could not read {netuid} at {height}")
            return g
        newer=fetch(end)
        older=fetch(newer.block-lookback)
        if older.network_registered_at != newer.network_registered_at:
            raise ValueError("Network was re-registered during capture")
        return dict(network=network,netuid=netuid,start=older.block,end=newer.block,
                    before=extract(older),after=extract(newer),
                    scores=[[n.uid,n.incentive] for n in older.neurons if n.incentive>0],
                    source='Historical replay • on-chain incentive used as a proxy score')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('netuid',type=int)
    p.add_argument('--lookback',type=int,default=300)
    p.add_argument('--end',type=int)
    p.add_argument('--network',choices=['test','finney','archive'],default='finney')
    p.add_argument('--out',default='round.local.json')
    a=p.parse_args()
    if a.lookback<1: p.error('lookback must be positive')
    case=capture(a.netuid,a.lookback,a.end,a.network)
    Path(a.out).write_text(json.dumps(case,separators=(',',':'))+'\n')
    print(case['netuid'],case['start'],case['end'],len(case['before']),len(case['scores']),
          'changed slots:',sum(x!=y for x,y in zip(case['before'],case['after'])))
