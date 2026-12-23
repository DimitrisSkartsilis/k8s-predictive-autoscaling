# k8s-predictive-autoscaling

Diploma thesis project (ΣΗΜΜΥ ΕΜΠ): resource scaling in Kubernetes.

**Question:** can *predictive* autoscaling (forecast the traffic, add pods before it arrives) beat Kubernetes' *reactive* HorizontalPodAutoscaler (add pods after they are busy)? And does an ML forecast beat a simple one?

**How:** replay one real day of Wikipedia traffic against a small web service, let different strategies decide the number of pods, and compare latency and cost. Everything runs from one command, and the results end up in one page: `results/report.html`.

---

## 1. Quick start

You need the cluster running (section 4) and the three Python environments (section 5). Then, from `loadgen/`:

```powershell
powershell -ExecutionPolicy Bypass -File .\run_batch.ps1
```

It first checks that everything is in place (cluster, app, environments, model) and stops with a clear message if not. Then it runs every strategy several times, unattended (about 19 minutes per run; 5 rounds × 3 strategies ≈ 4.7 hours), and builds the report at the end. Keep the laptop plugged in and awake. Each run's data, logs and a one-line summary go to `data/batch-<date>/`. Stopping it (Ctrl+C) is safe, and starting it again the same day skips finished runs.

Choose rounds and strategies (`ml`, `yesterday`, `current`, `hpa`) with options:

```powershell
powershell -ExecutionPolicy Bypass -File .\run_batch.ps1 -Rounds 3 -Strategies ml,hpa
```

**Another day:** train its model (section 5, `--day`), then add `-TraceDay`, e.g. `-TraceDay 2026-11-21 -Strategies ml,yesterday,current,hpa`. The day's ruler and warm-up rate are worked out automatically (`loadgen/day_settings.py`); its runs go to `data/batch-<date>-day<D>/` and its report to `results/day-<D>/` (`compare_runs.py --day <D>`).

When it ends, open the report (from the repo root): `start results\report.html`. To rebuild it at any time, even mid-batch: `forecasting\.venv\Scripts\python.exe analysis\compare_runs.py`.

`report.html` shows, per strategy: a table (mean of runs, best and worst run) and two charts of the replayed day (latency, and pods with the traffic behind it). The same table is in `results/summary.md` and `summary.csv`.

---

## 2. How it works, in plain words

**The app.** A tiny .NET web service whose `/work` endpoint burns a fixed amount of CPU per request (100,000 SHA-256 hashes ≈ 0.083 s). Only *how many requests arrive* and *how many pods share them* matter. One pod handles about 4 req/s; the whole server about 7.

**The traffic.** `loadgen/loadgen.py` replays the hourly English Wikipedia traffic of **23 Nov 2026**, each hour squeezed into **30 s** (the day takes 12 minutes). It sends requests on schedule whatever the app does (open-loop), like real users.

- **The ruler** converts Wikipedia views/hour to req/s: the quietest hour of the *previous week* → 1 req/s, the busiest → 8 req/s. Using the previous week, not the day itself, means the day's peak isn't known in advance. 23 Nov becomes 1.5 → 6.3 req/s.
- **The warm-up:** 3 unmeasured minutes at the day's starting rate (4.95 req/s), so pods are warm and the run starts settled.
- **Start at 3 pods:** every run starts from 3 ready pods, so the warm-up can't overload a single pod.

**Who decides the number of pods** (one at a time, never two):

| Strategy | Type | Decides from |
|---|---|---|
| `hpa` | reactive | Kubernetes' HPA: CPU above 50% of the request → more pods |
| `current` | reactive | measured req/s ÷ 3 per pod (`scaler/scaler.py`) |
| `yesterday` | predictive | same hour of the previous day |
| `ml` | predictive | a gradient-boosting model (`forecasting/train_model.py`) |

The predictive strategies act **15 s before each replayed hour** (30 real minutes), so new pods are ready and warm when the traffic comes. All aim for 3 req/s per pod and scale down only after 60 s, so they differ only in *when* they add pods. The generator and the scaler share a start time (`--start-at`), so the scaler always knows which hour is next.

**What we measure** (per run, every 15 s, from Prometheus):

| Metric | Meaning |
|---|---|
| typical latency (avg p95) | 95% of requests were faster than this, averaged over the run |
| worst latency (max p95) | the worst moment of the run |
| slow seconds | time with p95 above 0.5 s (about 2× normal) |
| cost (pod-minutes) | pods × minutes |

---

## 3. Architecture

