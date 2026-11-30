import csv
from datetime import datetime

import httpx

# Hourly page views of all English Wikipedia, real users only (agent "user" excludes bots).
URL = ("https://wikimedia.org/api/rest_v1/metrics/pageviews/aggregate/"
       "en.wikipedia.org/all-access/user/hourly/{start}/{end}")

# Wikimedia asks every client to identify itself, with a way to contact you.
HEADERS = {"User-Agent": "k8s-predictive-autoscaling thesis project (dimitrisska30@gmail.com)"}


def main() -> None:
    url = URL.format(start="2026100100", end="2026112823")     # format: YYYYMMDDHH, in UTC
    response = httpx.get(url, headers=HEADERS, timeout=60)
    response.raise_for_status()
    items = response.json()["items"]

    with open("../data/wikipedia_hourly.csv", "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["time_utc", "views"])
        for item in items:
            time = datetime.strptime(item["timestamp"], "%Y%m%d%H")   # e.g. "2026100100" -> 2026-10-01 00:00
            writer.writerow([time.strftime("%Y-%m-%d %H:%M"), item["views"]])

    print(f"wrote {len(items)} hours, from {items[0]['timestamp']} to {items[-1]['timestamp']}")


if __name__ == "__main__":
    main()