import argparse
import datetime
import math
import time
from collections import deque

import httpx
import joblib
import pandas as pd
from kubernetes import client, config

RPS_QUERY = 'sum(rate(http_requests_received_total{exported_endpoint="/work"}[1m]))'


def current_rps(prometheus: str) -> float:
    """Ask Prometheus for the current total requests per second to /work."""
    response = httpx.get(f"{prometheus}/api/v1/query", params={"query": RPS_QUERY}, timeout=10)
    response.raise_for_status()
    result = response.json()["data"]["result"]
    return float(result[0]["value"][1]) if result else 0.0     # no data yet → treat as 0


def desired_pods(rps: float, per_pod: float, min_pods: int, max_pods: int) -> int:
    """Enough pods for each to get at most `per_pod` req/s, within the limits."""
    return max(min_pods, min(max_pods, math.ceil(rps / per_pod)))


class Forecaster:
    """Forecasts the views of each replayed hour, from data known before that hour."""

    def __init__(self, args):
        df = pd.read_csv(args.trace, index_col="time_utc", parse_dates=True)
        self.views = df["views"]
        self.day_start = self.views.index.get_loc(self.views.loc[args.trace_day].index[0])  # row of hour 0
        self.strategy = args.strategy
        self.min_rps, self.max_rps = args.min_rps, args.max_rps
        self.low, self.high = args.view_low, args.view_high
        if self.strategy == "ml":
            saved = joblib.load(args.model)
            self.model, self.columns = saved["model"], saved["columns"]

    def to_rps(self, views: float) -> float:
        """The fixed ruler: views/hour → req/s (same as the generator)."""
        return self.min_rps + (views - self.low) / (self.high - self.low) * (self.max_rps - self.min_rps)

    def views_for(self, hour: int) -> float:
        """Forecast views for hour `hour` (0–23) of the replayed day."""
        row = self.day_start + hour
        past = lambda k: self.views.iloc[row - k]           # value k hours before the target hour
        if self.strategy == "yesterday":
            return past(24)
        # ml: only hours that are fully over when we decide (hour-1 is still playing)
        when = self.views.index[row]
        inputs = {"lag_2": past(2), "lag_3": past(3), "lag_4": past(4),
                  "lag_24": past(24), "lag_168": past(168),
                  "hour": when.hour, "weekday": when.day_of_week}
        return float(self.model.predict(pd.DataFrame([inputs])[self.columns])[0])


