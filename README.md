# k8s-predictive-autoscaling

Diploma thesis project (ΣΗΜΜΥ ΕΜΠ), topic: resource scaling in Kubernetes.

## 1. Overview

Kubernetes' standard autoscaler, the HorizontalPodAutoscaler (HPA), is **reactive**: it adds pods only after it measures that the existing ones are busy. This project compares it with **predictive** autoscaling, where a forecast of the incoming traffic is used to add pods *before* the load arrives.

**Proposed research question:** *When does predictive autoscaling outperform reactive autoscaling in Kubernetes, and does ML-based forecasting add value over simple forecasting?*

What exists so far:

- A .NET API running on Kubernetes with reactive autoscaling (HPA).
- Monitoring with Prometheus and Grafana, including the API's own request and latency metrics.
- An open-loop traffic generator: synthetic patterns (wave + spikes) and replay of real Wikipedia traffic.
- Tooling to export each run to CSV and summarize it into comparable metrics.
- Baseline experiments with reactive scaling, and a diagnosis of the test environment's limits.
- An offline comparison of simple vs ML traffic forecasts on real Wikipedia data.

## 2. Architecture

```
 load generator (Python, open-loop)
        │  HTTP requests
        ▼
 Service (flagship-api:8080)  ──►  API pods (1–3)  ◄── HPA (CPU-based)
                                        │                 ▲
                              /metrics every 5s           │ CPU usage
                                        ▼                 │
                                   Prometheus        metrics-server
                                        │
                                   Grafana dashboard
                                        │
                     export_run.py → CSV → summarize_runs.py
```

- **API** (`src/Api`): .NET 10 minimal API. `GET /work?iterations=N` performs N chained SHA-256 hashes (pure CPU work, stateless) to simulate expensive requests. `GET /metrics` exposes request counts and latency histograms (prometheus-net). `GET /health` backs the readiness probe.
- **Kubernetes** (`k8s/`): Deployment (CPU request 100m, limit 500m, readiness probe), LoadBalancer Service, HPA (1–3 pods, target 50% of the CPU request, 60 s scale-down window), ServiceMonitor (scrape every 5 s).
- **Monitoring**: `kube-prometheus-stack` Helm chart (Prometheus, Grafana, kube-state-metrics, node-exporter), slimmed down for an 8 GB machine.
- **Load generator** (`loadgen/loadgen.py`): open-loop, so requests are sent on schedule regardless of how fast the API answers (a slow API builds a queue, as with real users). Each request uses a new connection so the Service spreads load across pods.

## 3. Repository layout

| Path | Contents |
|---|---|
| `src/Api`, `tests/Api.Tests` | API and integration tests |
| `Dockerfile` | Multi-stage build (SDK image → ASP.NET runtime image) |
| `k8s/` | Deployment, Service, HPA, ServiceMonitor |
| `k8s/local/` | metrics-server patch for Docker Desktop |
| `k8s/monitoring/` | Helm values for the monitoring stack, exported Grafana dashboard |
| `loadgen/` | Traffic generator, run export, run summary, pod startup measurement |
| `forecasting/` | Wikipedia data download, plots, simple and ML forecasts |
| `data/` | Exported runs (`runN.csv`) and Wikipedia hourly data |
| `docs/` | Experiment log (`runs.md`) and figures |

## 4. How to run

Test environment so far: Docker Desktop's single-node Kubernetes on a Windows laptop (4 threads, 8 GB RAM).

**Build and deploy**

```powershell
docker build -t flagship-api:0.4 .

kubectl apply -f https://github.com/kubernetes-sigs/metrics-server/releases/latest/download/components.yaml
kubectl patch deployment metrics-server -n kube-system --type=json --patch-file k8s/local/metrics-server-patch.json

helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm install monitoring prometheus-community/kube-prometheus-stack -n monitoring --create-namespace -f k8s/monitoring/values.yaml

kubectl apply -f k8s/
```

