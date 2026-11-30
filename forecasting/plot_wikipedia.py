import matplotlib.pyplot as plt
import pandas as pd

# Read the CSV into a DataFrame (a table), using time_utc as the index (row labels), parsed as dates.
df = pd.read_csv("../data/wikipedia_hourly.csv", index_col="time_utc", parse_dates=True)

print(df.head())          # first 5 rows
print(df.describe())      # count, mean, min, max, etc.

fig, (top, bottom) = plt.subplots(2, 1, figsize=(14, 8))

# Top: the whole two months.
top.plot(df.index, df["views"] / 1e6)
top.set_title("English Wikipedia, hourly page views (all of Oct–Nov 2026)")
top.set_ylabel("million views / hour")

# Bottom: one week, to see the daily cycle up close.
week = df.loc["2026-11-02":"2026-11-08"]          # Monday to Sunday
bottom.plot(week.index, week["views"] / 1e6)
bottom.set_title("One week: Mon 2 Nov – Sun 8 Nov (UTC)")
bottom.set_ylabel("million views / hour")

plt.tight_layout()
plt.savefig("../docs/wikipedia_traffic.png", dpi=120)
plt.show()