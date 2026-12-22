"""Compare all runs, grouped by strategy: one table and two charts in results/.

Run from the repo root (forecasting venv: it has pandas and matplotlib):
    forecasting\\.venv\\Scripts\\python.exe analysis\\compare_runs.py                    # 23 Nov
    forecasting\\.venv\\Scripts\\python.exe analysis\\compare_runs.py --day 2026-11-28  # another day
"""
import argparse
import csv
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")                      # write image files, no window
import matplotlib.pyplot as plt
import re

import numpy as np
import pandas as pd
from scipy.stats import mannwhitneyu

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
RESULTS = ROOT / "results"
sys.path.insert(0, str(ROOT / "loadgen"))
from summarize_runs import summarize      # same metrics as summarize_runs.py  # noqa: E402

DEFAULT_DAY = "2026-11-23"
STRATEGIES = ["hpa", "current", "yesterday", "ml"]


def groups_for(day: str) -> dict:
    """Which run files belong to which strategy (paths relative to data/), for one replayed day.
    23 Nov runs live in batch-<date>/; other days in batch-<date>-day<day>/. invalid-* never matches."""
    if day == DEFAULT_DAY:
        groups = {s: [f"batch-????-??-??/{s}-r*.csv"] for s in STRATEGIES}
        groups["hpa"].insert(0, "hpa-baseline-2026-12-13/hl-run*.csv")
        return groups
    return {s: [f"batch-*-day{day}/{s}-r*.csv"] for s in STRATEGIES}


THRESHOLD = 0.5                            # p95 seconds counted as slow

# Per-run metrics from summarize(), and the names used in the table
METRICS = {
    "avg_p95_s":   "typical latency, avg p95 (s)",
    "max_p95_s":   "worst latency, max p95 (s)",
    "slow_secs":   f"slow seconds (p95 > {THRESHOLD} s)",
    "pod_minutes": "cost, pod-minutes",
}

# The replayed traffic: same ruler as the generator (loadgen/day_settings.py)
MIN_RPS, MAX_RPS = 1, 8
SECONDS_PER_HOUR = 30
DAY = DEFAULT_DAY                          # set from --day in main()


def trace_rates() -> np.ndarray:
    """The 24 hourly req/s the generator plays: the ruler comes from the 7 days before the day."""
    df = pd.read_csv(DATA / "wikipedia_hourly.csv")
    dates = df["time_utc"].str[:10]
    before = pd.date_range(end=pd.Timestamp(DAY) - pd.Timedelta(days=1), periods=7).strftime("%Y-%m-%d")
    week = df.loc[dates.isin(before), "views"]
    views = df.loc[dates == DAY, "views"].to_numpy(float)
    low, high = week.min(), week.max()
    return MIN_RPS + (views - low) / (high - low) * (MAX_RPS - MIN_RPS)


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


def natural_key(path: Path):
    """Sort run files so r6 comes before r10 (numbers compared as numbers)."""
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", str(path))]


def compare_with_hpa(per_run: dict) -> list[dict]:
    """For each strategy and metric: the median, and the Mann-Whitney p-value against the HPA.
    Mann-Whitney compares two groups of runs without assuming bell curves; one odd run moves it little."""
    rows = []
    for strategy, runs in per_run.items():
        row = {"strategy": strategy, "runs": len(runs)}
        for key, label in METRICS.items():
            values = [r[key] for r in runs]
            row[f"{label}: median"] = float(np.median(values))
            if strategy != "hpa" and "hpa" in per_run:
                base = [r[key] for r in per_run["hpa"]]
                row[f"{label}: p"] = (1.0 if len(set(values + base)) == 1     # all equal: no difference
                                      else mannwhitneyu(values, base, alternative="two-sided").pvalue)
        rows.append(row)
    return rows


def stats_lines(stats: list[dict]) -> list[str]:
    """Markdown table: median per metric, with the p-value against the HPA (* when p < 0.05)."""
    cols = list(METRICS.values())
    fmt = dict(zip(cols, ["{:.2f}", "{:.2f}", "{:.0f}", "{:.1f}"]))
    lines = ["| strategy | runs | " + " | ".join(cols) + " |", "|---|---|" + "---|" * len(cols)]
    for r in stats:
        cells = []
        for c in cols:
            cell = fmt[c].format(r[f"{c}: median"])
            if f"{c}: p" in r:
                p = r[f"{c}: p"]
                cell += f" (p={p:.3f}{'*' if p < 0.05 else ''})"
            cells.append(cell)
        lines.append(f"| {r['strategy']} | {r['runs']} | " + " | ".join(cells) + " |")
    return lines


