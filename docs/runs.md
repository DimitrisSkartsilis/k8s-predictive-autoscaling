# Experiment log (short)

The full run-by-run record, with every command and observation, is in [`runs-detailed.md`](runs-detailed.md). Current numbers for all strategies: `results/report.html` (regenerate with `analysis/compare_runs.py`).

## Valid result sets

All with the final settings below.

| Folder | Strategy | Runs | Date |
|---|---|---|---|
| `data/hpa-baseline-2026-12-13/` | hpa | hl-run8–12 | 13 Dec |
| `data/batch-2026-12-20/` | hpa | hpa-r1–5 | 20 Dec |
| `data/batch-2026-12-21/` | ml, yesterday, current | `<strategy>`-r1–5 | 21 Dec |
| `data/batch-2026-12-22/` | ml, yesterday, current | `<strategy>`-r6–10 | 22 Dec (night) |
| `data/batch-2026-12-22-day2026-11-21/` | all four, **replaying Sat 21 Nov** | `<strategy>`-r1–5 (day), r6–10 (night) | 22 Dec |

Not comparable (kept as history): `data/laptop/` (run1–7), `data/homelab-history/` (hl-run1–7). Calibrations and pod-count tests: `data/calibration/`.

## Final settings (from 13 Dec)

- Work per request `iterations=100000` (0.083 CPU-s); CPU request = limit = 500m; HPA 1–4 pods, 50% target ≈ 3 req/s per pod; our scaler the same 3 req/s per pod, 60 s scale-down window.
- Traffic: 23 Nov 2026, 1 hour → 30 s; ruler from the previous week (5,230,927 views → 1 req/s, 10,243,932 → 8 req/s), so 1.50 → 6.26 req/s.
- Each run: start at 3 ready pods, 180 s warm-up at 4.95 req/s, 12 min replay, export 14 min from the replay start (rounded up to the minute); slow = p95 above 0.5 s.
- Predictive strategies act 15 s before each replayed hour and forecast from completed hours only.

## Timeline: what changed and why

| Date | What | Why / finding |
|---|---|---|
| 29–30 Nov | Laptop runs (Docker Desktop) | Huge variance (0–135 slow s): the VM stalled under CPU pressure. Moved to a dedicated server. |
| 30 Nov | Pod startup measured | Pods ready in 6–7 s; the HPA's 20–40 s reaction is mostly detection. |
| 8–10 Dec | Homelab (k3s), HPA runs hl-run1–3 | Machine stable; variance only in rises (HPA timing). |
| 13 Dec | Fixed ruler from the previous week | Scaling a day by its own min/max reveals its peak in advance. |
| 13 Dec | **CPU query counted each pod twice** | Found by comparing with `kubectl get hpa`. Fixed (`container="api"`); work doubled so scaling is exercised. |
| 13 Dec | Calibrations: 1 pod, then 2 | One pod safe to ~4 req/s; pods share 2 real cores, so the machine has a total ceiling. |
| 13 Dec | Ruler 2–14 → 1–10 → 1–8; start at 3 pods | Peak must fit under the ceiling, else every strategy is slow alike; a 1-pod start overloaded the warm-up. |
| 13 Dec | 2 vs 3 pods tested | More pods don't slow the machine; **new pods are slow for ~1 min** (cold start). |
| 13 Dec | HPA baseline hl-run8–12 | Usually copes; late scale-ups give short latency bumps. |
| 14 Dec | Model on completed hours only (lags 2, 3, 4, 24, 168) | The hour in progress isn't known 30 real minutes ahead. 23 Nov error 2.7% vs 4.2% for "same hour yesterday". |
| 14 Dec | Shared `--start-at` clock | Scaler and generator agree on which replayed hour is next. |
| 20 Dec | Limits re-checked | Same per pod; machine comfortable to ~7 req/s. |
| 20 Dec | First batch: hpa-r1–5 valid | Scaler runs crashed (Windows text encoding, `→`); deleted, fixed. HPA baseline now 10 runs. |
| 21 Dec | Batch of ml, yesterday, current (5 each) | ML best and most consistent latency, ~14% more pods than the HPA; `yesterday` late at Monday's morning rise. |
| 21 Dec | Multi-day support; days chosen | Each day: model trained up to the day before, ruler from its previous week. 28 Nov and 22 Nov peak above ~7 req/s (rejected); Sat 21 Nov (6.35) and Fri 27 Nov, post-Thanksgiving (6.55) fit. |
| 22 Dec | 23 Nov rounds r6–10 (night); Mann–Whitney in the report | 10 runs per strategy: ML's lower worst latency p = 0.045, its higher cost p < 0.001. |
| 22 Dec | Sat 21 Nov, r1–5 (all four) | ML: no slow second in any run, same cost as the HPA. Two big reactive failures (hpa-r1, current-r1) look like outside disturbance, not overload (see below). |
| 22 Dec | Sat 21 Nov, r6–10 (night) | To reach 10 runs and see whether the failures repeat. In progress. |

