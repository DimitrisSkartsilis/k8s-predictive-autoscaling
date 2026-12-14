import argparse
import asyncio
import csv
import datetime
import math
import time

import httpx


def target_rps(elapsed: float, base: float, amplitude: float, period: float) -> float:
    """Requests per second at this moment: base plus a smooth wave."""
    wave = (1 - math.cos(2 * math.pi * elapsed / period)) / 2   # goes 0 → 1 → 0 over one period
    return base + amplitude * wave


def spike_rps(elapsed: float, every: float, length: float, height: float) -> float:
    """Extra requests per second during a spike; 0 outside spikes."""
    if height == 0 or elapsed < every:          # no spikes configured, or before the first one
        return 0
    in_spike = (elapsed % every) < length       # the first `length` seconds of each interval
    return height if in_spike else 0


def load_trace(path: str, day: str, min_rps: float, max_rps: float,
               view_low: float | None = None, view_high: float | None = None) -> list[float]:
    """Read one day's 24 hourly views and scale them to [min_rps, max_rps]."""
    with open(path, newline="") as f:
        views = [float(row["views"]) for row in csv.DictReader(f) if row["time_utc"].startswith(day)]
    if len(views) != 24:
        raise SystemExit(f"expected 24 hours for {day}, found {len(views)}")
    low = view_low if view_low is not None else min(views)      # fixed reference, or the day's own
    high = view_high if view_high is not None else max(views)
    return [min_rps + (v - low) / (high - low) * (max_rps - min_rps) for v in views]


def trace_rps(elapsed: float, trace: list[float], seconds_per_hour: float) -> float:
    """Rate at this moment: interpolate between the current hour and the next."""
    position = elapsed / seconds_per_hour           # e.g. 2.5 = halfway through hour 2
    hour = min(int(position), len(trace) - 1)
    next_hour = min(hour + 1, len(trace) - 1)
    fraction = position - hour                      # how far into this hour we are, 0 → 1
    return trace[hour] + (trace[next_hour] - trace[hour]) * fraction


async def send(client: httpx.AsyncClient, url: str, stats: dict) -> None:
    """Send one request and record whether it succeeded."""
    try:
        response = await client.get(url)
        stats["ok" if response.status_code == 200 else "failed"] += 1
    except httpx.HTTPError:
        stats["failed"] += 1


