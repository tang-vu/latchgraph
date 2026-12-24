# <img src="latchgraph.png" width="42" alt=""> Latchgraph

**Before a Bittensor validator publishes weights, check whether the miner you scored still owns that UID.**

A score can outlive a registration. Latchgraph binds every score to its original UID, hotkey and registration block. It compares that identity with a second metagraph and flags removed, reassigned and re-registered slots. Everything after capture runs offline. No wallet or write access.

[Open the live replay](https://tang-vu.github.io/latchgraph/) · [Watch the 49-second walkthrough](https://tang-vu.github.io/latchgraph/latchgraph.mp4)

Download index.html for offline use. Switch to the uniform stress test, select an orange slot and compare the hotkeys. The JSON export includes the decision and the per-UID diff.

## Run in under a minute

Python 3.11+ in the project directory. No dependencies for replay.

~~~sh
python3 latchgraph.py sn1.json --stress --json audit.local.json
python3 -m unittest -v
~~~

Open the generated index.html. Treat the report as data from the supplied snapshots. Never broadcast a vector directly from the report.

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