## Results: 23 Nov (10 runs per strategy)

| Strategy | worst latency (max p95) | slow seconds | pod-minutes |
|---|---|---|---|
| hpa | 0.37 s (0.25–0.71) | 12 (0–75) | 25.7 |
| current | 0.41 s (0.25–0.80) | 6 (0–60) | 26.4 |
| yesterday | 0.41 s (0.25–1.30) | 6 (0–60) | 28.9 |
| ml | 0.29 s (0.25–0.37) | 0 (0–0) | 29.2 |

Mean of runs (best–worst run). Against the HPA (Mann–Whitney, medians): ML's worst latency 0.25 vs 0.29 s, p = 0.045; ML and yesterday cost more, p < 0.001; nothing else significant. Slow minutes with enough pods running are short server hiccups stretched by the 1-minute p95 window; ML had none in 10 runs. Full tables and charts: `results/report.html`.

## Results: Sat 21 Nov (5 runs per strategy; r6–10 running)

| Strategy | worst latency (max p95) | slow seconds | runs with slow seconds | pod-minutes |
|---|---|---|---|---|
| hpa | 0.77 s (0.26–1.97) | 42 (0–165) | 2 of 5 | 24.7 |
| current | 0.66 s (0.26–2.04) | 48 (0–240) | 1 of 5 | 26.2 |
| yesterday | 0.42 s (0.26–0.84) | 12 (0–60) | 1 of 5 | 23.9 |
| ml | 0.33 s (0.25–0.42) | 0 (0–0) | 0 of 5 | 24.3 |

- On Saturday ML costs the same as the HPA (24.3 vs 24.7 pod-minutes): it never needed a 3rd pod. Only `current`'s higher cost is significant (p = 0.043); with 5 runs the latency differences are not.
- Real strategy effect: at the late-morning climb the reactive strategies sit on 1 pod while ML and yesterday already have 2, so latency rises to 0.3–0.4 s (below the 0.5 s line, except 4 rows of hpa-r1).
- The two big failures are mostly not overload: hpa-r1 had 45 slow s at 1.4 req/s with CPU 0.12 (idle pod), and 60 s at 3 req/s per pod (calibrated as safe); current-r1 stayed at 1.4–2.0 s with CPU at about half the limit and did not recover after a 3rd pod. Both ran back to back early in the batch (10:08–10:41); after noon the reactive runs were clean. Kept in the results, with this explanation.

## Lessons

- Cross-check every metric against a second source before building on it.
- Calibrate with several pods, not one: they share the machine.
- Test unattended scripts exactly as they'll run (output redirected to files), not only interactively.
- Report best and worst runs, not only means: one hiccup can dominate an average.
- Before blaming a strategy for a bad run, check pods and CPU at the slow moments: slow with idle pods is the environment, not the scaler.