**Dashboards**

```powershell
kubectl port-forward -n monitoring svc/monitoring-grafana 3000:80                       # Grafana: http://localhost:3000
kubectl port-forward -n monitoring svc/monitoring-kube-prometheus-prometheus 9090:9090  # Prometheus: http://localhost:9090
```

Import `k8s/monitoring/autoscaling-dashboard.json` in Grafana (Dashboards → New → Import).

**Generate traffic** (from `loadgen/`, after `pip install -r requirements.txt`)

```powershell
# Synthetic: sine wave + periodic spikes, 10 minutes, after a 60 s unmeasured warm-up
python loadgen.py --url "http://localhost:8080/work?iterations=50000" --base 0.5 --amplitude 1.5 --period 300 --spike-every 240 --spike-length 30 --spike-height 2 --duration 600 --warmup 60

# Replay one real Wikipedia day: 1 hour → 30 s, scaled to 0.5–2.5 req/s
python loadgen.py --url "http://localhost:8080/work?iterations=50000" --base 0.5 --warmup 60 --trace ..\data\wikipedia_hourly.csv --trace-day 2026-11-23
```

**Export and summarize a run** (needs the Prometheus port-forward; times are local)

```powershell
python export_run.py --start "2026-11-30 11:23" --end "2026-11-30 11:37" --out ..\data\run7.csv
python summarize_runs.py ..\data\run6.csv ..\data\run7.csv
```

Summary metrics per run:

- **avg / max p95**: 95th-percentile request latency, averaged over the run / at its worst moment.
- **slow secs**: time during which p95 was above 1 s. The main "how long did users suffer" metric.
- **pod-min**: pods × minutes, the resource cost.

## 5. Experiments so far

Full details for every run are in [`docs/runs.md`](docs/runs.md).

### 5.1 Baseline with synthetic traffic (reactive HPA)

Same pattern every run: a sine wave (0.5 → 2 req/s, 5-minute period) plus 30-second spikes of +2 req/s every 4 minutes, 10 minutes per run.

| Run | Conditions | Failed | avg p95 | max p95 | slow secs | pod-min |
|---|---|---|---|---|---|---|
| 1 | first run | 3 | 0.91 s | 3.70 s | 135 | 28.2 |
| 2 | repeat | 4 | 0.20 s | 0.87 s | 0 | 22.2 |
| 3 | charger plugged in, nothing else running | 4 | 0.94 s | 12.70 s | 75 | 25.2 |
| 4 | + 60 s warm-up | 7 | 0.62 s | 3.99 s | 60 | 23.2 |
| 5 | + readiness probe | excluded: VM stall, Prometheus restarted, ~2 min of missing data | | | | |
| 6 | repeat of 5 | 0 | 0.13 s | 0.21 s | 0 | 20.2 |

![Run 1 dashboard](docs/run1-spikes.png)

**Findings**

- **Reactive weakness: scale-down, then a rise.** In several runs the worst moment came when the HPA had scaled down to one pod in the trough between waves, and traffic then rose again faster than it could react.
- **Large run-to-run variance** under identical traffic: slow seconds range from 0 to 135. Much of it traces back to the test environment (section 6), so single runs are not reliable; comparisons need repeated runs.
- **When the environment is calm** (Runs 2 and 6), the reactive setup handles this pattern well.

### 5.2 Wikipedia trace replay (Run 7)

Real traffic: English Wikipedia, Monday 23 November 2026 (UTC), 1 hour compressed to 30 s, scaled to 0.5–2.5 req/s.

- 1,174 requests, **0 failures**.
- During the long morning rise, the HPA scaled 1 → 2 → 3 pods with **p95 staying at 0.25–0.40 s**: the same "scale-down, then rise" situation that hurt the synthetic runs, handled well because real traffic rises **gradually**.
- The worst stretch (p95 up to 13.7 s) coincided with a VM stall (missing data, a system pod restart) while 3 pods were already running at low CPU, so it was not caused by the scaling policy.