def write_report(df: pd.DataFrame, run_names: dict, stats: list[dict]) -> None:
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
    stat_head = '<th>strategy</th><th>runs</th>' + "".join(
        f'<th style="background:{c}">{label}</th>' for label, c in zip(labels, GROUP_COLOURS))
    stat_body = ""
    for r in stats:
        cells = ""
        for label, c, f in zip(labels, GROUP_COLOURS, fmt):
            cell = f.format(r[f"{label}: median"])
            if f"{label}: p" in r:
                p = r[f"{label}: p"]
                cell += f" <small>(p={p:.3f})</small>" if p >= 0.05 else f" <b><small>(p={p:.3f})</small></b>"
            cells += f'<td style="background:{c}">{cell}</td>'
        stat_body += f"<tr><td><b>{r['strategy']}</b></td><td>{r['runs']}</td>{cells}</tr>\n"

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
<h1>Autoscaling results: {DAY} replay</h1>
<p class="note">Generated {pd.Timestamp.now():%Y-%m-%d %H:%M}. Lower is better in every column.
Slow = p95 above {THRESHOLD} s. Pod-minutes = pods \u00d7 minutes over the run.</p>
<table><tr>{head1}</tr><tr>{head2}</tr>
{body}</table>
<h2>Compared with the HPA</h2>
<p class="note">Median of the runs. p = Mann-Whitney two-sided test of each strategy's runs against the HPA's runs;
bold when p &lt; 0.05 (the difference is unlikely to be chance).</p>
<table><tr>{stat_head}</tr>
{stat_body}</table>
<h2>Latency over the day</h2><img src="p95.png" alt="p95 latency per strategy">
<h2>Pods over the day</h2><img src="pods.png" alt="pods per strategy, traffic in grey">
<h2>Runs included</h2><ul>{runs}</ul>
</body></html>"""
    (RESULTS / "report.html").write_text(html, encoding="utf-8")


def main() -> None:
    global DAY, RESULTS
    parser = argparse.ArgumentParser(description="Compare all runs of one replayed day")
    parser.add_argument("--day", default=DEFAULT_DAY, help='replayed day, e.g. "2026-11-28"')
    DAY = parser.parse_args().day
    if DAY != DEFAULT_DAY:
        RESULTS = RESULTS / f"day-{DAY}"         # other days get their own results folder
    RESULTS.mkdir(parents=True, exist_ok=True)
    rates = trace_rates()
    grid = np.arange(0, 24.01, 0.25)        # common time axis: every quarter of a replayed hour
    table, curves, run_names, per_run = [], {}, {}, {}

    for strategy, patterns in groups_for(DAY).items():
        files = sorted({f for p in patterns for f in DATA.glob(p)}, key=natural_key)
        if not files:
            continue
        runs = [summarize(str(f), THRESHOLD) for f in files]
        per_run[strategy] = runs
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
    stats = compare_with_hpa(per_run)
    note = (f"\nMean of the runs, with (best run–worst run) in brackets. "
            f"Slow = p95 above {THRESHOLD} s.\n")
    (RESULTS / "summary.md").write_text(
        "\n".join(lines) + "\n" + note + "\n## Compared with the HPA\n\n" + "\n".join(stats_lines(stats))
        + "\n\nMedian of the runs; p = Mann-Whitney two-sided test against the HPA's runs. "
          "* = p < 0.05: unlikely to be chance.\n", encoding="utf-8")
    print("\n" + "\n".join(lines) + "\n\nCompared with the HPA (median, p-value):\n" + "\n".join(stats_lines(stats)))

    # Chart 1: latency over the day
    fig, ax = plt.subplots(figsize=(11, 4.5))
    for strategy, (p95, _) in curves.items():
        ax.plot(grid, p95, label=strategy, linewidth=1.8)
    ax.axhline(THRESHOLD, color="grey", linestyle=":", linewidth=1, label=f"slow ({THRESHOLD} s)")
    ax.set(xlabel=f"replayed hour of {DAY}", ylabel="p95 latency (s), average of runs",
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
    ax.set(xlabel=f"replayed hour of {DAY}", ylabel="pods, average of runs",
           title="Pods over the replayed day (grey: traffic)", xlim=(0, 24), ylim=(0, 4.5))
    ax.legend(loc="upper left")
    fig.tight_layout()
    fig.savefig(RESULTS / "pods.png", dpi=120)

    write_report(df, run_names, stats)
    print(f"\nWritten: {RESULTS / 'summary.md'}, summary.csv, p95.png, pods.png, report.html")


if __name__ == "__main__":
    main()