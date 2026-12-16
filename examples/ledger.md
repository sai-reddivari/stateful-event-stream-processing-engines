# Reading the station ledger

Open [the interactive ledger](ledger.html) in a browser to step through the 18 inputs below. Use the arrow keys after selecting a row. The state panel reconstructs the station values after that input. The JSON responses come directly from the processor.

## Walkthrough

All observations are synthetic. Times are UTC on January 1, 2023. A sample updates state without emitting a response. Control inputs carry no timestamp.

| Input | Message | Observation | Output | What happened |
| ---: | --- | --- | ---: | --- |
| 1 | Snapshot | — | — | Ignored before the first sample |
| 2 | Foster | 35°F at 00:00 | — | Both extrema start at 35 |
| 3 | Oak Street | 42°F at 00:01 | — | Both extrema start at 42 |
| 4 | Foster | 28°F at 00:02 | — | Foster sets a new low |
| 5 | Snapshot | — | 1 | Foster 28–35, Oak Street 42–42 |
| 6 | Foster | 31°F at 00:03 | — | Only the stream time advances |
| 7 | Snapshot | — | 2 | Same values as output 1, later `asOf` |
| 8 | Oak Street | 42°F at 00:04 | — | Both occurrence times advance on a tie |
| 9 | 63rd Street | −1.5°F at 00:05 | — | Both extrema start at −1.5 |
| 10 | Oak Street | 46°F at 00:06 | — | Oak Street sets a new high |
| 11 | Snapshot | — | 3 | All three stations appear |
| 12 | Snapshot | — | 4 | Identical response to output 3 |
| 13 | Reset | — | 5 | Acknowledge 00:06 and clear all stations |
| 14 | Reset | — | — | Ignored after reset |
| 15 | Snapshot | — | — | Ignored because no new samples have arrived |
| 16 | Foster | 26°F at 00:07 | — | Both extrema restart at 26 |
| 17 | Foster | 29°F at 00:08 | — | Foster sets a new high |
| 18 | Snapshot | — | 6 | Only Foster appears, with a range of 26–29 |

## The recorded pair

[Input ledger](walkthrough/input-ledger.jsonl) · [Output ledger](walkthrough/output-ledger.jsonl) · [Joined CSV](walkthrough/ledger.csv)

These are the two ledgers from one run of the walkthrough with recording enabled. Match the same `runId` in both files, then find the output whose `inputSequence` equals the input's `sequence`. The output's own `sequence` counts responses only.

| Look up these inputs | Find these outputs | What to compare |
| --- | --- | --- |
| 5 and 7 | 1 and 2 | Foster's 31°F reading changes `asOf` without moving the high or low. |
| 11 and 12 | 3 and 4 | Two controls produce identical payloads with distinct response numbers. |
| 13, 14 and 15 | 5 only | The first reset succeeds. Both following controls find empty state. |
| 18 | 6 | Only the two Foster samples since reset contribute. |

### Replay the walkthrough

Run from the project root. The [input feed](walkthrough/input.jsonl) contains the original messages without the recording envelope. The six responses should match [the saved output](walkthrough/output.jsonl).

```sh
venv/bin/python -m interview < examples/walkthrough/input.jsonl
```

Add `--record` after `-m interview` for a new recording under `.weather-runs/`. Each recording gets a fresh run ID.

## Reproduce the larger simulation

From the project root, run the [generator](generate.py) using the project's Python 3.11 environment.

```sh
venv/bin/python -m examples.generate
```

This creates or replaces three local files under `examples/simulation/`. The directory is ignored by Git.

| File | Contents |
| --- | --- |
| `input.jsonl` | Deterministic input feed, one JSON message per line |
| `output.jsonl` | Responses from the current implementation of `process_events` |
| `ledger.csv` | One row per input with the corresponding response, if any |

The default seed (357) generates 25,000 inputs across 30 possible station names. Each draw has a 93% chance of a sample, 6% of a snapshot request and 1% of a reset request. The event index represents simulated milliseconds. These are synthetic observations.

The original run produced 23,320 samples, 1,439 snapshots, 223 reset acknowledgements and 18 ignored controls. Use `--count` and `--seed` to vary the feed. Regenerated responses reflect the code being run, so compare against the fixed walkthrough for an independent expected result.
