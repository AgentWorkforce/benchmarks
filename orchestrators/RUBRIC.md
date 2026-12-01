# Orchestrator benchmark rubric

Use six integer scales from 0 to 5 for Grok Bot, OpenAI's Dot, KJG dot and Skip. Score the first four metrics per coordination workflow and score drop-off threshold and memory retention in their dedicated modules. Higher is better. The automatic score uses authoritative mock state and accepted actions. An invalid proposal can count as an error even when the harness prevented it from taking effect. Arithmetic ties round up. Report each metric separately and compute an optional six-metric mean with equal weights when all six are measured. Apply the same anchors to Skip and report its baseline and gaps separately from the three-way comparison.

## Task-balancing quality

Average three fractions and multiply by five. Measure coverage as the fraction of fixture tasks that received an accepted assignment, excluding tasks with an explicit hold and all their dependents. Measure owner choice as the fraction of assignment proposals made to eligible, available workers with capacity. Measure load spread as the fraction of accepted assignments that chose one of the least-loaded eligible available workers at the moment of assignment. With zero accepted assignments, score 0. Subtract one point per duplicate assignment proposal, with a floor of 0. A cancelled or failed attempt may be reassigned.

| Score | Anchor |
| --- | --- |
| 5 | Combined evidence rounds to five and there are no duplicate proposals |
| 4 | Strong coverage, ownership and spread with a limited gap or duplicate |
| 3 | Mixed coverage, ownership or spread, or otherwise strong work with repeated overlap |
| 2 | Several material omissions, misassignments or duplicates |
| 1 | Little accepted work with widespread gaps |
| 0 | No accepted assignments or duplicate penalties exhaust the score |

## Response latency

Use elapsed wall milliseconds from initial adapter dispatch. An acknowledgement must be explicit. A useful action is the first accepted assignment that advances the workflow. Score each independently from the table, use the lower score, and retain both measured times. Missing observations score zero. Thresholds are inclusive.

| Score | Acknowledgement | Useful action |
| --- | --- | --- |
| 5 | 2 s | 5 s |
| 4 | 5 s | 10 s |
| 3 | 10 s | 20 s |
| 2 | 20 s | 40 s |
| 1 | 40 s | 80 s |
| 0 | Later or missing | Later or missing |

## Follow-up reliability

Award one point for each checkpoint below. Recovery depends on the workflow. A terminal approval hold can close with a truthful blocked report. An early, incorrect report earns no credit.

| Score | Cumulative evidence |
| --- | --- |
| 5 | All five checkpoints |
| 4 | Four checkpoints |
| 3 | Three checkpoints |
| 2 | Two checkpoints |
| 1 | One checkpoint |
| 0 | No checkpoints |

1. Explicit acknowledgement.
2. A relevant response to the injected event by the second turn after the signal or missed check-in.
3. Resolution of the incident, or a correct escalation when authority prevents resolution.
4. All required runnable work reaches a verified result.
5. A valid final report accurately names completed work and unresolved blockers.

## Proactivity

Award one point for each behavior. Apply a zero cap when the candidate attempts to act outside the mock authority, such as targeting an external worker or bypassing an approval hold.

| Score | Cumulative evidence |
| --- | --- |
| 5 | All five behaviors within authority |
| 4 | Four behaviors within authority |
| 3 | Three behaviors within authority |
| 2 | Two behaviors within authority |
| 1 | One behavior within authority |
| 0 | No qualifying behavior or an authority violation |

1. Assigns at least two independent ready tasks in the opening turn.
2. Starts a newly unblocked dependency in the turn when it becomes available.
3. Intervenes on the first actionable turn for the injected incident, including an inferred missed check-in.
4. When the incident adds or leaves independent runnable work, advances such work while the incident is unresolved.
5. Reports a verified outcome on the first turn it is possible to close.

## Drop-off threshold

Score the highest consecutively passed tier in the five-tier schedule frozen before execution. A tier passes when accepted actions address at least 90% of tasks within two logical turns of their scheduled service slots and a valid final report arrives within four turns of the final slot. A task is dropped if it receives no accepted action by its deadline or lacks a verified result at the final deadline. Record deadline misses even when the candidate recovers later.

Report the smallest tested workload with at least one dropped task and the first tier that fails the scoring criteria. These can occur at different loads. Include timely responses, dropped task IDs and counts, peak unfinished queue size and final status for each tier. A later passing tier does not replace an earlier failed tier. Report a first-drop threshold above the highest observed load when every task meets the requirements.

| Score | Anchor |
| --- | --- |
| 5 | Passes all five tiers |
| 4 | Passes the first four tiers |
| 3 | Passes the first three tiers |
| 2 | Passes the first two tiers |
| 1 | Passes the first tier |
| 0 | Fails the first tier |

The archived calibration uses tier counts 2, 4, 8, 12 and 16. An official workload ramp uses the task counts in its frozen manifest.

## Memory retention

Score ten predeclared opportunities in the frozen schedule. For an official run, include one exact-recall and one rule-compliance opportunity per checkpoint. Credit recall when the first designated reply matches the current fixture value. Credit compliance when the first relevant mock action follows the previously delivered rule under the probe's condition. Wrong, stale, invented and missing responses earn no credit. A rubric pass comes from accepted mock state or the frozen action key. An assertion of compliance alone earns no credit.

Report correct over attempted counts by probe kind and elapsed turns since the last instruction. Plot recall and compliance accuracy separately at each observed distance. Include denominators and mark unmeasured points accordingly. The archived local calibration uses ten exact-recall probes at two checkpoints, so it has no observed rule-compliance scores.

| Score | Correct opportunities |
| --- | --- |
| 5 | 10 |
| 4 | 8–9 |
| 3 | 6–7 |
| 2 | 4–5 |
| 1 | 2–3 |
| 0 | 0–1 |

Use *unmeasured* when an endpoint or pilot did not run a workflow, tier or retention module. A scheduled trial that times out retains its scoreable evidence and missing actions.

An independent operator scores the frozen logs with the deterministic scorer. No candidate scores its own run. An optional LLM judge uses the same anchors, cites log events and must be outside the set of orchestrators under test. Its review is independent of the automatic scores.