async def run(url: str, base: float, amplitude: float, period: float,
              spike_every: float, spike_length: float, spike_height: float,
              duration: float,
              trace: list[float] | None = None, seconds_per_hour: float = 30,
              begin_at: float | None = None) -> None:
    # No keep-alive: every request opens a new connection, so the Service spreads them across pods.
    limits = httpx.Limits(max_keepalive_connections=0, max_connections=None)
    stats = {"sent": 0, "ok": 0, "failed": 0}
    in_flight: set[asyncio.Task] = set()

    async with httpx.AsyncClient(timeout=30, limits=limits) as client:
        start = time.monotonic()
        if begin_at is not None:
            await asyncio.sleep(max(0, begin_at - time.time()))
            # Count time from the agreed moment: arriving late skips ahead instead of shifting the schedule.
            late = max(0, time.time() - begin_at)
            start = time.monotonic() - late
            print(time.strftime("started at %Y-%m-%d %H:%M:%S", time.localtime(begin_at))
                  + (f"  (on schedule; code ready {late:.1f}s late)" if late >= 0.05 else ""))
        else:
            print(time.strftime("started at %Y-%m-%d %H:%M:%S"))
        next_send = start
        last_report = start

        while time.monotonic() - start < duration:
            elapsed = time.monotonic() - start
            if trace:
                rate = trace_rps(elapsed, trace, seconds_per_hour)
            else:
                rate = (target_rps(elapsed, base, amplitude, period)
                        + spike_rps(elapsed, spike_every, spike_length, spike_height))

            # Fire the request without waiting for it: that's what makes it open-loop.
            task = asyncio.create_task(send(client, url, stats))
            in_flight.add(task)
            task.add_done_callback(in_flight.discard)
            stats["sent"] += 1

            # Print progress every 5 seconds.
            now = time.monotonic()
            if now - last_report >= 5:
                print(f"{now - start:6.0f}s  rate={rate:.2f}  sent={stats['sent']}  ok={stats['ok']}  "
                      f"failed={stats['failed']}  in_flight={len(in_flight)}")
                last_report = now

            # Schedule the next request 1/rate seconds after the previous one.
            next_send += 1 / rate
            await asyncio.sleep(max(0, next_send - time.monotonic()))

        await asyncio.gather(*in_flight)   # let the last requests finish
    print(f"done: {stats}")
    print(time.strftime("ended at %Y-%m-%d %H:%M:%S"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Open-loop traffic generator")
    parser.add_argument("--url", default="http://localhost:8080/work")
    parser.add_argument("--base", type=float, default=2, help="minimum requests per second")
    parser.add_argument("--amplitude", type=float, default=0, help="how much the wave adds at its peak")
    parser.add_argument("--period", type=float, default=300, help="seconds for one full wave")
    parser.add_argument("--spike-every", type=float, default=240, help="seconds between spike starts")
    parser.add_argument("--spike-length", type=float, default=30, help="seconds each spike lasts")
    parser.add_argument("--spike-height", type=float, default=0, help="extra requests per second during a spike")
    parser.add_argument("--duration", type=float, default=60, help="seconds to run")
    parser.add_argument("--warmup", type=float, default=0, help="seconds of light, unmeasured traffic before the run")
    # Trace replay
    parser.add_argument("--trace", help="CSV with time_utc,views to replay instead of the wave")
    parser.add_argument("--trace-day", help='day to replay, e.g. "2026-11-23"')
    parser.add_argument("--seconds-per-hour", type=float, default=30, help="replay speed: seconds per real hour")
    parser.add_argument("--min-rps", type=float, default=0.5, help="rate for the day's quietest hour")
    parser.add_argument("--max-rps", type=float, default=2.5, help="rate for the day's busiest hour")
    parser.add_argument("--view-low", type=float, help="views/hour mapped to --min-rps (default: the day's own min)")
    parser.add_argument("--view-high", type=float, help="views/hour mapped to --max-rps (default: the day's own max)")
    # Shared start time, so the scaler can follow the replay clock
    parser.add_argument("--start-at", help='clock time to begin, e.g. "15:40:00" (today); the replay starts --warmup seconds later')
    args = parser.parse_args()

    trace = None
    duration = args.duration
    if args.trace:
        trace = load_trace(args.trace, args.trace_day, args.min_rps, args.max_rps,
                           args.view_low, args.view_high)
        duration = len(trace) * args.seconds_per_hour                            # the whole day
        print("trace rates (req/s per hour):", " ".join(f"{r:.2f}" for r in trace))

    start_at = None
    if args.start_at:
        start_at = datetime.datetime.combine(
            datetime.date.today(), datetime.time.fromisoformat(args.start_at)).timestamp()
        if start_at <= time.time():
            raise SystemExit(f"--start-at {args.start_at} has already passed")
        replay = time.strftime("%H:%M:%S", time.localtime(start_at + args.warmup))
        print(f"waiting until {args.start_at}; replay starts at {replay}")

    if args.warmup > 0:
        print(f"warm-up: {args.warmup:.0f}s at {args.base} req/s (not part of the run)")
        # Same function, but flat traffic: no wave (amplitude 0) and no spikes (height 0).
        asyncio.run(run(args.url, args.base, 0, args.period,
                        args.spike_every, args.spike_length, 0, args.warmup,
                        begin_at=start_at))

    replay_at = start_at + args.warmup if start_at is not None else None    # the replay's agreed start
    asyncio.run(run(args.url, args.base, args.amplitude, args.period,
                    args.spike_every, args.spike_length, args.spike_height, duration,
                    trace, args.seconds_per_hour, begin_at=replay_at))