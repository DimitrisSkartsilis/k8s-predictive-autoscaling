import pandas as pd

df = pd.read_csv("../data/wikipedia_hourly.csv", index_col="time_utc", parse_dates=True)
views = df["views"]

# Each forecast is the series shifted: shift(24) puts the value from 24 hours earlier on each row.
forecasts = pd.DataFrame({
    "actual": views,
    "last hour": views.shift(1),
    "same hour yesterday": views.shift(24),
    "same hour last week": views.shift(168),
    "average of last 3 hours": views.shift(1).rolling(3).mean(),
})

# Score only on the test week: the last 7 days.
test = forecasts.loc["2026-11-22":]

print(f"Test week: {test.index[0]} to {test.index[-1]} ({len(test)} hours)\n")
print(f"{'method':<26}{'MAE (M views)':>15}{'MAPE':>9}")
for method in forecasts.columns.drop("actual"):
    error = test[method] - test["actual"]
    mae = error.abs().mean() / 1e6                          # average miss, in millions of views
    mape = (error.abs() / test["actual"]).mean() * 100      # average miss, as % of the actual value
    print(f"{method:<26}{mae:>15.3f}{mape:>8.1f}%")