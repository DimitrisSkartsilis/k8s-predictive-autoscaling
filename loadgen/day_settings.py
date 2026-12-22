"""Ruler and warm-up rate for a replayed day.

The ruler maps the quietest and busiest hour of the 7 days *before* the replayed day
to --min-rps and --max-rps (so the day's own peak isn't known in advance).
The warm-up rate is the day's first hour on that ruler.
Prints one line:  <view-low> <view-high> <warm-up req/s>
"""
import argparse
import csv
from datetime import date, timedelta

parser = argparse.ArgumentParser(description="Ruler and warm-up rate for a replayed day")
parser.add_argument("--day", required=True, help='e.g. "2026-11-23"')
parser.add_argument("--trace", default="../data/wikipedia_hourly.csv")
parser.add_argument("--min-rps", type=float, default=1)
parser.add_argument("--max-rps", type=float, default=8)
args = parser.parse_args()

day = date.fromisoformat(args.day)
week = {(day - timedelta(days=i)).isoformat() for i in range(1, 8)}
with open(args.trace, newline="") as f:
    rows = [(r["time_utc"][:10], float(r["views"])) for r in csv.DictReader(f)]
before = [v for d, v in rows if d in week]
today = [v for d, v in rows if d == args.day]
if len(before) != 168 or len(today) != 24:
    raise SystemExit(f"{args.day}: need 7 full days before it and the day itself in the data "
                     f"(found {len(before)} of 168 and {len(today)} of 24 hours)")

low, high = min(before), max(before)
warmup = args.min_rps + (today[0] - low) / (high - low) * (args.max_rps - args.min_rps)
print(f"{low:.0f} {high:.0f} {warmup:.2f}")
