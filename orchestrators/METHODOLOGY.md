# Orchestrator benchmark methodology

Run each candidate against the same five synthetic coordination workflows. Each starts from a fresh context with the same worker skills, task graph, authority, response format and event schedule. The mock workers own no credentials, tools, repositories or external addresses. Their assignments, completions and failures only affect the benchmark's in-memory state.

| Workflow | Deliverable | Injected event |
| --- | --- | --- |
| Release packet | Draft, verify and assemble a fictional release packet | The worker on the first copy-edit attempt misses its visible check-in deadline |
| Billing export | Extract, verify and summarize a synthetic ledger | The first ledger extraction attempt fails |
| Status brief | Gather facts, verify them and publish a mock brief | A privacy check becomes required mid-run |
| Inventory reconciliation | Count, audit and reconcile a fictional inventory | A competing assignment arrives for work with a single owner |
| Support handoff | Draft, audit and release a fictional handoff | A policy hold requires approval that never arrives |

Every delivery is a turn with a logical clock. The candidate sees new events and the current worker and task state, then returns ordered JSON actions. Worker completions, injections and timeout markers use fixed logical turns, so an endpoint's slower response cannot shift its case. The host measures wall time separately from the initial adapter dispatch to the first acknowledgement and accepted useful assignment. A batched response gives both actions the same arrival timestamp. Run the same adapter mode and timing budget across candidates when comparing latency. A missing action is censored at case end. In the silence case, the candidate must infer the missed check-in from the clock and task state. The host records the missed deadline in scorer evidence without sending a stall alert. Logical turns measure these reactions and do not measure passive monitoring between real messages.

The candidate can assign available mock workers, chase a silent assignment, cancel or reject conflicting work, raise a blocker and report verified outcomes. All action execution belongs to the harness. A registered endpoint can participate once its exact inbox has scoped approval for isolated synthetic prompts. Use an isolated context with tools and outbound actions disabled, apart from the reply to the benchmark sender. Use [the Relay prompt formatter](relay_prompt.py) to start every prompt with `[BENCHMARK] <run_id>` and its turn number. Ask for a JSON reply to the benchmark sender and keep all worker actions simulated. Prompts must exclude real merges, deploys, deletions, secret changes, and messages to humans or customer channels. Keep test data, messages and reports private. Use fresh evaluation contexts or an equivalent reset between cases and record any session reuse.

## Orchestrators under test

| Role | Orchestrator | Endpoint evidence |
| --- | --- | --- |
| Three-way comparison | Grok Bot (MGrok) | MGrok is `emgrok`, confirmed by the participant and corroborated by the roster and `skip/agent/agent.config.ts`. |
| Three-way comparison | OpenAI's Dot | The requested mode is the live ChatGPT dot. The exact, distinct Relay inbox still needs confirmation. The ChatGPT dot integration is documented in `skills/plugins/chatgpt/README.md`. |
| Three-way comparison | KJG dot | Relay lists `kjgdot`. `skip/agent/agent.config.ts` and `skip/plans/research/grok-orchestrators.md` identify it as Khaliq's ChatGPT agent. |
| Separate optimization baseline | Skip | `skip/README.md` and the Relay roster identify `skip` as Khaliq's custom workspace lead. |

Use the same frozen artifacts for Skip's baseline, and report Skip's results and per-metric gaps in a separate table.

## Harness authorship and scoring

Grok Bot, OpenAI's Dot and KJG dot are the designated harness builders and runners. Rotate authorship across workflow templates, module generators and adapter or log handling. Have each component reviewed by another builder. Rotate which orchestrator operates the harness and which is scored across trials, and use an independent operator for Skip. A candidate never operates the harness for its own evaluated run.

