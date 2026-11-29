import argparse
import csv
import math
import statistics
from datetime import datetime
from pathlib import Path

TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


def num(value: str) -> float | None:
    """CSV cell -> number, or None for empty cells and 'nan'."""
    if value in ("", None):
        return None
    x = float(value)
    return None if math.isnan(x) else x


def summarize(path: str, threshold: float) -> dict:
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))

    # Seconds between rows (15 by default), read from the first two timestamps.
    step = (datetime.strptime(rows[1]["time"], TIME_FORMAT)
            - datetime.strptime(rows[0]["time"], TIME_FORMAT)).total_seconds()

    # Latency only means something while there is traffic.
    p95 = [num(r["p95_seconds"]) for r in rows if (num(r["rps"]) or 0) > 0]
    p95 = [v for v in p95 if v is not None]
    pods = [num(r["pods"]) for r in rows if num(r["pods"]) is not None]

    return {
        "run": Path(path).stem,                                  # file name without .csv
        "avg_p95_s": statistics.mean(p95),
        "max_p95_s": max(p95),
        "slow_secs": sum(step for v in p95 if v > threshold),    # time spent with p95 above the threshold
        "pod_minutes": sum(pods) * step / 60,                    # resource cost
        "max_pods": max(pods),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Summarize exported runs")
    parser.add_argument("files", nargs="+", help="run CSV files")
    parser.add_argument("--threshold", type=float, default=1.0, help="p95 seconds counted as slow")
    args = parser.parse_args()

    print(f"{'run':<8}{'avg p95':>10}{'max p95':>10}{'slow secs':>11}{'pod-min':>10}{'max pods':>10}")
    for path in args.files:
        s = summarize(path, args.threshold)
        print(f"{s['run']:<8}{s['avg_p95_s']:>10.2f}{s['max_p95_s']:>10.2f}"
              f"{s['slow_secs']:>11.0f}{s['pod_minutes']:>10.1f}{s['max_pods']:>10.0f}")