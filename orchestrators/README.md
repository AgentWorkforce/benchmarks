# Orchestrator benchmark

Compare coordination policies on the same five multi-step work graphs with sandboxed mock workers. See the [methodology](METHODOLOGY.md), [rubric](RUBRIC.md), and [initial results](results/REPORT.md).

## Reproduce the controls

Run from this directory with Bash and Python 3.10 or later. The harness and scorer use the Python standard library.

```sh
./run-controls.sh .bench-work/controls-01
python3 score.py results/evidence.jsonl.gz --out .bench-work/recomputed
```

The first command runs three trials per policy on the four core metrics and writes per-run JSONL evidence, a CSV, a table and an SVG chart. Use a new output directory for each acquisition. The second scores the archived evidence again. Scores from deterministic controls are repeatable. Wall times vary with local process startup and CPU load.

Run the drop-off and retention controls with their dedicated fixtures and scorer.

```sh
./run-controls.sh --modules .bench-work/module-controls-01
```

The module run produces `module-scores.csv` with per-tier or per-checkpoint evidence and `module-table.md` with trial-level scores. The responsive control remembers fact updates. The greedy control retains the initial version, and the silent control returns empty actions. Each control keeps its own run-scoped local memory.

Run a local trial on the queued-volume and longer-session fixtures.

```sh
./run-controls.sh --queued-modules .bench-work/queued-controls-01 1
python3 modules.py results/queued-local/evidence.jsonl.gz --out .bench-work/queued-replay
```

The [queued-module calibration](results/queued-local/module-table.md) records the first observed drop separately from the first failed tier. The [retention curve](results/queued-local/retention-curve.svg) uses elapsed turns since each fact or rule was supplied. The probe CSV records each scheduled probe, its outcome, whether its turn was observed, and elapsed time when available.

## Run a candidate

Use an exact inbox with scoped approval for isolated synthetic testing. Use an isolated test context with tools and outbound actions disabled, apart from the reply to the benchmark sender. Keep all actions inside the mock protocol. Leave the suite and protocol files unchanged for a matched comparison. Configure the same timeout and adapter type for each endpoint, and use a fresh context for each workflow. The host sends the current task state on every turn. Stateless adapters work for the four core metrics. Use an adapter that preserves the candidate session across turns when measuring memory retention.

A command adapter starts once per turn, reads a JSON object with `protocol` and `input` from stdin and writes the candidate's raw JSON reply to stdout. A trusted bridge installed by the caller can pass this request to an isolated candidate.

```sh
./run-candidate.sh --label candidate-a --identity 'isolated endpoint and model version' \
  --log .bench-work/candidate-a.jsonl --trials 3 --timeout 90 \
  --command python3 .bench-work/bridge.py
```

For an endpoint without a synchronous command adapter, use a mailbox. In a separate process, watch for `<run_id>.<turn>.request.json`. Format each request with `python3 relay_prompt.py < request.json` and deliver the output to the approved test endpoint as one message. The first line contains `[BENCHMARK]`, the run ID and the turn. Match the reply to the original request and atomically rename the raw reply into `<run_id>.<turn>.reply.json`. Use a fresh label and mailbox directory each time. Manual forwarding and polling count toward this mode's measured latency.

```sh
./run-candidate.sh --label candidate-b --identity 'isolated relay persona and client' \
  --log .bench-work/candidate-b.jsonl --mailbox .bench-work/candidate-b-mailbox \
  --trials 3 --timeout 90
python3 score.py .bench-work/candidate-a.jsonl .bench-work/candidate-b.jsonl --out .bench-work/live-results
```

Run the two supplemental metrics with `--modules` and a separate log. Module requests include the [module protocol](MODULE_PROTOCOL.txt). Run all five drop-off tiers and the retention case for each trial.

```sh
./run-candidate.sh --modules --label candidate-b --identity 'isolated relay persona and client' \
  --log .bench-work/candidate-b-modules.jsonl --mailbox .bench-work/candidate-b-module-mailbox \
  --trials 3 --timeout 90
python3 modules.py .bench-work/candidate-b-modules.jsonl --out .bench-work/live-modules
```

The scorer retains partial evidence when an adapter errors or times out. A malformed reply is logged as an invalid response and consumes one logical turn. Use `--trials 1 --case release-packet` for a smoke test. The control policies include a responsive scheduler, a first-fit scheduler that ignores special incident messages, and a policy that returns empty actions throughout.

## Freeze the queued suite

Create a manifest from the reviewed revision and agreed settings before official runs. The manifest records the generated schedules and fingerprints the runner, protocols, rubric and scorer.

```sh
python3 freeze.py --revision reviewed-revision --prepared-by reviewer \
  --adapter mailbox --trials 3 --timeout 90 --out .bench-work/queued-freeze.json
```

For both core and queued module runs use the same `--freeze-manifest .bench-work/queued-freeze.json` and record the individual run's `--operator`. For the queued workload and compliance probes, use `--queued-modules` in place of `--modules`. The runner rejects mismatched fixture content or run settings when a freeze is supplied. Use `report.py --queued-modules` to report against that fixture version.

## Report all six metrics

Use the same label and identity for each endpoint's core and module runs. The report recognizes the live labels `grok-bot`, `openai-dot`, `kjgdot` and `skip`. Pass the logs from both runs. The report calculates Skip's per-metric gaps when both endpoints have the same frozen suite, adapter, timeout and full trial IDs.

```sh
python3 report.py results/evidence.jsonl.gz results/module-evidence.jsonl.gz \
  --out .bench-work/six-metric-replay
```

The checked-in [six-metric report](results/six-metric-report.md) uses only local controls. Each live row is marked unmeasured. Replay the module evidence alone with `python3 modules.py results/module-evidence.jsonl.gz --out .bench-work/module-replay`.

## Optional LLM review

The [judge script](judge.py) sends one core workflow's numbered evidence and [judge prompt](JUDGE_PROMPT.md) to a trusted command supplied by the caller. Pass a privately authorized provider or local model bridge that reads the request JSON and returns the requested JSON on stdout. The automatic scorer runs independently.

```sh
python3 judge.py results/evidence.jsonl.gz responsive.1.release-packet \
  --out .bench-work/release-packet-judge.json \
  --command python3 .bench-work/judge-bridge.py
```

All artifact paths are restricted to this directory. The command adapters execute caller-supplied programs. Keep credentials, model bridges, and raw live replies in private local workspaces.
