# Experiment log (detailed)

Full run-by-run record. The short version is [`runs.md`](runs.md).

> **Correction (2026-12-13).** Until 13 Dec the CPU query counted every pod twice (the `api` container plus the whole pod, which contains it again). Every CPU figure before that date is about 2× too high, and so are the conclusions drawn from it: the "~6 req/s per pod" capacity, the "~3 req/s at the HPA target", and the claim that the HPA counts new pods as 0% CPU "for minutes". The entries below keep the original records and mark what was wrong. See "CPU double-count" and the calibrations from 13 Dec.

> **Data folders (from 2026-12-21).** Run files were moved into folders; older entries below still give the old flat paths (`data/<file>`). Where each file is now:
>
> | Folder | Files |
> |---|---|
> | `data/laptop/` | run1–7.csv (Docker Desktop era) |
> | `data/homelab-history/` | hl-run1–7.csv (superseded settings) |
> | `data/calibration/` | calibration*.csv, calibrate-2026-12-20.log, test-2pods.csv, test-3pods.csv |
> | `data/hpa-baseline-2026-12-13/` | hl-run8–12.csv (HPA baseline, final settings) |
> | `data/batch-<date>/` | runs made by `run_batch.ps1`: `<strategy>-r<round>.csv` plus logs and `batch-results.txt` |
>
> `data/wikipedia_hourly.csv` stays at the top (all scripts read it there).

## Run 1: wave + spikes, reactive HPA

- Date and time: 2026-11-29, 12:43–12:53
- Command: `python loadgen.py --url "http://localhost:8080/work?iterations=50000" --base 0.5 --amplitude 1.5 --period 300 --spike-every 240 --spike-length 30 --spike-height 2 --duration 600`
- Setup: HPA 1–3 pods, target 50% CPU, scale-down window 60s; laptop 4 threads / 8 GB RAM
- Result: 870 sent, 867 ok, 3 failed
- Pods: 1 → 3 by 12:45, 2 in the trough (~12:48.5), 3 again at ~12:50, back to 1 by ~12:53.5
- Spike 1 (~12:47, wave falling): pods already at max (3); p95 jumped to ~3.7s, the worst point of the run
- Spike 2 (~12:51, wave peak): highest traffic (~2.75 req/s), pods at 3; p95 stayed ~0.5s
- Open question: why spike 1 hurt more than spike 2; p95 reached 3.7s while CPU was only 0.2–0.4 cores (not CPU-bound). Check in repeat runs.
- Screenshot: run1-spikes.png
- Data: data/run1.csv (exported 12:43–12:55)

## Run 2: repeat of Run 1

- Date and time: 2026-11-29, 13:55:15–14:05:16
- Command: same as Run 1
- Setup: same as Run 1, started cold (1 pod)
- Result: 870 sent, 866 ok, 4 failed
- Data: data/run2.csv (exported 13:55–14:07)

## Run 3: repeat, controlled conditions

- Date and time: 2026-11-29, 14:42:08–14:52:09
- Command: same as Run 1
- Setup: same as Run 1, started cold (1 pod); charger plugged in, no other heavy processes
- Result: 870 sent, 866 ok, 4 failed
- Data: data/run3.csv (exported 14:42–14:54)

## Run 4: repeat with warm-up

- Date and time: 2026-11-29, measured run ~16:23:05–16:33:05 (60s warm-up before, not measured)
- Command: same as Run 1, plus `--warmup 60`
- Setup: same as Run 3 (charger plugged in, started cold at 1 pod)
- Result: 870 sent, 863 ok, 7 failed
- Data: data/run4.csv (exported 16:23–16:35)

## Run 5: repeat with warm-up and readiness probe

- Date and time: 2026-11-29, 20:35:17–20:45:18 (60s warm-up before, not measured)
- Command: same as Run 4
- Setup: same as Run 4, plus readiness probe on /health (image 0.4)
- Result: 870 sent, 866 ok, 4 failed
- Data: data/run5.csv (exported 20:35–20:47)
- Status: excluded from comparisons (monitoring gap: VM stall at ~20:44, Prometheus restarted by its liveness probe, ~2 min of missing data)

## Run 6: repeat with warm-up and readiness probe (replaces Run 5)

- Date and time: 2026-11-29, 20:58:21–21:08:21 (60s warm-up before, not measured)
- Command: same as Run 4
- Setup: same as Run 5 (readiness probe, image 0.4)
- Result: 870 sent, 870 ok, 0 failed
- Data: data/run6.csv (exported 20:59–21:11, warm-up excluded)
- Environment: no restarts during the run (all restart counts unchanged since 20:44)

## Run 7: Wikipedia trace replay, reactive HPA

