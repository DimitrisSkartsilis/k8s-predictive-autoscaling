"""Compare all runs, grouped by strategy: one table and two charts in results/.

Run from the repo root (forecasting venv: it has pandas and matplotlib):
    forecasting\\.venv\\Scripts\\python.exe analysis\\compare_runs.py
"""
import csv
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")                      # write image files, no window
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RESULTS = ROOT / "results"
sys.path.insert(0, str(ROOT / "loadgen"))
from summarize_runs import summarize      # same metrics as summarize_runs.py  # noqa: E402

# Which run files belong to which strategy (paths relative to data/). invalid-* is never matched.
GROUPS = {
    "hpa":       ["hpa-baseline-2026-12-13/hl-run*.csv", "batch-*/hpa-r*.csv"],
    "current":   ["batch-*/current-r*.csv"],
    "yesterday": ["batch-*/yesterday-r*.csv"],
    "ml":        ["batch-*/ml-r*.csv"],
}
THRESHOLD = 0.5                            # p95 seconds counted as slow

# Per-run metrics from summarize(), and the names used in the table
METRICS = {
    "avg_p95_s":   "typical latency, avg p95 (s)",
    "max_p95_s":   "worst latency, max p95 (s)",
    "slow_secs":   f"slow seconds (p95 > {THRESHOLD} s)",
    "pod_minutes": "cost, pod-minutes",
}

# The replayed traffic: same day and ruler as the generator
TRACE_DAY, MIN_RPS, MAX_RPS = "2026-11-23", 1, 8
VIEW_LOW, VIEW_HIGH = 5230927, 10243932
SECONDS_PER_HOUR = 30


def trace_rates() -> np.ndarray:
    """The 24 hourly req/s the generator plays (the fixed ruler)."""
    df = pd.read_csv(DATA / "wikipedia_hourly.csv")
    views = df.loc[df["time_utc"].str.startswith(TRACE_DAY), "views"].to_numpy(float)
    return MIN_RPS + (views - VIEW_LOW) / (VIEW_HIGH - VIEW_LOW) * (MAX_RPS - MIN_RPS)


def expected_rps(t: np.ndarray, rates: np.ndarray) -> np.ndarray:
    """What Prometheus should show t seconds into the replay: the generator's rate,
    averaged over the last minute (like rate(...[1m]))."""
    def rate_at(s):
        pos = np.clip(s / SECONDS_PER_HOUR, 0, None)
        hour = np.minimum(pos.astype(int), 23)
        nxt = np.minimum(hour + 1, 23)
        r = rates[hour] + (rates[nxt] - rates[hour]) * (pos - hour)
        r = np.where(s < 0, rates[0], r)                          # the warm-up plays hour 0's rate
        return np.where(s < 24 * SECONDS_PER_HOUR, r, 0.0)        # nothing after the day ends
    window = np.arange(-59, 1)             # the last 60 seconds
    return np.array([rate_at(x + window).mean() for x in t])


def align(run: pd.DataFrame, rates: np.ndarray) -> np.ndarray:
    """Each export starts 0-59 s after its replay. Find that offset by matching the measured
    traffic to the expected traffic, and return each row's position in replayed hours."""
    rows = np.arange(len(run)) * 15
    best = min(range(60), key=lambda o: np.nanmean(
        (run["rps"].to_numpy() - expected_rps(o + rows, rates)) ** 2))
    return (best + rows) / SECONDS_PER_HOUR


GROUP_COLOURS = ["#e8f0fe", "#fdecea", "#fef7e0", "#e6f4ea"]   # one soft colour per metric group


def write_report(df: pd.DataFrame, run_names: dict) -> None:
    """One page to open in a browser: the table with grouped, coloured headers, then the charts."""
    fmt = ["{:.2f}", "{:.2f}", "{:.0f}", "{:.1f}"]
    parts = ["mean of runs", "best run", "worst run"]
    labels = list(METRICS.values())

    head1 = '<th rowspan="2">strategy</th><th rowspan="2">runs</th>' + "".join(
        f'<th colspan="3" style="background:{c}">{label}</th>' for label, c in zip(labels, GROUP_COLOURS))
    head2 = "".join(f'<th style="background:{c}">{p}</th>' for c in GROUP_COLOURS for p in parts)
    body = ""
    for _, r in df.iterrows():
        cells = "".join(
            f'<td style="background:{c}">{f.format(r[f"{label}: {p}"])}</td>'
            for label, c, f in zip(labels, GROUP_COLOURS, fmt) for p in parts)
        body += f"<tr><td><b>{r['strategy']}</b></td><td>{r['runs']}</td>{cells}</tr>\n"
    runs = "".join(f"<li><b>{k}</b>: {', '.join(v)}</li>" for k, v in run_names.items())

    html = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>Autoscaling results</title>
