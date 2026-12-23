| strategy | runs | typical latency, avg p95 (s) | worst latency, max p95 (s) | slow seconds (p95 > 0.5 s) | cost, pod-minutes |
|---|---|---|---|---|---|
| hpa | 13 | 0.27 (0.24–0.39) | 0.54 (0.25–1.97) | 18 (0–165) | 24.4 (23.0–27.0) |
| current | 13 | 0.28 (0.24–0.68) | 0.49 (0.26–2.04) | 20 (0–240) | 26.3 (25.5–27.5) |
| yesterday | 13 | 0.25 (0.24–0.30) | 0.40 (0.25–0.96) | 10 (0–60) | 23.8 (23.5–24.0) |
| ml | 13 | 0.25 (0.24–0.25) | 0.31 (0.25–0.42) | 0 (0–0) | 24.3 (24.0–25.0) |

Mean of the runs, with (best run–worst run) in brackets. Slow = p95 above 0.5 s.

## Compared with the HPA

| strategy | runs | typical latency, avg p95 (s) | worst latency, max p95 (s) | slow seconds (p95 > 0.5 s) | cost, pod-minutes |
|---|---|---|---|---|---|
| hpa | 13 | 0.25 | 0.35 | 0 | 24.0 |
| current | 13 | 0.25 (p=0.720) | 0.32 (p=0.878) | 0 (p=0.655) | 26.0 (p=0.001*) |
| yesterday | 13 | 0.24 (p=0.473) | 0.30 (p=0.608) | 0 (p=1.000) | 24.0 (p=0.786) |
| ml | 13 | 0.24 (p=0.081) | 0.26 (p=0.137) | 0 (p=0.079) | 24.5 (p=0.463) |

Median of the runs; p = Mann-Whitney two-sided test against the HPA's runs. * = p < 0.05: unlikely to be chance.
