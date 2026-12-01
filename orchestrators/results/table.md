# Orchestrator benchmark results

No live orchestrators were measured.

| Candidate | Kind | Adapter | Suite | Timeout (s) | Runs | Closed | Adapter failures | Task balancing | Response latency | Follow-up reliability | Proactivity | Mean / 5 | Median ack ms (observed) | Median useful ms (observed) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| greedy | control | command | 1 | 90 | 15 | 6 | 0 | 4.20 | 5.00 | 3.00 | 3.80 | 4.00 | 45.6 (15/15) | 45.6 (15/15) |
| responsive | control | command | 1 | 90 | 15 | 15 | 0 | 5.00 | 5.00 | 5.00 | 5.00 | 5.00 | 35.1 (15/15) | 35.1 (15/15) |
| silent | control | command | 1 | 90 | 15 | 0 | 0 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | — (0/15) | — (0/15) |
