import argparse
import csv
from datetime import datetime

import httpx

PROMETHEUS = "http://localhost:9090"   # needs the port-forward running

# Column name -> PromQL query (the same four as the Grafana dashboard).
QUERIES = {
    "rps": 'sum(rate(http_requests_received_total{exported_endpoint="/work"}[1m]))',
    "p95_seconds": 'histogram_quantile(0.95, sum by (le) (rate(http_request_duration_seconds_bucket{exported_endpoint="/work"}[1m])))',
    "pods": 'kube_deployment_status_replicas{namespace="default", deployment="flagship-api"}',
        "cpu_cores": 'sum(rate(container_cpu_usage_seconds_total{namespace="default", pod=~"flagship-api-.*", container="api"}[1m]))',
}


def query_range(query: str, start: float, end: float, step: int) -> dict[int, float]:
    """Run a PromQL query over a time range; return {unix_time: value}."""
    response = httpx.get(f"{PROMETHEUS}/api/v1/query_range",
                         params={"query": query, "start": start, "end": end, "step": step})
    response.raise_for_status()                      # stop with an error if Prometheus refused
    result = response.json()["data"]["result"]
    if not result:                                   # no data in this window
        return {}
    return {int(ts): float(value) for ts, value in result[0]["values"]}


def to_unix(local_time: str) -> float:
    """'2026-11-29 12:43' (your local time) -> Unix timestamp."""
    return datetime.strptime(local_time, "%Y-%m-%d %H:%M").timestamp()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Export a run's metrics from Prometheus to CSV")
    parser.add_argument("--start", required=True, help='e.g. "2026-11-29 12:43"')
    parser.add_argument("--end", required=True, help='e.g. "2026-11-29 12:55"')
    parser.add_argument("--out", required=True, help="output CSV path")
    parser.add_argument("--step", type=int, default=15, help="seconds between rows")
    args = parser.parse_args()

    start, end = to_unix(args.start), to_unix(args.end)

    # One query per column: {column: {unix_time: value}}
    series = {name: query_range(query, start, end, args.step) for name, query in QUERIES.items()}
    times = sorted(set().union(*series.values()))      # every timestamp that appears in any column

    with open(args.out, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["time", *QUERIES])            # header: time, rps, p95_seconds, pods, cpu_cores
        for ts in times:
            row = [datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")]
            row += [series[name].get(ts, "") for name in QUERIES]   # empty cell if a column has no value then
            writer.writerow(row)

    print(f"wrote {len(times)} rows to {args.out}")