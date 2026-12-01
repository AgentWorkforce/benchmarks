# Orchestrator benchmark pilot

The pilot ran 45 synthetic controls across five workflows and three trials per policy. **Zero live orchestrators were measured.** The Relay roster confirmed the candidate names below, but the project did not establish a tool-disabled test endpoint or a fresh sandbox for any of them. These results calibrate the benchmark and provide no live head-to-head comparison.

| Local policy | Runs closed | Task balancing | Response latency | Follow-up reliability | Proactivity | Mean |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Responsive | 15 / 15 | 5.00 | 5.00 | 5.00 | 5.00 | 5.00 |
| Greedy | 6 / 15 | 4.20 | 5.00 | 3.00 | 3.80 | 4.00 |
| Silent | 0 / 15 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |

The greedy control retried the failed worker and handled the new dependency as it processed ready work. It left the silent-worker, competing-owner and approval-hold cases open in all three trials. Both active controls hit the top latency band because their first batched responses arrived within milliseconds. Those times reflect local Python subprocess overhead and are incomparable with hosted bot latency. The zero scores for the silent policy reflect missing actions and receipts. Its latency values are blank in the CSV.

| Candidate from the brief | Roster and repository evidence | Live runs |
| --- | --- | ---: |
| GraphBots | Grok Bot family. `testingrok` is a possible additional persona. The intended separate endpoint is unresolved. | 0 |
| Dots | `emgrok` and `kjgrok` are Grok Bots. `kjgdot` is documented as Khaliq's ChatGPT agent. Their test isolation and current model versions were unverified. | 0 |
| Skip | `skip` is the registered always-on workspace lead. An isolated test instance was unverified. | 0 |

The suite checks whether a candidate notices a missed check-in and responds to controlled incident messages. It does not establish how these candidates monitor work between deliveries or carry out real tools and delegation. The optional LLM review was checked with a fixture response. No model was used for this pilot.

[Per-run CSV](scores.csv) · [Generated table](table.md) · [Chart](chart.svg) · [Compressed event evidence](evidence.jsonl.gz)
