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