| strategy | runs | typical latency, avg p95 (s) | worst latency, max p95 (s) | slow seconds (p95 > 0.5 s) | cost, pod-minutes |
|---|---|---|---|---|---|
| hpa | 10 | 0.25 (0.24–0.30) | 0.37 (0.25–0.71) | 12 (0–75) | 25.7 (24.0–28.8) |
| current | 5 | 0.25 (0.24–0.26) | 0.34 (0.25–0.45) | 0 (0–0) | 26.4 (26.0–27.0) |
| yesterday | 5 | 0.26 (0.24–0.33) | 0.48 (0.25–1.30) | 12 (0–60) | 28.8 (28.5–29.0) |
| ml | 5 | 0.24 (0.24–0.24) | 0.27 (0.25–0.35) | 0 (0–0) | 29.4 (29.0–29.5) |

Mean of the runs, with (best run–worst run) in brackets. Slow = p95 above 0.5 s.