### 5.3 Pod startup and reaction time

- New pods become ready **6–7 s** after creation (6 measurements, `loadgen/measure_startup.py`).
- The HPA's full reaction time is therefore dominated by **detecting** the change (metrics every ~15 s, HPA loop every 15 s): roughly **20–40 s** in total.
- Implication: prediction helps when traffic changes faster than this reaction time. A predictive scaler doesn't start pods faster; it skips the detection delay.

## 6. Test environment limits

The laptop runs the cluster inside a VM shared with Windows, the editor and the browser. The cluster periodically **stalls for several seconds**: all monitoring pods fail their health checks at the same moment, and some get restarted (Run 5 lost ~2 minutes of data this way).

Pressure-stall metrics from node-exporter around one stall (share of time tasks waited for each resource):

| Resource | Normal | Around the stall |
|---|---|---|
| Memory | ~0% | up to ~2% |
| Disk I/O | ~0.5% | up to ~4% |
| **CPU** | **15–25%** | **~38% before, ~67% after** |

The VM is CPU-bound, constantly. This explains most of the run-to-run variance.

**Plan:** move the cluster to a dedicated machine (Linux, k3s, nothing else running), with the load generator and tooling on a separate machine, so measurements reflect the scaling strategy rather than the laptop.

## 7. Forecasting (offline)

**Data:** hourly page views of English Wikipedia (real users, bots excluded), 1 October – 28 November 2026, from the Wikimedia REST API (`forecasting/download_wikipedia.py`). Clear daily cycle (≈5.5–10 million views/hour), a double peak within each day, weekday differences, slow drift, and occasional unexpected spikes.

![Wikipedia hourly traffic](docs/wikipedia_traffic.png)

**Task:** predict each hour's views one hour ahead, using only earlier hours. Test week: 22–28 November (never seen during training); training: 8 October – 21 November (1,080 hours).

| Method | MAE (million views) | MAPE |
|---|---|---|
| last hour | 0.335 | 4.7% |
| same hour yesterday | 0.272 | 3.5% |
| same hour last week | 0.470 | 6.1% |
| average of last 3 hours | 0.608 | 8.5% |
| **gradient boosting** (lags 1, 2, 3, 24, 168 h + hour + weekday) | **0.157** | **2.0%** |

![Test week forecasts](docs/forecast_test_week.png)

- The ML model cuts the error of the best simple method by about 40%.
- "Same hour yesterday" fails mostly at weekday transitions (e.g. it copies Sunday's higher peak onto Monday); the model knows the weekday.
- The model's own errors are mostly at sudden turns, where it reacts one step late.
- Caveats: one test week, and one hour ahead only. A scaler needs as much lead time as its reaction time; at longer horizons the most recent values are unavailable and accuracy will drop.

## 8. Proposed direction and next steps

**Experiment design**

- **Strategies**, in one scaler tool: reactive (HPA, baseline); predictive with a simple forecast; predictive with the ML forecast; optionally a hybrid (follow the forecast, but never below the reactive choice, as a safety net for unpredictable spikes).
- **Traffic**: real Wikipedia days, replayed.
- **Key variable: traffic steepness**, by replaying the same day at different speeds (e.g. 1 hour → 60, 30, 10 s). Expected: at gentle speeds all strategies perform similarly; at steep speeds prediction wins; ML adds value mainly on irregular days.
- **Metrics**: slow seconds, failed requests, pod-minutes; several runs per configuration, on the dedicated machine.

**Next steps**

1. Dedicated test machine (Linux + k3s), image published to a container registry.
2. Measure capacity per pod (requests per second at the CPU target), to convert a traffic forecast into a pod count.
3. Build the scaler tool with switchable strategies.
4. Forecast accuracy at longer horizons and over more test weeks.
5. Run the experiments and compare.
