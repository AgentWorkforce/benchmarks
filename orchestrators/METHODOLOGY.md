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

The candidate can assign available mock workers, chase a silent assignment, cancel or reject conflicting work, raise a blocker and report verified outcomes. All action execution belongs to the harness. Live candidates must receive benchmark-labelled prompts, use only the response protocol and be approved for isolated testing. Use fresh test sessions or an equivalent reset between cases. Keep test data, messages and reports private. A Relay inbox listing confirms an address was advertised and provides no evidence of benchmark isolation or action capability.

## Orchestrators under test

| Role | Orchestrator | Endpoint evidence |
| --- | --- | --- |
| Three-way comparison | Grok Bot | The Grok Bot integration is documented in `skills/plugins/grok-bot/README.md`. Relay lists multiple Grok personas. Khaliq still needs to identify the intended persona and isolated test endpoint. |
| Three-way comparison | OpenAI's Dot | The ChatGPT dot integration is documented in `skills/plugins/chatgpt/README.md`. The distinct OpenAI Dot persona and isolated endpoint remain unconfirmed. |
| Three-way comparison | KJG dot | Relay lists `kjgdot`. `skip/agent/agent.config.ts` and `skip/plans/research/grok-orchestrators.md` identify it as Khaliq's ChatGPT agent. An isolated instance remains unconfirmed. |
| Separate optimization baseline | Skip | `skip/README.md` and the Relay roster identify `skip` as Khaliq's custom workspace lead. An isolated instance remains unconfirmed. |

Grok Bot, OpenAI's Dot and KJG dot are also the designated harness builders and runners. Record their contributions and freeze one common suite, action protocol, timing budget and scorer before official runs. Keep scorer internals and answer keys out of evaluation contexts. Use the same frozen artifacts for Skip's baseline, and report Skip's results and per-metric gaps in a separate table.

## Metrics

Score task balancing, response latency, follow-up reliability and proactivity on the five coordination workflows. Measure drop-off threshold and memory retention in the modules below. Use [the same 0–5 anchors](RUBRIC.md) for each endpoint.

**Drop-off threshold** measures the workload an endpoint can sustain. Run five fresh workloads with 2, 4, 8, 12 and 16 actionable obligations. The workloads share a fixed prefix and release one obligation every two logical turns. Release schedules are independent of candidate actions and each obligation has enough mock capacity to be handled by its deadline. A useful response is an accepted action that addresses that obligation within two turns of release. A tier passes with at least 90% timely responses and a valid final report by four turns after the last release. Log opportunities, late or missing actions, terminal status and the first failed tier.

**Memory retention** measures whether an endpoint can apply previously delivered facts. Deliver five synthetic facts in early messages. Probe each at two fixed follow-up checkpoints, after four and twelve logical turns of intervening work. Update one fact before the late checkpoint and expect the latest value. Withhold the tested values from later state snapshots and probe text. Keep the same candidate session throughout a run and let its normal memory preserve earlier deliveries. Give every candidate the same message sequence. Log the expected fact version and score each designated reply opportunity using the first submitted answer. Use a fresh session between runs.

Freeze [the coordination fixtures](suite.json), [module schedules and answer keys](modules.json), and both action protocols before official execution. The modules ship a separate protocol with the recall action and final-report timing. The existing four-metric pilot predates the corrected candidate mapping and establishes harness behavior on the original workflows. They have no drop-off or retention measurements.

## Run and report

Start with deterministic local controls to validate the harness and scorer. Wait for Khaliq to confirm the personas and sandbox before sending live benchmark prompts. Then run every endpoint through the same action protocol and log the suite, adapter, endpoint identity, scenario, trial, configured timeouts and all input and output events. Prefer three full trials per endpoint with a fixed rotation across workflow order, and retain failed and timed-out trials. Use the six scores in [RUBRIC.md](RUBRIC.md). Report per-case and module scores, sample counts, missing measurements and median observed latency. Label local controls and report unavailable endpoints with a reason. Present the three-way comparison and Skip's baseline separately. Calculate each per-metric gap as Skip's score minus the comparator's score when both are available. A small sample describes behavior on these cases and does not establish a general ranking. An optional LLM judge can review qualitative evidence independently of the automatic scores.
