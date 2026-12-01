# Handoff latency methodology

The benchmark asks how long a ready agent waits for another agent's message when the receiver subscribes to notifications or checks a shared filesystem on a fixed schedule. It runs on one Linux host with warm connections and deterministic handlers.

## Transports

| Transport | Sender | Receiver |
| --- | --- | --- |
| Agent Relay | The Agent Relay SDK submits a DM over HTTP to a local, self-hosted Relaycast engine backed by SQLite | The SDK receives a DM event over an authenticated agent WebSocket |
| Unix push stand-in | An asyncio client writes a framed message to a persistent Unix-domain socket | A small broker forwards the complete frame over a second persistent socket |
| File polling | The sender writes a new file, closes it, and atomically renames it within the same directory | A receiver opens its known inbox path at each scheduled tick and unlinks the consumed file |

The real Relay benchmark creates a fresh engine process, database, workspace, and 101 registered agents on the same machine. It uses the SDK's direct agent WebSocket transport, warms the sender/receiver pair for each message size, and primes adjacent pairs before the chain measurements. The engine uses its SQLite backend and a local-only rate-limit setting of 60,000 requests per minute before route multipliers. The engine process communicates with the client over loopback. The Unix test is a separate calibration for lightweight local process messaging and has two preconnected sockets with no persistence. The file and Unix runners use asyncio tasks on one Python event loop.

The payload sizes are exactly 100, 10,000, and 1,000,000 bytes before protocol envelopes. Agent Relay sends printable ASCII text through its normal DM route. File polling and Unix push send deterministic pseudo-random binary buffers. The receiver verifies size and a SHA-256 digest before recording receipt in every transport. Payloads and reference hashes are prepared outside the per-message timer. Relay includes the SDK's request encoding and the recipient's event decoding. Each Relay run uses a single SQLite workspace throughout. Later cells include the cost of writing to and indexing against a growing history. Agent Relay attachment upload and download are outside this experiment.

## Message timing

The sender starts its monotonic timer immediately before the transport write or SDK DM call. The receiver stops the timer after verifying the complete payload. File delivery therefore includes the staging write, rename, wait until a receiver tick, file read, and integrity check. Relay includes the real-time delivery path through the engine and the recipient's SDK event handler. Sender and receiver use the same process's monotonic clock. The Relay server has its own process and contributes no timestamps.

There are 200 measured messages per size and transport setting. The push runs serialize messages on already connected streams. For every file cell, 200 independent receiver mailboxes start on a common clock epoch with independently sampled phases uniformly distributed across the configured interval. Send times are sampled independently across four polling intervals. A receiver polls its own path until that message arrives. This avoids both lockstep launches and a sequence benchmark that always sends immediately after the last poll. If an event loop wakes late, the next tick stays on its original clock grid and elapsed ticks are skipped. The published seed is deterministic. Each size reuses the same pseudorandom phase and send-time fractions at a given interval to make the size comparison less sensitive to sampling variation.

## Sequential workflows

A chain of length N sends N messages. Stage i+1 sends only after stage i has verified its incoming message and completed a configured 5 ms timer wait representing a small handler step. The final stage also performs that wait. The chain has the same payload size on every hop. File chains have a distinct logical actor and independently sampled polling clock at each of the N receiving stages. They run for at least one interval before the first send, so the receiver clocks are already active. Relay uses N+1 distinct SDK agent identities per chain. The Unix calibration reuses its two persistent connections for successive logical handoffs.

- **Cumulative handoff latency** is the sum of the N measured send-to-handler latencies.
- **Full workflow time** is elapsed monotonic time from chain launch until the final stage finishes. It includes the per-stage waits, local loop scheduling, and any sender acknowledgement that finishes after the receiver records delivery.
- **Slowdown** is the file value divided by the push value for the same payload, percentile or chain metric, and chain length where relevant.

Each size, interval, and chain length has five complete trials. Every trial is internally sequential. The 135 independent file trials run concurrently on separate paths to finish in roughly ten minutes instead of hours. Each push runner executes its chains serially. Chain trial order and sample counts are visible in the raw CSVs. Percentiles use linear interpolation between ordered observations, and chain figures report arithmetic means. Separate raw chain and hop CSVs make it possible to recompute totals and inspect individual trials.

## Scope and reproducibility

- The experiment isolates communication with ready, scripted receivers. CLI startup, idle-turn handling, LLM inference, tool calls, human time, and cross-host network latency are outside the measurement.
- Local files use ordinary cached writes with atomic visibility after rename. The benchmark makes no file durability guarantee and omits `fsync`, filesystem notifications, shared network volumes, retry logic, and polling intervals below one second. Direct socket and filesystem paths have different delivery and durability properties.
- The results represent one host. Independent file trials overlap, and the standalone push measurement keeps one message in flight. In the recorded run, the Relay process and the late polling chains overlapped on the same host. Numbers characterize these lightly loaded transport paths and polling schedules. They cannot establish peak throughput, crash recovery, or cloud latency.
- Five trials give a useful mean for each chain setting and limited evidence on variability. With 200 standalone messages per cell, p99 is influenced by a few observations. Very small timing differences can reflect OS scheduling.
- A rerun uses the same workload, versions, sizes, and seed. Host scheduling and cache effects can change the measurements. See the [environment logs](results/) for the recorded runtime and host.

From the repository root, run `./latency/run.sh`. Use `--out PATH` to write to a separate directory. The runner installs the locked npm dependencies and pinned Python charting packages. See the [root README](../README.md) for prerequisites and result links.
