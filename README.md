# <img src="latchgraph.png" width="42" alt=""> Latchgraph

**Before a Bittensor validator publishes weights, check whether the miner you scored still owns that UID.**

A score can outlive a registration. Latchgraph binds every score to its original UID, hotkey and registration block. It compares that identity with a second metagraph and flags removed, reassigned and re-registered slots. Everything after capture runs offline. No wallet or write access.

[Open the live replay](https://tang-vu.github.io/latchgraph/) · [Watch the 49-second walkthrough](https://tang-vu.github.io/latchgraph/latchgraph.mp4?v=5be9cfb436) · [English captions](latchgraph.vtt)

**New in the live replay** · Start with SN1. UID 32 changed owners and held 8.43% of the quantized incentive proxy. Click **Replay late results** and inspect the retry queue. Switch to SN3 to see growth, SN64 for a clean control or the short stress case from the [original video](control.mp4). The JSON export includes the decision and per-UID diff.

### Try to fool the gate

Select **Open round** to check your own registrations and scores. Two identities share a snapshot. Ada kept her key but registered again at block 12. The gate holds the batch. Change 12 to 1 and check again. You can also load a capture.py file. The comparison runs locally, including in a downloaded copy. It cannot validate the origin or completeness of snapshots. The browser accepts up to 4,096 registrations per snapshot. Run `node --test test_compare.cjs` to compare every bundled UID with Python.

**Read the map** · Choose a column, rotate the map or use **Grid** and **Jump to UID**. Teal shows scored registrations, amber marks changed slots and red marks stale scores. Height emphasizes status. Use the inspector for exact units and expand either key to see it in full. **Preview guard** removes stale scores from the preview and rescales the remaining weights. It never publishes.

<details><summary>Demo frames · current interface</summary>

![Inspect the registration map](latchgraph-1.png)

![Measure the incentive proxy on UID 32](latchgraph-2.png)

![Inspect the worker replay after a restart](latchgraph-3.png)

![Compare the clean control on SN64](latchgraph-4.png)

</details>

## Run the worker gate

A final check can tell you to stop. The worker gate also tells you where to resume. Each local SQLite database represents one evaluation task, scoring version, subnet incarnation and network. Dispatch a ticket per registration. A response from a replaced worker, a duplicate completion or a delayed reply after a registration changes cannot credit the new occupant. Completed work on the same registration can survive a restart. No server, wallet or daemon.

~~~sh
python3 bench.py           # replay real registrations, simulated worker order
python3 replay.py          # rebuild the self-contained eight-subnet gallery
python3 -m unittest -v
# Optional read-only end-to-end check against the Finney archive
python3 -m pip install -r requirements.txt
python3 integration.py
~~~

**Observed replay**, blocks 9,785,084 → 9,792,284. All eight pairs are included in [cases](cases/). The harness dispatches all registrations, completes even UIDs first, reopens SQLite after the checkpoint and then delivers odd UID responses. Each job needs a result, including zero scores. Counts below are compared against a fresh evaluation of the entire current metagraph.

| SN | Current registrations | Reusable jobs | Queue again or add | Late replies rejected |
|---:|---:|---:|---:|---:|
|1|256|237|19|11|
|3|1310|1297|13|0|
|9|256|256|0|0|
|11|256|255|1|1|
|18|257|256|1|0|
|51|256|255|1|0|
|64|256|256|0|0|
|120|1000|976|24|11|
|**Total**|**3847**|**3788**|**59**|**23**|

This is a selected sample and a controlled workload. Reuse depends on an unchanged task and a policy that lets a score live that long. Rejected replies are a subset of invalidated jobs. The counts do not estimate network-wide prevalence or measured speedup. Only SN1 had a changed positive proxy score. To independently fetch one pair, run `python3 capture.py 1 --network archive --lookback 7200 --end 9792284 --out pair.local.json`.

### Embed in a validator

~~~python
from roundbook import RoundBook, checkpoint
book = RoundBook("task-17.db", task="prompt-17/model-v3/rubric-1")
checkpoint(book, graph_at_dispatch, "finney")
for job in book.lease(limit=32, ttl_blocks=50):
    dispatch(job)  # your queue receives uid, hotkey, birth and an opaque ticket
# In your trusted result handler
accepted = book.finish_many(completed_pairs)  # iterable of (ticket, score)
# Retire replaced leases before releasing any vector
state = checkpoint(book, graph_now, "finney")
if not state["pending"]:
    preview = book.release("finney", graph_now.netuid,
                           graph_now.network_registered_at, graph_now.block)
~~~

Named rounds reject a different task, a missing task or reuse of unbound legacy scores. Give each input and scoring version a unique task ID. A lease with a TTL expires at the first trusted sync at or beyond the deadline, even after a restart. Wall time does not advance it. A completion accepted before that sync stays complete if the registration survives. A TTL never replaces a final chain freshness check.

**Local write benchmark.** On the bundled SN120 input, storing 1,000 simulated replies took a median 4,953.767 ms one at a time, 171.608 ms in groups of 32 and 9.088 ms in a single transaction. These are seven trials per configuration after warmup on one Linux filesystem. All three modes produced identical releases after reopening. This measures SQLite result persistence only. Network, inference, waiting to fill a batch, dispatch and verification are excluded. Pick a bounded flush interval for your workers. See [raw results](measurements.json) or run `python3 throughput.py` on your own disk.

A batch contains up to 65,536 replies. Invalid input aborts all writes. Each valid ticket is accepted at most once. Expired or duplicate replies return False in place. Keep tickets in trusted worker infrastructure. Use abandon(ticket) on timeout or restart_workers() after stopping all workers. Feed complete canonical graphs in order. Sync rejects a changed subnet birth, changed network, rollback or conflicting snapshot at the same height. release() rejects partial rounds and zero vectors. CLEAR refers only to scored identities. The queue can still require new evaluations. Use new files for new tasks. This is a single-host coordinator with serialized SQLite writes and unencrypted local state. Do not copy a live database across machines. Check chain freshness again before using any score. See [integration.py](integration.py) for a runnable adapter without a wallet.

## Run in under a minute

Python 3.11+ in the project directory. No dependencies for replay.

~~~sh
python3 latchgraph.py sn1.json --stress --html short.local.html --json audit.local.json
python3 -m unittest -v
~~~

Open short.local.html. Treat the report as data from the supplied snapshots. Never broadcast a vector directly from the report.

| Finney SN1, blocks 9,790,913 → 9,791,093 | Changed registrations | Scored changes | Original u16 share at risk |
| --- | ---: | ---: | ---: |
| Recorded incentive as proxy scores | 10 / 256 | 0 | 0% |
| Uniform simulated scores on those same registrations | 10 / 256 | 10 | 3.90625% |

The second row is deliberately counterfactual. The first uses historical on-chain incentive as an example vector, not an actual validator's private scores. Neither measures lost TAO or realized emissions.

## Run on your own subnet

~~~sh
python3 -m pip install -r requirements.txt
python3 capture.py 1 --lookback 180 --out round.local.json
python3 latchgraph.py round.local.json --html my-report.html --json audit.local.json
~~~

Use --end 9791093 to request the recorded endpoint if your node retains that history. Capture uses Subtensor.subnets.metagraph with commitments disabled. Use --network archive for older blocks if supported. File inputs contain network, netuid, start and end blocks, before and after arrays of [uid, public hotkey, registration block], and scores as [uid, nonnegative score] pairs from the first snapshot. Use a separate case per subnet. Replace scores with the validator's pre-clip vector and source with an accurate label.

For CI the exit status is 0 for clear, 1 for a hold and 2 for invalid input. The optional stress comparison never changes the base exit status. A hold means rescore the flagged slots and recheck before submitting. An all-stale batch has zero retained units. No fallback votes go to new occupants.

## How it works

For each vector, multiply the ratio to its maximum by 65,535, round to the nearest integer with ties to even, then discard zero units. The optional SDK parity test compares 150 seeded cases with bittensor.intents.weights.normalize. Exposure uses the original vector as denominator. Quantization of the retained vector runs again, so unit counts can increase on unaffected rows. A stale positive score still triggers a hold if it rounds to zero.

The check is linear in the snapshot sizes apart from sorting the UID list. It does not simulate subnet-specific clipping, minimum weight rules, commit/reveal timing or Yuma Consensus. Supplied metagraphs are trusted. Key rotation between two reads can require manual review, and state can still change after capture.

## Submission

2026 Bittensor Global Hackathon · Developer Tools & Infrastructure · solo entry. Built during the event with AI-assisted coding and an AI-generated project icon. No pre-existing project.

Start with validators that batch asynchronous evaluations. Offer the local check as a free CI gate, then pilot alerting across multiple subnets with operators who want private history. Measure stale scores caught before emission, false holds and time to rescore. No service uploads validator scores.

MIT licensed.