- Date and time: 2026-11-30, 11:22:13–11:34:13 (60s warm-up before, not measured)
- Command: `python loadgen.py --url "http://localhost:8080/work?iterations=50000" --base 0.5 --warmup 60 --trace ..\data\wikipedia_hourly.csv --trace-day 2026-11-23`
- Traffic: English Wikipedia, Mon 23 Nov 2026 (UTC), 1 hour → 30 s, scaled to 0.5–2.5 req/s
- Setup: HPA 1–3 pods, readiness probe, image 0.4
- Result: 1174 sent, 1174 ok, 0 failed
- Data: data/run7.csv (exported 11:23–11:37)
- Note: stall around 11:24–11:25 (storage-provisioner restart, missing data); gradual morning rise handled well (p95 < 0.4s while scaling 1 → 3)

## Measurement: pod startup time (2026-11-30)

- Method: raised HPA minReplicas to 3 three times; read creation and Ready timestamps (loadgen/measure_startup.py)
- Result: new pods ready after 6–7 s (6 measurements)
- Note: one pod lost readiness briefly between rounds (became ready again at 140 s): a short stall, probe removed it from the Service as intended
- Implication: HPA reaction time is dominated by detection (metrics ~15 s + HPA loop 15 s), roughly 20–40 s total, not by pod startup

- Decision: CPU request raised to 500m (= limit) so the HPA's 50% target means half of a pod's real capacity; maxReplicas 4 (2 cores at full load, half of the machine)
- *Correction:* the "~3 req/s at 50%" figure used at the time came from the doubled CPU. With `iterations=50000` the true figure was ~6 req/s; with `iterations=100000` (from 13 Dec) it is ~3 req/s.

## Homelab Run 1: Wikipedia trace, reactive HPA (new settings)

- Date and time: 2026-12-08, 17:30:28–17:42:28 (180 s warm-up at 10.7 req/s before, not measured)
- Command: `python loadgen.py --url "http://192.168.2.251:8080/work?iterations=50000" --base 10.7 --warmup 180 --trace ..\data\wikipedia_hourly.csv --trace-day 2026-11-23 --min-rps 2 --max-rps 14`
- Traffic: English Wikipedia, Mon 23 Nov 2026 (UTC), 1 hour → 30 s, scaled to 2–14 req/s (per-day scaling)
- Setup: homelab (k3s, Ethernet, swap off, performance governor); CPU request = limit = 500m; HPA 1–4 pods, 50% target; Grafana closed during the run
- Result: 6321 sent, 6321 ok, 0 failed
- Data: data/hl-run1.csv (exported 17:31–17:45; CPU column doubled)
- Summary: avg p95 0.08 s, max p95 0.12 s, 0 slow seconds, 27.5 pod-minutes, max 3 pods
- Observations: p95 0.06–0.12 s, no slow seconds. Pods: 2 → 1 (night) → 2 (17:37) → 3 (17:40) → 1.
- *Correction:* the original note said pods ran at ~90–105% of their request for minutes because the HPA counts new pods as 0% CPU. That came from the doubled CPU: pods were really at ~45–52%, close to the 50% target, so the HPA behaved normally.

## Homelab Run 2: Wikipedia trace, reactive HPA (repeat of Run 1)

- Date and time: 2026-12-08, 18:23:56–18:35:56 (180 s warm-up at 10.7 req/s before, not measured)
- Command: same as Homelab Run 1
- Setup: same as Homelab Run 1
- Result: 6321 sent, 6321 ok, 0 failed
- Data: data/hl-run2.csv (CPU column doubled)
- Summary: avg p95 0.09 s, max p95 0.16 s, 0 slow seconds, 30.2 pod-minutes, max 3 pods
- Observations: matches Run 1 closely (avg p95 0.09 vs 0.08 s). Reactive lag visible at 18:30:15–18:31:00: 1 pod facing 5.4 → 8.5 req/s for ~45 s; p95 peaked at 0.156 s until pods 2 and 3 arrived (18:31:15, 18:31:45).
- *Correction:* the original note called 8.5 req/s "above its ~6 req/s capacity"; the true capacity at `iterations=50000` was ~12 req/s, so the pod was busy but not overloaded.

## Homelab Run 3: Wikipedia trace, reactive HPA (repeat)

- Date and time: 2026-12-10, 17:47:06–17:59:06 (180 s warm-up at 10.7 req/s before, not measured; one aborted attempt before it)
- Command: same as Homelab Run 1
- Setup: same as Homelab Run 1
- Result: 6321 sent, 6321 ok, 0 failed
- Data: data/hl-run3.csv (exported 17:48–18:02; CPU column doubled)
- Summary (threshold 0.5 s): avg p95 0.17 s, max p95 0.98 s, 75 slow seconds, 30.0 pod-minutes, max 3 pods
- Observations: steady parts identical to Runs 1–2. Morning rise much worse: 1 pod facing 6.7 → 8.9 req/s for ~45 s, then 2 pods; p95 0.74–0.98 s from 17:54:15 to 17:55:00, recovered at 17:55:30 after the 3rd pod arrived. Same traffic gave 0.12 / 0.16 / 0.98 s worst p95 across the three runs: the variance is in the HPA's reaction timing during rises.
- *Correction:* "above its ~6 req/s capacity" in the original note was wrong for the same reason as Run 2.