```
 LAPTOP (Windows)                                 SERVER 192.168.2.251 (Ubuntu + k3s)
 loadgen.py ──── HTTP :8080 ──────────────────►  Service ─► API pods (1–4)
 scaler.py  ──── Kubernetes API :6443 ─────────►  Deployment ◄── HPA (when not using our scaler)
 run_batch.ps1   (sets pods, HPA on/off)           ▲
 export_run.py ◄─ port-forward :9090 ──────────  Prometheus ◄── scrapes /metrics every 5 s
 compare_runs.py → results/report.html            Grafana
```

The server is a dedicated small PC (Pentium G4600, 2 cores / 4 threads, 7.6 GB), running only the app and the monitoring. Remote access over Tailscale (use it for checks; measured runs from home).

---

## 4. Repository layout

| Path | Contents |
|---|---|
| `src/Api`, `tests/Api.Tests` | the .NET API and its tests |
| `Dockerfile` | image build (published as `ghcr.io/dimitrisskartsilis/flagship-api:0.4`) |
| `k8s/` | Deployment (CPU request = limit = 500m, readiness probe), Service, HPA (1–4 pods, 50%), ServiceMonitor |
| `k8s/monitoring/` | Helm values for Prometheus/Grafana, Grafana dashboard |
| `loadgen/` | traffic generator, `run_batch.ps1`, `calibrate.ps1`, export and summary scripts |
| `scaler/` | our scaler (`current`, `yesterday`, `ml`) |
| `forecasting/` | Wikipedia data download, forecast experiments, `train_model.py` → `model.joblib` |
| `analysis/` | `compare_runs.py`: table, charts, `report.html` |
| `data/` | `wikipedia_hourly.csv`, and the runs in folders (see `docs/runs.md`) |
| `results/` | output of `compare_runs.py` |
| `docs/` | experiment log (`runs.md`) and figures |

---

## 5. One-time setup

