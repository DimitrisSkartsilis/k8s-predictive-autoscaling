import argparse
import math
import time
from collections import deque

import httpx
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
    args = parser.parse_args()

    config.load_kube_config(context=args.context)    # same credentials as kubectl, pinned to homelab
    apps = client.AppsV1Api()

    print(f"scaler on context '{args.context}', {args.per_pod} req/s per pod, "
          f"{args.min_pods}-{args.max_pods} pods{' (DRY RUN)' if args.dry_run else ''}")
    next_tick = time.monotonic()
    recent = deque()    # (time, desired) decisions from the last --down-window seconds
    while True:
        rps = current_rps(args.prometheus)
        current = apps.read_namespaced_deployment_scale(args.deployment, args.namespace).spec.replicas
        wanted = desired_pods(rps, args.per_pod, args.min_pods, args.max_pods)
        now = time.monotonic()
        recent.append((now, wanted))
        while recent[0][0] < now - args.down_window:      # forget decisions older than the window
            recent.popleft()
        desired = max(w for _, w in recent)               # never go below the highest recent need
        action = ""
        if desired != current and not args.dry_run:
            apps.patch_namespaced_deployment_scale(
                args.deployment, args.namespace, {"spec": {"replicas": desired}})
            action = "  → scaled"
        print(f"{time.strftime('%H:%M:%S')}  rps={rps:5.2f}  pods={current}  "f"wanted={wanted}  desired={desired}{action}")

        next_tick += args.interval
        time.sleep(max(0, next_tick - time.monotonic()))


if __name__ == "__main__":
    main()