## Traffic conversion (from 2026-12-13)

- Wikipedia views → req/s uses a fixed reference from the week before the replayed day (16–22 Nov 2026): low = 5,230,927 views/hour, high = 10,243,932 views/hour.
- Reason: scaling a day by its own min/max reveals its peak in advance. Runs hl-run1–3 used per-day scaling and are not comparable with later runs.
- The req/s range mapped to low/high changed twice on 13 Dec (2–14 → 1–10 → 1–8), see below.

## Homelab Run 4: HPA, fixed ruler 2–14 (superseded)

- Date and time: 2026-12-13, 15:03:53–15:15:53 (180 s warm-up at 8.78 req/s, started from 1 pod)
- Traffic: 23 Nov, ruler low → 2, high → 14 req/s (2.87 → 11.02 req/s); `iterations=50000`
- Result: 5382 sent, 5382 ok, 0 failed
- Data: data/hl-run4.csv (exported 15:04–15:18; CPU column doubled)
- Summary: avg p95 0.09 s, max p95 0.39 s (start), 0 slow seconds, 24.8 pod-minutes, max 2 pods
- Observation: HPA stayed at 2 pods at 11 req/s. The CSV suggested ~90% CPU per pod; the HPA really saw ~45–49% (see Run 5). The original explanation ("new pod counted as 0% CPU") was wrong.

## Homelab Run 5: HPA, repeat of Run 4 (superseded)

- Date and time: 2026-12-13, 16:07:57–16:19:57 (180 s warm-up at 8.78 req/s, started from 1 pod)
- Command: same as Homelab Run 4, with `kubectl get hpa flagship-api -w` logged alongside
- Result: 5382 sent, 5382 ok, 0 failed
- Data: data/hl-run5.csv (exported 16:08–16:22; re-exported with the fixed CPU query)
- Summary: avg p95 0.08 s, max p95 0.14 s, 0 slow seconds, 25.2 pod-minutes, max 3 pods (3 only in the first rows, left over from the warm-up)
- Observation: at the 11 req/s peak the HPA reported 45–49% CPU on 2 pods while the CSV said ~95%. This exposed the CPU double-count.

## Finding: CPU double-count (2026-12-13)

- `container_cpu_usage_seconds_total` returns 3 series per pod: the `api` container, the whole pod (no `container` label; includes the app again) and the pause container. `sum(...)` added the first two, so CPU was ~2× too high.
- Fix: `container="api"` added to the CPU query in `export_run.py` and the Grafana CPU panel.
- Signs that were missed: one pod showed 0.55 cores under a 0.5 limit; the HPA's own % was never compared with the CSV.
- Consequence: the true cost at `iterations=50000` was ~0.043 CPU-s per request, so the HPA needed only 2 pods for the whole day. Work per request doubled to `iterations=100000` so scaling is exercised again.
- Lesson: cross-check a metric against a second source before building on it.

## Calibration 3: one pod, iterations=100000 (2026-12-13)

- Date and time: 16:34:24–16:49:30; HPA deleted, `kubectl scale deployment flagship-api --replicas=1`
- Command: rates 1–7 req/s, 120 s each, `/work?iterations=100000`
- Data: data/calibration3.csv (exported 16:35–16:50; fixed CPU query)
- Result: 0.083 CPU-s per request at every rate; p95 ~0.23 s up to 4 req/s; at 5 req/s flat at first, then breaks (0.49 → 8 s); 6–7 req/s collapse (p95 15–30 s)
- Conclusion: one pod alone is safe up to ~4 req/s; HPA 50% target = 0.25 cores ≈ 3 req/s per pod. The pod recovered without restarts.

## Homelab Run 6: HPA, iterations=100000, ruler 2–14 (superseded)

- Date and time: 2026-12-13, 16:55:37–17:07:37 (180 s warm-up at 8.78 req/s, started from 1 pod)
- Command: `python loadgen.py --url "http://192.168.2.251:8080/work?iterations=100000" --base 8.78 --warmup 180 --trace ..\data\wikipedia_hourly.csv --trace-day 2026-11-23 --min-rps 2 --max-rps 14 --view-low 5230927 --view-high 10243932`
- Result: 5382 sent, 5381 ok, 1 failed
- Data: data/hl-run6.csv (exported 16:56–17:10)
- Summary: avg p95 2.32 s, max p95 31.6 s, 405 slow seconds, 45.2 pod-minutes, max 4 pods
- Observations: (1) the warm-up overloaded the single starting pod; the backlog leaked into the first ~90 s of the measured part. (2) At the 11 req/s peak, 4 pods with evenly spread traffic (checked per pod in Prometheus, ~2.7 req/s each) still had p95 0.7–1.8 s; CPU per request rose to ~0.10–0.11 s. Pods slow each other down.

