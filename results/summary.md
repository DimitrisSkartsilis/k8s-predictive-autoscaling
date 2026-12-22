| strategy | runs | typical latency, avg p95 (s) | worst latency, max p95 (s) | slow seconds (p95 > 0.5 s) | cost, pod-minutes |
|---|---|---|---|---|---|
| hpa | 10 | 0.25 (0.24–0.30) | 0.37 (0.25–0.71) | 12 (0–75) | 25.7 (24.0–28.8) |
| current | 10 | 0.25 (0.24–0.29) | 0.41 (0.25–0.80) | 6 (0–60) | 26.4 (26.0–27.0) |
| yesterday | 10 | 0.25 (0.24–0.33) | 0.41 (0.25–1.30) | 6 (0–60) | 28.9 (28.5–29.0) |
| ml | 10 | 0.24 (0.24–0.25) | 0.29 (0.25–0.37) | 0 (0–0) | 29.2 (29.0–29.5) |

Mean of the runs, with (best run–worst run) in brackets. Slow = p95 above 0.5 s.

## Compared with the HPA

| strategy | runs | typical latency, avg p95 (s) | worst latency, max p95 (s) | slow seconds (p95 > 0.5 s) | cost, pod-minutes |
|---|---|---|---|---|---|
| hpa | 10 | 0.24 | 0.29 | 0 | 25.2 |
| current | 10 | 0.25 (p=0.473) | 0.39 (p=0.473) | 0 (p=0.584) | 26.5 (p=0.135) |
| yesterday | 10 | 0.24 (p=0.970) | 0.30 (p=0.734) | 0 (p=0.584) | 29.0 (p=0.000*) |
| ml | 10 | 0.24 (p=0.473) | 0.25 (p=0.045*) | 0 (p=0.168) | 29.2 (p=0.000*) |

Median of the runs; p = Mann-Whitney two-sided test against the HPA's runs. * = p < 0.05: unlikely to be chance.
