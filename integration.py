"""Read-only test of the SDK adapter against an actual historical metagraph."""
from bittensor import Subtensor
from tempfile import TemporaryDirectory
from roundbook import RoundBook, checkpoint

if __name__=='__main__':
    with TemporaryDirectory() as tmp, Subtensor('archive') as chain:
        book=RoundBook(tmp+'/preview.db')
        for block in [9785084,9792284]:
            graph=chain.subnets.metagraph(1,block=block,commitments=False)
            if graph.block!=block or graph.netuid!=1:
                raise ValueError("Unexpected archive response")
            result=checkpoint(book,graph,'finney')
            print('Block',block, 'pending',len(result['pending']), 'retained',result['ready'])
            values={n.uid:n.incentive for n in graph.neurons}
            for task in book.lease(65536):
                if not book.finish(task['ticket'],values[task['uid']]):
                    raise ValueError('Unexpected stale job')
        print('Preview only',book.release('finney',1,int(graph.network_registered_at),block)['preview'])