## Calibration 4: two pods, iterations=100000 (2026-12-13)

- Date and time: 17:14:30–17:22:40; HPA deleted, `--replicas=2`
- Command: rates 2, 4, 6, 8 req/s total, 120 s each
- Data: data/calibration4.csv (exported 17:15–17:23)
- Result: 1 and 2 req/s per pod: p95 0.24 s; 3 per pod: 0.33–0.38 s; 4 per pod: breaks (2 → 15 s)
- Conclusion: pods share 2 physical cores (4 threads) with k3s and Prometheus, so the whole machine is safe up to ~8 req/s in total, whatever the pod count. Calibrating with one pod alone overestimated per-pod capacity.

## Homelab Run 7: HPA, ruler 1–10, start at 3 pods (superseded)

- Date and time: 2026-12-13, 17:35:22–17:47:22 (`kubectl scale ... --replicas=3` before the run; 180 s warm-up at 6.08 req/s)
- Command: as Run 6, but `--base 6.08 --min-rps 1 --max-rps 10`
- Traffic: 23 Nov as 1.65 → 7.77 req/s
- Result: 3677 sent, 3677 ok, 0 failed
- Data: data/hl-run7.csv (exported 17:36–17:50)
- Summary: avg p95 0.37 s, max p95 0.91 s, 90 slow seconds, 32.2 pod-minutes, max 3 pods
- Observations: starting at 3 pods fixed the warm-up spill (p95 0.25–0.43 s from the first row). Slow seconds: 1 row in the morning rise (late scale-up, the effect being studied) and 5 rows at the 7.4–7.7 req/s peak with 3 pods (the machine near its ceiling; HPA saw ~49% and correctly kept 3). The peak slowness would hit any scaler equally, so it hides the timing difference.

## Decision: ruler 1–8 (2026-12-13)

- Range lowered to 1–8 req/s so the 23 Nov peak (~6.3 req/s) stays comfortably below the machine's ceiling; rises still overload a single pod (~4 req/s), so late scaling is still punished.
- Warm-up rate: first hour of 23 Nov under the new ruler (≈4.96 req/s, to confirm with a dry run).
- HPA baseline restarts from Homelab Run 8 (3 runs), then the scaler with the same settings.

## Data files with a doubled CPU column

hl-run1.csv, hl-run2.csv, hl-run3.csv, hl-run4.csv, calibration.csv, calibration2.csv (and any earlier laptop runs). All other columns (rps, p95, pods) are correct.

## Pod-count tests: 2 vs 3 pods at 6 req/s (2026-12-13)

- Method: HPA deleted, Deployment fixed at 2 or 3 pods, constant 6 req/s for 180 s (`--base 6 --duration 180`)
- Data: data/test-2pods.csv (19:12–19:16), data/test-3pods.csv (19:20–19:24)
- Result: steady p95 0.24–0.25 s with both 2 and 3 pods. More pods do not slow the machine down at this load.
- Note: a first "3-pod" attempt at 19:06 actually ran on 2 pods (scale command not applied); it was overwritten by the 19:20 export.
- Finding: a newly started pod is slow for its first ~30–60 s (.NET warm-up): p95 0.29–0.46 s right after a pod is added. A pod added before the load avoids this; a pod added during a rise (HPA) does not.

## Decision: final experiment settings (from Homelab Run 8)

- `iterations=100000`; CPU request = limit = 500m; HPA 1–4 pods, 50% target
- Ruler: 5,230,927 views → 1 req/s, 10,243,932 → 8 req/s; 23 Nov replays as 1.50 → 6.26 req/s
- Start: `kubectl scale deployment flagship-api --replicas=3` and wait for ready (`kubectl rollout status deployment/flagship-api`)
- Warm-up: 180 s at 4.95 req/s (first hour of 23 Nov)
- Command: `python loadgen.py --url "http://192.168.2.251:8080/work?iterations=100000" --base 4.95 --warmup 180 --trace ..\data\wikipedia_hourly.csv --trace-day 2026-11-23 --min-rps 1 --max-rps 8 --view-low 5230927 --view-high 10243932`
- Export: start rounded up to the next minute, +14 min; summaries with `--threshold 0.5`

## HPA baseline: Homelab Runs 8–12 (2026-12-13)

All with the final settings above; all 3020 sent, 3020 ok, 0 failed.

| Run | Measured part | avg p95 | max p95 | slow secs | pod-min | max pods |
|---|---|---|---|---|---|---|
| hl-run8 | 18:21:54–18:33:54 | 0.24 s | 0.31 s | 0 | 24.8 | 2 |
| hl-run9 | 18:45:39–18:57:40 | 0.30 s | 0.60 s | 75 | 28.8 | 3 |
| hl-run10 | 19:28:59–19:40:59 | 0.24 s | 0.25 s | 0 | 24.8 | 2 |
| hl-run11 | 20:17:02–20:29:03 | 0.24 s | 0.26 s | 0 | 25.8 | 3 |
| hl-run12 | 20:37:47–20:49:47 | 0.25 s | 0.37 s | 0 | 26.8 | 3 |
| **mean** | | 0.25 s | 0.36 s | 15 | 26.2 | |

