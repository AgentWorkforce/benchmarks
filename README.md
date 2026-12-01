# Agent Workforce benchmarks

**A 100-handoff workflow averaged 4.16 seconds with local Agent Relay and 256.2 seconds with 5-second file polling.** Polling took **62× as long** for 10 KB messages. The median single handoff was **9.6 ms** on Relay and **2.37 seconds** with 5-second polling.

| Transport, 10 KB | p50 (ms) | p95 (ms) | p99 (ms) | 100 handoffs, mean workflow (s) | Workflow vs. Relay |
| --- | ---: | ---: | ---: | ---: | ---: |
| Agent Relay | 9.6 | 18.5 | 20.7 | 4.16 | 1× |
| 1 s file polling | 511.4 | 940.8 | 974.9 | 49.95 | 12× |
| 5 s file polling | 2,368.9 | 4,621.5 | 4,907.5 | 256.16 | 62× |
| 10 s file polling | 5,389.7 | 9,662.2 | 9,938.0 | 515.29 | 124× |
| Unix push stand-in | 0.018 | 0.023 | 0.029 | 0.52 | 0.12× |

With 1 MB inline messages, the 100-handoff workflow averaged 44.2 seconds on Relay and 50.0 seconds with 1-second polling. The 1 MB single-message p99 was 2.50 seconds on Relay and 0.98 seconds with 1-second polling.

![Scatter plots with the p50, p95, and p99 handoff latency for each transport and payload size](latency/results/message-latency.png)

![Mean total workflow time by chain length for each transport and payload size, with time on a log scale](latency/results/workflow-time.png)

## What we measured

We timed delivery from the sender's write or SDK call until a ready receiver verified the full payload. The push path ran on the real Agent Relay SDK and a separate local Relaycast engine process. The file path used an atomic write and rename into a shared filesystem, and each receiver checked its inbox on an independently phased clock. A Unix-domain socket broker provides a lightweight push calibration.

The matrix covers 100 B, 10 KB, and 1 MB payloads and 1, 5, and 10 second polling intervals. Each standalone cell has 200 samples. Chains of 10, 50, and 100 sequential handoffs have five trials per cell. Workflow time includes the full chain and a configured 5 ms wait per receiving stage, including the final one. The raw CSVs preserve both the cumulative delivery time and the full workflow time.

[Methodology](latency/METHODOLOGY.md) · [Message summary CSV](latency/results/message-summary.csv) · [Chain summary CSV](latency/results/chain-summary.csv) · [Raw samples and environment logs](latency/results/)

## What the numbers cover

These measurements come from one Linux host with warm connections, scripted receivers, and a local SQLite Relaycast engine. They measure the communication cost that compounds across dependent handoffs. Cloud network and model latency, agent startup, retry behavior, and filesystem notifications are outside the experiment. Files used normal cached writes and atomic visibility after rename. A shared network mount, faster polling, or larger amounts of agent work can change the comparison. The p99 in each cell comes from 200 messages. Chain means come from five trials.

## Reproduce

Use Linux with Python 3.14.7, Node.js 22.23.2 and npm, GNU coreutils, Bash, and curl. The Relay run uses a temporary local SQLite database, so allow at least 8 GB of free disk space.

```sh
./latency/run.sh
```

The script installs pinned dependencies, runs the benchmark, and writes the samples, summaries, and charts to `latency/results/`. The longest polling workflows take around ten minutes. Pass `--out PATH` to keep your rerun in a separate directory. Use `--skip-relay` to run the file and Unix comparisons with Python only.

## Orchestration pilot

The orchestration suite runs the same five coordination scenarios against scripted controls and supports isolated candidate adapters. Its initial report covers 45 control runs. The live candidate rows are unmeasured. [Orchestration suite](orchestrators/README.md) · [Pilot report](orchestrators/results/REPORT.md)

Licensed under [Apache-2.0](LICENSE), consistent with Agent Relay and Relaycast.
