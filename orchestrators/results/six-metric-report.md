# Six-metric orchestration benchmark

A dash marks an unmeasured value. Latency medians show the observed and attempted run counts. The overall mean requires full coverage of the frozen suite.

## Three-way comparison

| Orchestrator | Coverage | Core runs | Module runs | Full trials | Task balancing | Response latency | Follow-up reliability | Proactivity | Drop-off threshold | Memory retention | Mean / 5 | Median ack ms | Median useful ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Grok Bot | Unmeasured | 0 | 0 | 0 | — | — | — | — | — | — | — | — | — |
| OpenAI's Dot | Unmeasured | 0 | 0 | 0 | — | — | — | — | — | — | — | — | — |
| KJG dot | Unmeasured | 0 | 0 | 0 | — | — | — | — | — | — | — | — | — |

## Skip baseline

| Orchestrator | Coverage | Core runs | Module runs | Full trials | Task balancing | Response latency | Follow-up reliability | Proactivity | Drop-off threshold | Memory retention | Mean / 5 | Median ack ms | Median useful ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Skip | Unmeasured | 0 | 0 | 0 | — | — | — | — | — | — | — | — | — |

## Skip minus each comparator

Gaps require the same frozen fixtures, adapter, timeout and full trial IDs.

| Comparator | Coverage | Task balancing | Response latency | Follow-up reliability | Proactivity | Drop-off threshold | Memory retention |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Grok Bot | Unmeasured | — | — | — | — | — | — |
| OpenAI's Dot | Unmeasured | — | — | — | — | — | — |
| KJG dot | Unmeasured | — | — | — | — | — | — |

## Local calibration controls

| Orchestrator | Coverage | Core runs | Module runs | Full trials | Task balancing | Response latency | Follow-up reliability | Proactivity | Drop-off threshold | Memory retention | Mean / 5 | Median ack ms | Median useful ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| greedy | Complete | 15 | 18 | 3 | 4.20 | 5 | 3 | 3.80 | 5 | 4 | 4.17 | 45.6 (15/15) | 45.6 (15/15) |
| responsive | Complete | 15 | 18 | 3 | 5 | 5 | 5 | 5 | 5 | 5 | 5 | 35.1 (15/15) | 35.1 (15/15) |
| silent | Complete | 15 | 18 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | — (0/15) | — (0/15) |
