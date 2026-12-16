# Stateful Event Stream Processing Engine

The application processes a continuous stream of weather observations and reports the highest and lowest temperatures observed at each station on request.

It maintains the information necessary to produce the current report without retaining historical observations. A separate reconciliation example demonstrates how to independently verify the reported results using the original input stream.

## Running the application

Run the following commands from the repository root using the project's Python 3.11 environment.

Run the automated tests, linting and type checks.

```bash
make test
```

Process the included walkthrough.

```bash
venv/bin/python -m interview < examples/walkthrough/input.jsonl
```

Independently reconcile the results.

```bash
venv/bin/python examples/walkthrough/reconcile.py
```

## Processing and data handling

The processor consumes messages lazily, in the order received. It maintains each active station's running high and low temperatures and the latest accepted observation timestamp across all stations.

A snapshot captures the station ranges at the time of the request. Each snapshot is independent of the live aggregation, so subsequent observations cannot change previously issued reports, and consumers can modify their copies without affecting subsequent results.

A reset acknowledges the latest accepted observation timestamp and clears the aggregation. The next accepted observation establishes a new reporting period.

### Interpreting the reporting timestamp

`asOf` represents the latest accepted observation timestamp across all stations since the beginning of the stream or the most recent reset.

Every accepted observation advances `asOf`, including observations that leave the reported temperature ranges unchanged. The timestamp does not establish when each station last reported or when its individual high and low temperatures occurred.

The processor assumes that observation timestamps increase strictly throughout the stream.

### Input handling

| Input | Behavior |
|---|---|
| Invalid required sample fields, including non-finite temperatures and Boolean values in numeric fields | Issue a warning and continue without changing station ranges or `asOf` |
| Repeated or unusual finite temperatures | Accept without imposing arbitrary temperature thresholds |
| Additional unused fields | Ignore |
| Control message with no active observations | Ignore without evaluating the command |
| Unknown message type | Raise an informative exception |
| Unknown control command with active observations | Raise an informative exception |
| Input rejected by Python's JSON decoder | Fail during decoding |

Python's default JSON decoder accepts certain nonstandard numeric literals, including `NaN` and `Infinity`. Temperature validation subsequently rejects these values.

Diagnostics are kept separate from standard output.

### Computational characteristics

With `S` active stations, retained aggregation state scales with the number of stations, independently of the number of observations received.

| Operation | Complexity |
|---|---|
| Process an observation | O(1) average |
| Construct a snapshot | O(S) |
| Clear the aggregation | O(S) |
| Retain aggregation state | O(S) |

Snapshot construction and serialization require additional temporary memory.

## Worked example and independent verification

The walkthrough contains an [input stream](examples/walkthrough/input.jsonl) of 18 synthetic messages and six [expected responses](examples/walkthrough/output.jsonl), comprising five snapshots and one reset acknowledgement.

Consider inputs 5–7.

| Input | Event | Foster range | Oak Street range | Reporting timestamp |
|---|---|---|---|---|
| 5 | Snapshot | 28–35°F | 42–42°F | Latest observation at input 4 |
| 6 | Foster reports 31°F | 28–35°F | 42–42°F | Advances by 60,000 ms |
| 7 | Snapshot | 28–35°F | 42–42°F | Latest observation at input 6 |

The two snapshots contain identical temperature ranges. A comparison limited to reported temperatures would therefore overlook an incorrect reporting timestamp.

The walkthrough also demonstrates consecutive snapshots, a reset, ignored controls while the aggregation is empty and the establishment of a new reporting period.

### Independent reconciliation

The [reconciliation example](examples/walkthrough/reconcile.py) uses Python's standard-library SQLite interface to calculate expected responses from the observations available at each control request, respecting reset boundaries.

It invokes the application and compares the resulting responses against this independent calculation. SQLite is used exclusively for verification.

| Verification | Result |
|---|---|
| Automated processor tests | 20/20 passed |
| Pylint | Passed |
| mypy | Passed |
| Independent SQLite reconciliation | 6/6 responses matched |
| Comparison with the included expected output | Byte-identical |

## Supplementary evaluation and design decisions

The following investigations were conducted during development against earlier implementations. The final application retains the aggregation logic evaluated in these investigations. The larger datasets and evaluation tools remain outside this repository, and the full evaluation was not repeated following the removal of optional recording.

### Historical data and reconciliation

The evaluation included 10,293 Chicago Park District observations from the summers of 2017 and 2025, obtained from the City of Chicago open data portal (dataset `k7hf-8y75`).

Preparation involved converting Celsius temperatures to Fahrenheit, interpreting source timestamps as Chicago local summer time and converting them to UTC milliseconds. Simultaneous observations received deterministic offsets of up to two milliseconds to satisfy the required ordering guarantee. These adjustments establish a simulation order and convey no additional precision in the source data. Snapshot and reset requests were introduced synthetically.

Across four evaluation datasets containing 90,272 input messages, all 6,629 responses agreed with the independent SQLite calculation. The included walkthrough demonstrates the same reconciliation methodology on a smaller dataset.

### Memory usage

With 100 active stations, traced live Python allocations before the first snapshot remained approximately 20 KB as the observation count increased from 10,000 to one million.

In a separate simulation with 10,000 active stations, releasing completed snapshot references and removing unused station-level timestamps reduced retained allocations between snapshots from approximately 4.07 MB to 1.54 MB.

These measurements describe live Python allocations at specific points during processing. They exclude any assessment of total process memory or peak consumption.

### Historical reconstruction

Incremental aggregation discards the sequence of observations underlying each reported result. Investigating a discrepancy may therefore require information beyond the snapshot itself.

I initially included optional recording of incoming messages and generated responses. Enabling recording reduced throughput by approximately 52–55% across three measured workloads. I removed this functionality after evaluating its processing cost and where responsibility for historical capture should reside.

In a system with multiple consumers, retaining the complete ordered input stream upstream, including control messages, could support reconstruction using the same processing logic and initial state. Replay alone cannot establish whether the original input was complete, whether a response was successfully emitted or whether it reached its intended consumer.

## Development and AI assistance

I defined the application architecture and data-handling policies, and directed the supplementary evaluation. I reviewed the findings and determined which design changes to retain.

OpenAI Codex implemented the application and automated tests under my direction and performed the supplementary data preparation, reconciliation and performance evaluations. Claude reviewed an earlier implementation and informed the final scope. AI assistance was also used to draft and review this documentation.