- Data: data/hl-run8.csv … data/hl-run12.csv (each exported from the rounded-up start, +14 min)
- Steady parts identical in all runs (p95 ~0.24 s).
- Morning rise: 1 pod reaches ~3.7–4 req/s before the HPA adds a 2nd; in runs 8, 9 and 12 this gave a short bump (max p95 0.31–0.54 s), partly from the new pod's cold start.
- Peak (~6.2 req/s): the HPA held 2 pods (runs 8, 10: ~52% CPU, within its tolerance) or added a 3rd (runs 9, 11, 12). Run 9 had a slow minute at the peak (p95 0.43–0.60 s) with 3 warm pods; cause unexplained (likely background interference).
- Conclusion: on this day the HPA usually copes, but its result depends on timing luck; late scale-ups show up as short latency bumps. The predictive scaler will be compared on max p95, frequency of bumps, slow seconds and pod-minutes.

## Calibration 5–6: limits re-checked (2026-12-20)

- Script: `loadgen/calibrate.ps1` (HPA off, fixed pod count, 1-min warm-up, then 2 min per rate). Times in `data/calibration/calibrate-2026-12-20.log`.
- Calibration 5, one pod (`data/calibration/calibration5.csv`, 10:15–10:27): p95 0.20–0.23 s at 2, 3, 4 req/s; at 5 req/s flat for ~1 min, then breaks (0.37 → 8 s); 6 req/s collapses. CPU per request 0.083 s. **Same as 13 Dec.**
- Calibration 6, three pods (`data/calibration/calibration6.csv`, 10:28–10:39): p95 0.23–0.25 s flat at 4, 5, 6, 7 req/s; at 8 req/s climbing (0.27 → 0.50 s within a minute).
- Conclusion: one pod safe up to ~4 req/s; **whole machine comfortable up to ~7 req/s** (a bit higher than the ~6.5 estimated from runs). The 23 Nov peak (6.26 req/s) stays inside. No settings changed.

## Tools: batch runner and results viewer (2026-12-20/21)

- `loadgen/run_batch.ps1`: runs every strategy in turn for several rounds, unattended. Per run: HPA on (for `hpa`) or off, scale to 3 pods and wait for ready, shared `--start-at` 40 s ahead for scaler and generator, export (replay start rounded up to the minute, +14 min) and summary. Its own Prometheus port-forward per run. Skips runs whose CSV exists; on Ctrl+C stops its scaler and port-forward. From 21 Dec each batch writes to `data/batch-<date>/`.
- `analysis/compare_runs.py`: groups all valid runs by strategy, computes each run's metrics with `summarize()` from `summarize_runs.py`, and writes `results/summary.md`, `summary.csv`, `p95.png`, `pods.png` and `report.html` (mean of runs, best and worst run). Runs are aligned on the replayed day by matching measured traffic to the known trace (checked against known start times: within 2 s).

## Batch 2026-12-20: 5 rounds × (ml, yesterday, current, hpa)

- 11:13–17:33, all 20 runs completed; 3020 requests per run.
- **HPA runs valid** (`data/batch-2026-12-20/hpa-r1–5.csv`), consistent with the 13 Dec baseline:

| Run | avg p95 | max p95 | slow secs | pod-min | max pods |
|---|---|---|---|---|---|
| hpa-r1 | 0.25 s | 0.38 s | 0 | 26.0 | 3 |
| hpa-r2 | 0.24 s | 0.26 s | 0 | 24.0 | 2 |
| hpa-r3 | 0.24 s | 0.25 s | 0 | 24.0 | 2 |
| hpa-r4 | 0.24 s | 0.28 s | 0 | 24.0 | 2 |
| hpa-r5 | 0.27 s | 0.71 s | 45 | 28.5 | 3 |

- **All 15 scaler runs invalid, deleted.** The scaler crashed right after its first scaling action: with its output redirected to a file, Windows used the Greek code page (cp1253), which cannot encode the `→` it printed (`UnicodeEncodeError`). The pod count then stayed frozen (2 pods for `ml`/`yesterday`, 1 for `current`, which was overloaded all day).
- Fixes in `scaler.py`: prints `->`; the scale-down window starts from the existing pod count, so the scaler doesn't drop pods before traffic starts (like the HPA). The batch also runs the scaler with `-X utf8` and writes its results file as UTF-8 (on 20 Dec it was UTF-16 and unreadable in editors).
- **HPA baseline now 10 runs over two days** (hl-run8–12, hpa-r1–5): typical latency 0.25 s, worst 0.37 s (0.25–0.71), slow seconds 12 (0–75), 25.7 pod-minutes (24.0–28.8).

