# Experiment log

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

- Decision: CPU request raised to 500m (= limit) so the HPA's 50% target means half of a pod's real capacity (~3 req/s); maxReplicas 4 (2 cores at full load, half of the machine)

## Homelab Run 1: Wikipedia trace, reactive HPA (new settings)

- Date and time: 2026-12-08, 17:30:28–17:42:28 (180 s warm-up at 10.7 req/s before, not measured)
- Command: `python loadgen.py --url "http://192.168.2.251:8080/work?iterations=50000" --base 10.7 --warmup 180 --trace ..\data\wikipedia_hourly.csv --trace-day 2026-11-23 --min-rps 2 --max-rps 14`
- Traffic: English Wikipedia, Mon 23 Nov 2026 (UTC), 1 hour → 30 s, scaled to 2–14 req/s
- Setup: homelab (k3s, Ethernet, swap off, performance governor); CPU request = limit = 500m; HPA 1–4 pods, 50% target; Grafana closed during the run
- Result: 6321 sent, 6321 ok, 0 failed
- Data: data/hl-run1.csv (exported 17:31–17:45)
- Summary: avg p95 0.08 s, max p95 0.12 s, 0 slow seconds, 27.5 pod-minutes, max 3 pods
- Observations: p95 0.06–0.12 s, no slow seconds. HPA never used the 4th pod: after each scale-up, pods ran at ~90–105% of their request for minutes (target 50%), because the HPA counts recently started pods as 0% CPU when scaling up (CPU initialization period). p95 rose slightly (~0.11–0.12 s) in those stretches. Pods: 2 → 1 (night) → 2 (17:37) → 3 (17:40) → 1.

## Homelab Run 2: Wikipedia trace, reactive HPA (repeat of Run 1)

- Date and time: 2026-12-08, 18:23:56–18:35:56 (180 s warm-up at 10.7 req/s before, not measured)
- Command: same as Homelab Run 1
- Setup: same as Homelab Run 1 (k3s, Ethernet, swap off, performance governor; CPU request = limit = 500m; HPA 1–4 pods, 50% target; Grafana closed)
- Result: 6321 sent, 6321 ok, 0 failed
- Summary: avg p95 0.09 s, max p95 0.16 s, 0 slow seconds, 30.2 pod-minutes, max 3 pods
- Observations: matches Run 1 closely (avg p95 0.09 vs 0.08 s). Reactive lag visible at 18:30:15–18:31:00: 1 pod facing 5.4 → 8.5 req/s (above its ~6 req/s capacity) for ~45 s; p95 peaked at 0.156 s until pods 2 and 3 arrived (18:31:15, 18:31:45). HPA

## Homelab Run 3: Wikipedia trace, reactive HPA (repeat)

- Date and time: 2026-12-10, 17:47:06–17:59:06 (180 s warm-up at 10.7 req/s before, not measured; one aborted attempt before it)
- Command: same as Homelab Run 1
- Setup: same as Homelab Run 1 (k3s, Ethernet, swap off, performance governor; CPU request = limit = 500m; HPA 1–4 pods, 50% target; Grafana closed)
- Result: 6321 sent, 6321 ok, 0 failed
- Summary (threshold 0.5 s): avg p95 0.17 s, max p95 0.98 s, 75 slow seconds, 30.0 pod-minutes, max 3 pods
- Observations: steady parts identical to Runs 1–2. Morning rise much worse: 1 pod facing 6.7 → 8.9 req/s (above its ~6 req/s capacity) for ~45 s, then 2 pods at their limit; p95 0.74–0.98 s from 17:54:15 to 17:55:00, recovered at 17:55:30 after the 3rd pod arrived. Same traffic gave 0.12 / 0.16 / 0.98 s worst p95 across the three runs: the variance is in the HPA's reaction timing during rises.
- Data: data/hl-run3.csv (exported 17:48–18:02)