def main() -> None:
    parser = argparse.ArgumentParser(description="Scaler: sets the Deployment's pod count")
    parser.add_argument("--prometheus", default="http://localhost:9090", help="needs the port-forward")
    parser.add_argument("--context", default="homelab", help="kubeconfig context to act on")
    parser.add_argument("--namespace", default="default")
    parser.add_argument("--deployment", default="flagship-api")
    parser.add_argument("--per-pod", type=float, default=3, help="target req/s per pod")
    parser.add_argument("--min-pods", type=int, default=1)
    parser.add_argument("--max-pods", type=int, default=4)
    parser.add_argument("--interval", type=float, default=15, help="seconds between decisions")
    parser.add_argument("--dry-run", action="store_true", help="only print decisions, change nothing")
    parser.add_argument("--down-window", type=float, default=60, help="seconds of lower demand before scaling down (like the HPA)")
    # Forecasting
    parser.add_argument("--strategy", choices=["current", "yesterday", "ml"], default="current",
                        help="current: react to measured traffic; yesterday/ml: forecast the next replayed hour")
    parser.add_argument("--start-at", help='same clock time as the generator, e.g. "15:40:00" (needed for forecasts)')
    parser.add_argument("--warmup", type=float, default=180, help="same as the generator's --warmup")
    parser.add_argument("--seconds-per-hour", type=float, default=30, help="same as the generator")
    parser.add_argument("--lead", type=float, default=15, help="seconds before each replayed hour to act")
    parser.add_argument("--trace", default="../data/wikipedia_hourly.csv")
    parser.add_argument("--trace-day", default="2026-11-23")
    parser.add_argument("--min-rps", type=float, default=1)
    parser.add_argument("--max-rps", type=float, default=8)
    parser.add_argument("--view-low", type=float, default=5230927)
    parser.add_argument("--view-high", type=float, default=10243932)
    parser.add_argument("--model", help="default: ../forecasting/model-<trace-day>.joblib")
    args = parser.parse_args()
    args.model = args.model or f"../forecasting/model-{args.trace_day}.joblib"

    forecaster = None
    if args.strategy != "current":
        if not args.start_at:
            raise SystemExit("--start-at is needed for forecasts")
        forecaster = Forecaster(args)
        start_at = datetime.datetime.combine(
            datetime.date.today(), datetime.time.fromisoformat(args.start_at)).timestamp()
        replay_start = start_at + args.warmup
        print(f"strategy '{args.strategy}', replay starts at "
              f"{time.strftime('%H:%M:%S', time.localtime(replay_start))}, lead {args.lead:.0f}s")

    config.load_kube_config(context=args.context)    # same credentials as kubectl, pinned to homelab
    apps = client.AppsV1Api()

    print(f"scaler on context '{args.context}', {args.per_pod} req/s per pod, "
          f"{args.min_pods}-{args.max_pods} pods{' (DRY RUN)' if args.dry_run else ''}")
    next_tick = time.time()
    if forecaster:
        # Decide on the replay's own beat, so each decision falls exactly --lead seconds before an hour.
        next_tick = replay_start + math.ceil((next_tick - replay_start) / args.interval) * args.interval
        time.sleep(max(0, next_tick - time.time()))
    recent = deque()    # (time, desired) decisions from the last --down-window seconds
    rps = 0.0           # last good Prometheus reading
    # Start the scale-down window from the pods we already have (like the HPA),
    # so the scaler doesn't drop pods before the traffic has even started.
    recent.append((time.time(), apps.read_namespaced_deployment_scale(
        args.deployment, args.namespace).spec.replicas))
    while True:
        into_replay = time.time() - replay_start if forecaster else 0    # negative during the warm-up
        try:
            rps = current_rps(args.prometheus)
        except httpx.HTTPError as error:              # e.g. port-forward dropped: keep going
            print(f"prometheus unreachable ({error}); keeping last reading {rps:.2f}")
        label = "now"
        plan_rps = rps                                     # 'current' strategy, and after the replay
        if forecaster:
            # +0.5 s: a tick that wakes a few ms early still counts as on the hour's mark
            hour = math.floor((into_replay + args.lead + 0.5) / args.seconds_per_hour)
            if hour < 24:
                hour = max(0, hour)                        # warm-up plays hour 0's rate
                plan_rps = forecaster.to_rps(forecaster.views_for(hour))
                label = f"h{hour:02d}"
            else:
                label = "end"                              # replay over: react to (falling) traffic
        current = apps.read_namespaced_deployment_scale(args.deployment, args.namespace).spec.replicas
        wanted = desired_pods(plan_rps, args.per_pod, args.min_pods, args.max_pods)
        now = time.time()
        recent.append((now, wanted))
        while recent[0][0] < now - args.down_window:      # forget decisions older than the window
            recent.popleft()
        desired = max(w for _, w in recent)               # never go below the highest recent need
        action = ""
        if desired != current and not args.dry_run:
            apps.patch_namespaced_deployment_scale(
                args.deployment, args.namespace, {"spec": {"replicas": desired}})
            action = "  -> scaled"
        print(f"{time.strftime('%H:%M:%S')}  {label}  plan={plan_rps:5.2f}  measured={rps:5.2f}  "
              f"pods={current}  wanted={wanted}  desired={desired}{action}")

        next_tick += args.interval
        time.sleep(max(0, next_tick - time.time()))


if __name__ == "__main__":
    main()