## Batch 2026-12-21: 5 rounds × (ml, yesterday, current)

- 11:02–15:50, after a 5-minute end-to-end test of the real scaler (10 s per replayed hour, `--lead 5 --interval 5`): pods followed the forecast (2 → 1 at night → 2 → 3 before the peak), then scaled down after the replay.
- All 15 runs completed, 3020 requests each. Data in `data/batch-2026-12-21/`.

| Run | Export window | avg p95 | max p95 | slow secs | pod-min | max pods |
|---|---|---|---|---|---|---|
| ml-r1 | 11:07–11:21 | 0.24 s | 0.35 s | 0 | 29.5 | 3 |
| yesterday-r1 | 11:26–11:40 | 0.24 s | 0.28 s | 0 | 29.0 | 3 |
| current-r1 | 11:45–11:59 | 0.26 s | 0.44 s | 0 | 26.0 | 3 |
| ml-r2 | 12:04–12:18 | 0.24 s | 0.27 s | 0 | 29.0 | 3 |
| yesterday-r2 | 12:23–12:37 | 0.25 s | 0.33 s | 0 | 29.0 | 3 |
| current-r2 | 12:42–12:56 | 0.24 s | 0.25 s | 0 | 27.0 | 3 |
| ml-r3 | 13:01–13:15 | 0.24 s | 0.25 s | 0 | 29.5 | 3 |
| yesterday-r3 | 13:20–13:34 | 0.24 s | 0.25 s | 0 | 28.5 | 3 |
| current-r3 | 13:39–13:53 | 0.24 s | 0.25 s | 0 | 26.5 | 3 |
| ml-r4 | 13:58–14:12 | 0.24 s | 0.25 s | 0 | 29.5 | 3 |
| yesterday-r4 | 14:17–14:31 | 0.33 s | 1.30 s | 60 | 29.0 | 3 |
| current-r4 | 14:36–14:50 | 0.25 s | 0.45 s | 0 | 26.5 | 3 |
| ml-r5 | 14:55–15:09 | 0.24 s | 0.25 s | 0 | 29.5 | 3 |
| yesterday-r5 | 15:14–15:28 | 0.24 s | 0.25 s | 0 | 28.5 | 3 |
| current-r5 | 15:33–15:47 | 0.24 s | 0.30 s | 0 | 26.0 | 3 |

**Per strategy** (with the 10 HPA runs; `compare_runs.py`):

| Strategy | Runs | avg p95 | max p95 | slow secs | pod-min |
|---|---|---|---|---|---|
| hpa | 10 | 0.25 (0.24–0.30) | 0.37 (0.25–0.71) | 12 (0–75) | 25.7 (24.0–28.8) |
| current | 5 | 0.25 (0.24–0.26) | 0.34 (0.25–0.45) | 0 (0–0) | 26.4 (26.0–27.0) |
| yesterday | 5 | 0.26 (0.24–0.33) | 0.48 (0.25–1.30) | 12 (0–60) | 28.8 (28.5–29.0) |
| ml | 5 | 0.24 (0.24–0.24) | 0.27 (0.25–0.35) | 0 (0–0) | 29.4 (29.0–29.5) |

**Observations**

- **ml**: most consistent latency (avg p95 0.24 in every run), 0 slow seconds; ~14% more pod-minutes than the HPA. It goes to 3 pods around replayed hour 16 and holds them through the evening peak, while the HPA averages 2.2–2.5 there.
- **yesterday vs ml**: about the same pods, but at the morning rise (hour ~14.5) `yesterday` adds its 3rd pod later and shows a bump (in yesterday-r4: 2 pods at 4.1–4.6 req/s, p95 0.35 s at 14:23:15–30; 3rd pod at 14:24:15). 22 Nov was a Sunday with a quieter morning, so "same hour yesterday" underestimates Monday's rise; the model knows the weekday.
- **current**: cheap (26.4) and 0 slow seconds; its bump is at the evening peak, where it adds the 3rd pod late.
- **yesterday-r4 outlier**: p95 ~1.29 s for exactly 4 rows (14:26:15–14:27:00), then straight back to 0.24. The 3rd pod had been up for 2 minutes, traffic was normal (6.1–6.3 req/s) and CPU not saturated (0.52–0.58 cores). A few-second stall where some requests took >1 s stays in the 1-minute p95 window for exactly 60 s. Same pattern as hl-run9 and hpa-r5: random server hiccups, not strategy effects (3 of 25 runs). The slow-seconds metric stretches any short stall to ≥60 s.
- 5 runs per strategy show the tendencies, but the latency ranges overlap: not proof.

**Next options** (to discuss with the supervisor): a steeper scenario (faster replay, or a day with sharper rises); a hybrid strategy (forecast + reactive safety net); tuning ML's per-pod target to match the HPA's cost.

