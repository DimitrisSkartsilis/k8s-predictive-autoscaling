# Experiment log

## Run 1: wave + spikes, reactive HPA

- Date and time: 2026-11-29, 12:43–12:53
- Command: `python loadgen.py --url "http://localhost:8080/work?iterations=50000" --base 0.5 --amplitude 1.5 --period 300 --spike-every 240 --spike-length 30 --spike-height 2 --duration 600`
- Setup: HPA 1–3 pods, target 50% CPU, scale-down window 60s; laptop 4 threads / 8 GB RAM
- Result: 870 sent, 867 ok, 3 failed
- Pods: 1 → 3 by 12:45, 2 in the trough (~12:48.5), 3 again at ~12:50, back to 1 by ~12:53.5
- Spike 1 (~12:47, wave falling): pods already at max (3); p95 jumped to ~3.7s, the worst point of the run
- Spike 2 (~12:51, wave peak): highest traffic (~2.75 req/s), pods at 3; p95 stayed ~0.5s
- Open question: why spike 1 hurt more than spike 2; check in repeat runs
- Screenshot: run1-spikes.png