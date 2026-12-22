| strategy | runs | typical latency, avg p95 (s) | worst latency, max p95 (s) | slow seconds (p95 > 0.5 s) | cost, pod-minutes |
|---|---|---|---|---|---|
| hpa | 5 | 0.30 (0.24–0.39) | 0.77 (0.26–1.97) | 42 (0–165) | 24.7 (23.5–25.5) |
| current | 5 | 0.33 (0.24–0.68) | 0.66 (0.26–2.04) | 48 (0–240) | 26.2 (25.5–27.0) |
| yesterday | 5 | 0.26 (0.24–0.29) | 0.42 (0.26–0.84) | 12 (0–60) | 23.9 (23.5–24.0) |
| ml | 5 | 0.25 (0.24–0.25) | 0.33 (0.25–0.42) | 0 (0–0) | 24.3 (24.0–25.0) |

Mean of the runs, with (best run–worst run) in brackets. Slow = p95 above 0.5 s.

## Compared with the HPA

| strategy | runs | typical latency, avg p95 (s) | worst latency, max p95 (s) | slow seconds (p95 > 0.5 s) | cost, pod-minutes |
|---|---|---|---|---|---|
| hpa | 5 | 0.26 | 0.40 | 0 | 25.5 |
| current | 5 | 0.25 (p=0.841) | 0.32 (p=0.841) | 0 (p=0.797) | 26.0 (p=0.043*) |
| yesterday | 5 | 0.24 (p=0.421) | 0.31 (p=0.841) | 0 (p=0.607) | 24.0 (p=0.507) |
| ml | 5 | 0.25 (p=0.310) | 0.34 (p=0.421) | 0 (p=0.180) | 24.0 (p=0.667) |

Median of the runs; p = Mann-Whitney two-sided test against the HPA's runs. * = p < 0.05: unlikely to be chance.