<style>
  body {{ font-family: system-ui, sans-serif; max-width: 1150px; margin: 2em auto; color: #222; }}
  table {{ border-collapse: collapse; margin: 1em 0; }}
  th, td {{ border: 1px solid #ccc; padding: 6px 10px; text-align: center; }}
  th {{ font-weight: 600; }}
  img {{ width: 100%; margin: 1em 0; }}
  .note {{ color: #666; font-size: 0.9em; }}
</style></head><body>
<h1>Autoscaling results: 23 Nov replay</h1>
<p class="note">Generated {pd.Timestamp.now():%Y-%m-%d %H:%M}. Lower is better in every column.
Slow = p95 above {THRESHOLD} s. Pod-minutes = pods \u00d7 minutes over the run.</p>
<table><tr>{head1}</tr><tr>{head2}</tr>
{body}</table>
<h2>Latency over the day</h2><img src="p95.png" alt="p95 latency per strategy">
<h2>Pods over the day</h2><img src="pods.png" alt="pods per strategy, traffic in grey">
<h2>Runs included</h2><ul>{runs}</ul>
</body></html>"""
    (RESULTS / "report.html").write_text(html, encoding="utf-8")


def main() -> None:
    RESULTS.mkdir(exist_ok=True)
    rates = trace_rates()
    grid = np.arange(0, 24.01, 0.25)        # common time axis: every quarter of a replayed hour
    table, curves, run_names = [], {}, {}

    for strategy, patterns in GROUPS.items():
        files = sorted({f for p in patterns for f in DATA.glob(p)})
        if not files:
            continue
        runs = [summarize(str(f), THRESHOLD) for f in files]
        p95s, pods = [], []
        for f in files:
            run = pd.read_csv(f)
            hours = align(run, rates)
            p95s.append(np.interp(grid, hours, run["p95_seconds"].ffill().to_numpy()))
            pods.append(np.interp(grid, hours, run["pods"].to_numpy()))
        curves[strategy] = (np.mean(p95s, axis=0), np.mean(pods, axis=0))

        row = {"strategy": strategy, "runs": len(runs)}
        for key, label in METRICS.items():       # lower is better for all four
            values = [r[key] for r in runs]
            row[f"{label}: mean of runs"] = np.mean(values)
            row[f"{label}: best run"] = min(values)
            row[f"{label}: worst run"] = max(values)
        table.append(row)
        run_names[strategy] = [Path(f).stem for f in files]
        print(f"{strategy:<10} {len(runs)} runs: " + ", ".join(run_names[strategy]))

    df = pd.DataFrame(table)

    # CSV with a two-row header: each metric's name once, over its three columns
    parts = ["mean of runs", "best run", "worst run"]
    top, sub = ["strategy", "runs"], ["", ""]
    for label in METRICS.values():
        top += [label, "", ""]
        sub += parts
    with open(RESULTS / "summary.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerows([top, sub])
        for _, r in df.iterrows():
            writer.writerow([r["strategy"], r["runs"]]
                            + [r[f"{label}: {part}"] for label in METRICS.values() for part in parts])

    # Markdown table: mean (min-max)
    cols = list(METRICS.values())
    fmt = dict(zip(cols, ["{:.2f}", "{:.2f}", "{:.0f}", "{:.1f}"]))
    lines = ["| strategy | runs | " + " | ".join(cols) + " |", "|---|---|" + "---|" * len(cols)]
    for _, r in df.iterrows():
        cells = [f"{fmt[c].format(r[c + ': mean of runs'])} "
                 f"({fmt[c].format(r[c + ': best run'])}–{fmt[c].format(r[c + ': worst run'])})" for c in cols]
        lines.append(f"| {r['strategy']} | {r['runs']} | " + " | ".join(cells) + " |")
    note = (f"\nMean of the runs, with (best run–worst run) in brackets. "
            f"Slow = p95 above {THRESHOLD} s.\n")
    (RESULTS / "summary.md").write_text("\n".join(lines) + "\n" + note, encoding="utf-8")
    print("\n" + "\n".join(lines))

    # Chart 1: latency over the day
    fig, ax = plt.subplots(figsize=(11, 4.5))
    for strategy, (p95, _) in curves.items():
        ax.plot(grid, p95, label=strategy, linewidth=1.8)
    ax.axhline(THRESHOLD, color="grey", linestyle=":", linewidth=1, label=f"slow ({THRESHOLD} s)")
    ax.set(xlabel="replayed hour of 23 Nov", ylabel="p95 latency (s), average of runs",
           title="Latency over the replayed day", xlim=(0, 24))
    ax.legend()
    fig.tight_layout()
    fig.savefig(RESULTS / "p95.png", dpi=120)

    # Chart 2: pods over the day, traffic in the background
    fig, ax = plt.subplots(figsize=(11, 4.5))
    traffic = ax.twinx()
    traffic.fill_between(grid, expected_rps(grid * SECONDS_PER_HOUR, rates), color="lightgrey", alpha=0.6)
    traffic.set_ylabel("traffic (req/s)", color="grey")
    ax.set_zorder(traffic.get_zorder() + 1)
    ax.patch.set_visible(False)
    for strategy, (_, pods) in curves.items():
        ax.plot(grid, pods, label=strategy, linewidth=1.8)
    ax.set(xlabel="replayed hour of 23 Nov", ylabel="pods, average of runs",
           title="Pods over the replayed day (grey: traffic)", xlim=(0, 24), ylim=(0, 4.5))
    ax.legend(loc="upper left")
    fig.tight_layout()
    fig.savefig(RESULTS / "pods.png", dpi=120)

    write_report(df, run_names)
    print(f"\nWritten: {RESULTS / 'summary.md'}, summary.csv, p95.png, pods.png, report.html")


if __name__ == "__main__":
    main()