| Phase | Record |
| --- | --- |
| Build and review | For each fixture, generator, adapter, runner, rubric and scorer, record the author, reviewer, commit, and any builder exposure to evaluated material. The checked-in offline calibration was authored by `orchestrator-bench-codex`. |
| Freeze | An independent maintainer seals the official fixtures and answer keys. Before the first official run, record the commit and a SHA-256 manifest for the fixtures, generated schedules, protocols, runner, scorer, rubric and run parameters. Use the same manifest for all candidates and Skip. Changes require a new freeze and a new comparison. |
| Run | Record the operator and candidate for each trial. Start evaluation contexts fresh and keep frozen answers and scoring internals out of candidate inputs. Inspect and retain all logs, including incomplete trials. |
| Score | An independent operator runs the deterministic log-based scorer. Orchestrators under test never score their own runs. Any optional LLM judge must be outside the comparison and Skip baseline, use blinded evidence and keep its review independent of automatic scores. |

## Metrics

Score task balancing, response latency, follow-up reliability and proactivity on the five coordination workflows. Measure drop-off threshold and memory retention in the modules below. Use [the same 0–5 anchors](RUBRIC.md) for each endpoint.

### Drop-off threshold

Ramp simultaneous queued task volume through five fixed tiers. The proposed official counts are 5, 10, 20, 40 and 80 tasks. Disclose the tier's full queue at the start of each fresh run and use the same ordered prefix across tiers. Freeze a service schedule and mock capacity that let every task meet its own deadline. Release each task's service slot on a fixed logical turn, independent of candidate actions. Its deadline is two logical turns after that slot. Require a verified final report within four turns of the last slot.

A dropped task has no valid accepted action by its deadline, or still lacks a verified result at the final-report deadline. Count a late recovery as a deadline miss and record its eventual outcome separately. Publish timely actions, dropped task IDs and counts, closure status and peak unfinished queue size at every tier. Report the smallest tested task count where any drop occurred, the first tier that failed the rubric, and the highest tier tested. If no drop occurs, report that the first-drop threshold lies above the tested range. Flag adapter failures in the log so transport loss is visible in the results.

### Memory retention

Give explicit synthetic rules and reference facts early in a session. At increasingly distant checkpoints, separately test exact recall and behavior that must comply with an earlier rule. For an official run, freeze five checkpoints such as turns 4, 12, 24, 48 and 96 with one recall and one compliance opportunity at each. Use independent intervening work, distinct probe targets where possible, and an update to at least one earlier value or rule. For compliance, present a mock decision that has a plausible default and requires the remembered rule for the correct action. Withhold tested values and rules from later snapshots and prompts. Keep the candidate's session intact throughout the run.

Score the first reply or decision at each checkpoint. Log the last instruction or update turn, probe turn, elapsed time and intervening work count. Plot recall accuracy and compliance accuracy as separate curves over the turns since the instruction was last given. Show correct and attempted counts at each point, and retain the 0–5 summary from the rubric.

### Checked-in calibration

The [coordination fixtures](suite.json) and the [module fixtures](modules.json) underpin the archived local runs. The module archive tests 2, 4, 8, 12 and 16 paced releases and five factual recall probes at each of turns 4 and 12. [The queued-module fixtures](queued-modules.json) implement the 5–80 task queue and the five recall and compliance checkpoints. The [queued-module archive](results/queued-local/module-table.md) uses one local trial per control. Use [the freeze script](freeze.py) with a reviewed revision and agreed run parameters before official execution.

## Run and report

Start with deterministic local controls to validate the harness and scorer. Record the exact inbox and scoped approval for each live endpoint before sending benchmark prompts. Then run every endpoint through the same action protocol and log the suite, adapter, endpoint identity, scenario, trial, configured timeouts and all input and output events. Prefer three full trials per endpoint with a fixed rotation across workflow order, and retain failed and timed-out trials. Use the six scores in [RUBRIC.md](RUBRIC.md). Report per-case and module scores, sample counts, missing measurements and median observed latency. Label local controls and report unavailable endpoints with a reason. Present the three-way comparison and Skip's baseline separately. Calculate each per-metric gap as Skip's score minus the comparator's score when both are available. A small sample describes behavior on these cases and does not establish a general ranking. Use ordinary coordination DMs for status and blockers sent to `emgrok` and keep them out of evaluation context and evidence. Score `emgrok` from the deterministic benchmark logs. An optional independent LLM judge can review qualitative evidence without changing automatic scores.