## Multi-day support and choice of days (2026-12-21)

- `forecasting/train_model.py --day D`: trains on everything before D, saves `model-D.joblib` (for 23 Nov identical to the old `model.joblib`: 1,104 hours, 2.7% vs 4.2%).
- `loadgen/day_settings.py --day D`: prints D's ruler (quietest and busiest hour of the 7 days before D) and warm-up rate; for 23 Nov it reproduces 5230927, 10243932, 4.95.
- `run_batch.ps1 -TraceDay D` uses both, writes to `data/batch-<date>-day<D>/`; `compare_runs.py --day D` reports to `results/day-<D>/`. Also new: `-FirstRound` (continue round numbering), pre-flight checks, report at the end.
- Candidate days (ruler 1–8 from each day's previous week; dry-run peaks):

| Day | Kind | Ruler (low, high) | Warm-up | Peak | Model / yesterday error | Decision |
|---|---|---|---|---|---|---|
| Sat 28 Nov | weekend | 5,380,710 / 9,940,746 | 5.08 | 7.27 | 4.3% / 5.7% | rejected: peak at the ~7 req/s ceiling |
| Sun 22 Nov | weekend | 5,230,927 / 10,408,526 | 4.69 | 7.37 | – | rejected: peak too high |
| **Sat 21 Nov** | weekend | 5,230,927 / 10,408,526 | 3.87 | 6.35 | 1.9% / 2.8% | **chosen** |
| **Fri 27 Nov** | day after Thanksgiving | 5,230,927 / 9,940,746 | 4.51 | 6.55 | 2.6% / **1.7%** | **chosen** (the simple forecast wins here) |

## Batch 2026-12-22 (night): 23 Nov, rounds r6–r10 × (ml, yesterday, current)

- Started 00:10 (`run_batch.ps1 -FirstRound 6`, delayed start), all 15 runs completed; per-run lines in `data/batch-2026-12-22/batch-results.txt`.
- **23 Nov with 10 runs per strategy** (`compare_runs.py`):

| Strategy | Runs | avg p95 | max p95 | slow secs | pod-min |
|---|---|---|---|---|---|
| hpa | 10 | 0.25 (0.24–0.30) | 0.37 (0.25–0.71) | 12 (0–75) | 25.7 (24.0–28.8) |
| current | 10 | 0.25 (0.24–0.29) | 0.41 (0.25–0.80) | 6 (0–60) | 26.4 (26.0–27.0) |
| yesterday | 10 | 0.25 (0.24–0.33) | 0.41 (0.25–1.30) | 6 (0–60) | 28.9 (28.5–29.0) |
| ml | 10 | 0.24 (0.24–0.25) | 0.29 (0.25–0.37) | 0 (0–0) | 29.2 (29.0–29.5) |

- **Against the HPA** (medians; Mann–Whitney two-sided, added to the report on 22 Dec):

| Strategy | avg p95 | max p95 | slow secs | pod-min |
|---|---|---|---|---|
| hpa | 0.24 | 0.29 | 0 | 25.2 |
| current | 0.25 (p=0.473) | 0.39 (p=0.473) | 0 (p=0.584) | 26.5 (p=0.135) |
| yesterday | 0.24 (p=0.970) | 0.30 (p=0.734) | 0 (p=0.584) | 29.0 (p<0.001) |
| ml | 0.24 (p=0.473) | 0.25 (p=0.045) | 0 (p=0.168) | 29.2 (p<0.001) |

- ML: only strategy with no slow minute in 10 runs; lower worst latency than the HPA (p = 0.045, borderline: with 16 tests one such result can be luck). ML and yesterday clearly cost more. A new slow minute appeared in one `current` run (r6–r10). Hypothesis: ML's 3rd pod through the evening gives spare capacity that absorbs the random hiccups.

## Batch 2026-12-22: replaying Sat 21 Nov, 5 rounds × (ml, yesterday, current, hpa)

- Started 09:26 (`-TraceDay 2026-11-21 -Strategies ml,yesterday,current,hpa`); pre-flight: ruler 5,230,927 → 1, 10,408,526 → 8 req/s, warm-up 3.87. Finished 15:45, no export failures.

| Strategy | runs | avg p95 | max p95 | slow secs | pod-min | max pods |
|---|---|---|---|---|---|---|
| hpa | 5 | 0.30 (0.24–0.39) | 0.77 (0.26–1.97) | 42 (0–165) | 24.7 (23.5–25.5) | 2–3 |
| current | 5 | 0.33 (0.24–0.68) | 0.66 (0.26–2.04) | 48 (0–240) | 26.2 (25.5–27.0) | 3 |
| yesterday | 5 | 0.26 (0.24–0.29) | 0.42 (0.26–0.84) | 12 (0–60) | 23.9 (23.5–24.0) | 2 |
| ml | 5 | 0.25 (0.24–0.25) | 0.33 (0.25–0.42) | 0 (0–0) | 24.3 (24.0–25.0) | 2 |

Mean (best–worst run). Medians and Mann–Whitney against the HPA:

| Strategy | avg p95 | max p95 | slow secs | pod-min |
|---|---|---|---|---|
| hpa | 0.26 | 0.40 | 0 | 25.5 |
| current | 0.25 (p=0.841) | 0.32 (p=0.841) | 0 (p=0.797) | 26.0 (p=0.043) |
| yesterday | 0.24 (p=0.421) | 0.31 (p=0.841) | 0 (p=0.607) | 24.0 (p=0.507) |
| ml | 0.25 (p=0.310) | 0.34 (p=0.421) | 0 (p=0.180) | 24.0 (p=0.667) |

Runs with slow seconds: hpa-r1 (165), hpa-r2 (45), current-r1 (240), yesterday-r5 (60); none for ml.

- ML: no slow second in any run (now on two days) and, on Saturday, no extra cost: peak 6.35 req/s fits on 2 pods, so it never held a 3rd. ML and yesterday stayed at 2 pods all day; current reached 3 in every run.
- Late-morning climb (replayed hours ~13–16): HPA and current still on 1 pod while ML/yesterday already on 2; average p95 up to 0.39 s. A real, mild reactive-lag effect.
- **hpa-r1, row by row:** 10:30:45–10:31:15 p95 0.83 s at 1.4 req/s, 1 pod, CPU 0.12 (idle: outside noise); 10:33:30–10:34:15 1 pod at 3.7 req/s, p95 up to 0.76 (genuine lag before the 2nd pod); 10:36:15–10:37:00 2 pods at 6 req/s (3 per pod, CPU 0.55 of 1.0, calibrated as safe), p95 0.95.
- **current-r1:** from 10:16:15 p95 1.4–2.0 s on 2 pods with CPU about half the limit; still 1.8 s at 10:19 with 3 pods and 3.8 req/s. More pods did not help, so the pods were not the bottleneck.
- The two big failures ran back to back early in the batch (10:08–10:41); the 6 reactive runs after noon had no slow second. Likely an outside disturbance on the server or the laptop that morning. Runs kept (not removed after seeing results), reported with this explanation.

## Batch 2026-12-22/23 (night): replaying Sat 21 Nov, rounds r6–r13 × (ml, yesterday, current, hpa)

- Started 23:20 with `-Rounds 10 -FirstRound 6`, same folder; morning log saved as `batch-r1-5.log`. `-Rounds` is the number of rounds, so this meant r6–r15; stopped by hand after hpa-r13 (09:24) so every strategy has 13 runs. HPA re-applied by hand.
- ml-r6: `EXPORT FAILED` (likely the port-forward not ready after 5 s on the first run). The run itself was fine; exported by hand from Prometheus (window 23:24–23:38, from start-at 23:20:41 + 180 s): avg p95 0.24, max 0.26, 0 slow, 24.0 pod-min, 2 pods. Added to `batch-results.txt`.

All 13 runs (r1–r13):

| Strategy | runs | avg p95 | max p95 | slow secs | pod-min |
|---|---|---|---|---|---|
| hpa | 13 | 0.27 (0.24–0.39) | 0.54 (0.25–1.97) | 18 (0–165) | 24.4 (23.0–27.0) |
| current | 13 | 0.28 (0.24–0.68) | 0.49 (0.26–2.04) | 20 (0–240) | 26.3 (25.5–27.5) |
| yesterday | 13 | 0.25 (0.24–0.30) | 0.40 (0.25–0.96) | 10 (0–60) | 23.8 (23.5–24.0) |
| ml | 13 | 0.25 (0.24–0.25) | 0.31 (0.25–0.42) | 0 (0–0) | 24.3 (24.0–25.0) |

Medians and Mann–Whitney against the HPA:

| Strategy | avg p95 | max p95 | slow secs | pod-min |
|---|---|---|---|---|
| hpa | 0.25 | 0.35 | 0 | 24.0 |
| current | 0.25 (p=0.720) | 0.32 (p=0.878) | 0 (p=0.655) | 26.0 (p=0.001) |
| yesterday | 0.24 (p=0.473) | 0.30 (p=0.608) | 0 (p=1.000) | 24.0 (p=0.786) |
| ml | 0.24 (p=0.081) | 0.26 (p=0.137) | 0 (p=0.079) | 24.5 (p=0.463) |

- ML: no slow second in 13 runs (23 over both days), same cost as the HPA. Latency gain consistent in direction but not significant (p 0.08–0.14).
- Average p95 over the day never crosses 0.5 s for any strategy with 13 runs; reactive bumps at each rise (replayed hours ~9, 14–16, 18–20), ML lowest throughout.
- No repeat of the morning's big failures in the 8 night rounds, which supports the outside-disturbance reading.
- To fix later: give the port-forward longer before the first run's export, or retry the export once.