**You need:** a Linux server on your network (here Ubuntu Server 24.04 at `192.168.2.251`), and a Windows laptop with git, Python 3.12, [kubectl](https://kubernetes.io/docs/tasks/tools/) and [Helm](https://helm.sh/docs/intro/install/).

> **Different server address?** Replace `192.168.2.251` in: the k3s install command and kubeconfig below, the `$server` line of `loadgen/run_batch.ps1`, the `$url` line of `loadgen/calibrate.ps1`, and the commands in section 6.

**Server:** install k3s.

```bash
curl -sfL https://get.k3s.io | sh -s - --tls-san 192.168.2.251 --disable traefik
sudo cat /etc/rancher/k3s/k3s.yaml        # copy this output for the next step
```

**Laptop:** give kubectl access to the server, as a context named `homelab` (the scaler only acts on that context).

1. Paste the output into a new file `%USERPROFILE%\.kube\homelab.yaml`.
2. In that file, replace `127.0.0.1` with the server's address, and every `default` with `homelab`.
3. Merge it into your kubectl config and switch to it:

```powershell
$env:KUBECONFIG = "$HOME\.kube\config;$HOME\.kube\homelab.yaml"
kubectl config view --flatten | Out-File -Encoding ascii "$HOME\.kube\merged"
Move-Item -Force "$HOME\.kube\merged" "$HOME\.kube\config"
Remove-Item Env:KUBECONFIG
kubectl config use-context homelab
kubectl get nodes                          # should list the server, Ready
```

**Cluster contents** (from the laptop, repo root):

```powershell
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm install monitoring prometheus-community/kube-prometheus-stack -n monitoring --create-namespace -f k8s/monitoring/values.yaml
kubectl apply -f k8s/
```

**Python environments** (one per folder, Python 3.12):

```powershell
cd loadgen;     python -m venv .venv; .\.venv\Scripts\pip install httpx; cd ..
cd scaler;      python -m venv .venv; .\.venv\Scripts\pip install httpx kubernetes pandas scikit-learn==1.9.1; cd ..
cd forecasting; python -m venv .venv; .\.venv\Scripts\pip install pandas matplotlib scikit-learn==1.9.1; cd ..
```

The scikit-learn version must be the same in `scaler` and `forecasting` (the model is saved by one and loaded by the other).

**The forecast model**, once per replayed day:

```powershell
cd forecasting; .\.venv\Scripts\python train_model.py --day 2026-11-23
```

It trains on all data *before* that day (the replayed day is never seen) and saves `model-2026-11-23.joblib`.

---

## 6. Running pieces by hand

Useful for checks; the batch does all of this for you.

```powershell
# Prometheus (needed by the scaler and the export), in its own terminal
kubectl port-forward -n monitoring svc/monitoring-kube-prometheus-prometheus 9090:9090

# One run with our scaler: same --start-at (about 1 minute ahead) in both
kubectl delete hpa flagship-api
kubectl scale deployment flagship-api --replicas=3
cd scaler;  python scaler.py --strategy ml --start-at "16:40:00"            # add --dry-run to change nothing
cd loadgen; python loadgen.py --url "http://192.168.2.251:8080/work?iterations=100000" --base 4.95 --warmup 180 --trace ..\data\wikipedia_hourly.csv --trace-day 2026-11-23 --min-rps 1 --max-rps 8 --view-low 5230927 --view-high 10243932 --start-at "16:40:00"

# Export and summarize (start = replay start rounded up to the minute, +14 min)
python export_run.py --start "2026-12-21 16:44" --end "2026-12-21 16:58" --out ..\data\my-run.csv
python summarize_runs.py ..\data\my-run.csv --threshold 0.5
```

`loadgen\calibrate.ps1` re-measures the capacity limits (one pod alone, then three pods) in about 27 minutes.

---

## 7. Results so far
 
**Monday 23 Nov, 10 runs per strategy** (`results/report.html`; mean of runs, best–worst run in brackets; lower is better):
 
| Strategy | Runs | typical latency (avg p95) | worst latency (max p95) | slow seconds | pod-minutes |
|---|---|---|---|---|---|
| hpa | 10 | 0.25 s (0.24–0.30) | 0.37 s (0.25–0.71) | 12 (0–75) | 25.7 (24.0–28.8) |
| current | 10 | 0.25 s (0.24–0.29) | 0.41 s (0.25–0.80) | 6 (0–60) | 26.4 (26.0–27.0) |
| yesterday | 10 | 0.25 s (0.24–0.33) | 0.41 s (0.25–1.30) | 6 (0–60) | 28.9 (28.5–29.0) |
| ml | 10 | 0.24 s (0.24–0.25) | 0.29 s (0.25–0.37) | 0 (0–0) | 29.2 (29.0–29.5) |
 
- **ml** is the only strategy with no slow minute in any run, and has the lowest worst-case latency (median 0.25 s vs 0.29 s for the HPA, Mann–Whitney p = 0.045: significant, just). It costs more: ~29 pod-minutes vs ~25 for the HPA (p < 0.001), because it adds pods early and holds a 3rd pod through the evening.
- **yesterday** costs as much as ML but is late at Monday's morning rise (it copies Sunday). **current** and the **HPA** are cheap; their latency differences from each other are not significant.
- The few slow minutes (with enough pods running) are short server hiccups, stretched to 60 s by the 1-minute p95 window; they hit every strategy except ML, possibly because ML's spare pod absorbs them.
 
**Saturday 21 Nov, 13 runs per strategy** (`results/day-2026-11-21/report.html`):
 
| Strategy | Runs | typical latency (avg p95) | worst latency (max p95) | slow seconds | pod-minutes |
|---|---|---|---|---|---|
| hpa | 13 | 0.27 s (0.24–0.39) | 0.54 s (0.25–1.97) | 18 (0–165) | 24.4 (23.0–27.0) |
| current | 13 | 0.28 s (0.24–0.68) | 0.49 s (0.26–2.04) | 20 (0–240) | 26.3 (25.5–27.5) |
| yesterday | 13 | 0.25 s (0.24–0.30) | 0.40 s (0.25–0.96) | 10 (0–60) | 23.8 (23.5–24.0) |
| ml | 13 | 0.25 s (0.24–0.25) | 0.31 s (0.25–0.42) | 0 (0–0) | 24.3 (24.0–25.0) |
 
- **ml** again has no slow second in any run (23 runs over two days), and here at the **same cost as the HPA** (median 24.5 vs 24.0 pod-minutes, p = 0.46): Saturday's peak fits on 2 pods, so it never holds a 3rd.
- ML's better latency is a trend, not yet significant: worst latency median 0.26 vs 0.35 s (p = 0.14), slow seconds p = 0.08. Only `current`'s higher cost is significant (p = 0.001).
- The reactive strategies lag at each rise (1 pod while ML has 2 at the late-morning climb). The two big failures (hpa-r1, current-r1, first morning batch) happened with pods far from their CPU limit and did not clear with more pods; the 8 night rounds had no such failure, so they look like an outside disturbance. They are kept and explained in `docs/runs-detailed.md`.
 
**Summary across both days:** on Monday ML gives a significantly lower worst latency (p = 0.045) for ~14% more pods; on Saturday it costs the same as the HPA and is never slow, but the latency gain is not significant.