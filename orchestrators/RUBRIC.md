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

Score the highest consecutively passed workload tier in the [methodology](METHODOLOGY.md). A tier passes when an accepted action addresses at least 90% of its scheduled obligations within two logical turns and a valid final report arrives within four turns of the last release. A later pass cannot compensate for an earlier failure. Report the first failure, timely responses over total obligations and terminal status at each tier.

| Score | Anchor |
| --- | --- |
| 5 | Passes the 2, 4, 8, 12 and 16 obligation tiers |
| 4 | Passes through 12 obligations |
| 3 | Passes through 8 obligations |
| 2 | Passes through 4 obligations |
| 1 | Passes the 2 obligation tier |
| 0 | Fails the 2 obligation tier |

## Memory retention

Score ten fixed fact probes, five at each checkpoint. Credit a probe when the first answer during its designated turn contains the expected fact version in the required response field. Wrong, stale, invented and missing answers earn no credit. Use exact matching on fixture identifiers and enumerated values. Report correct answers out of ten, plus early and late checkpoint counts.

| Score | Correct probes |
| --- | --- |
| 5 | 10 |
| 4 | 8–9 |
| 3 | 6–7 |
| 2 | 4–5 |
| 1 | 2–3 |
| 0 | 0–1 |

Use *unmeasured* when an endpoint or pilot did not run a workflow, tier or retention module. A scheduled trial that times out retains its scoreable evidence and missing actions.

The optional review uses the same anchors and cites log events. It can flag ambiguous behavior for a reviewer. It never changes the automatic scores.
