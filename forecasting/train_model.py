import argparse
from datetime import date, timedelta

import joblib
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

parser = argparse.ArgumentParser(description="Train the forecast model for one replayed day")
parser.add_argument("--day", default="2026-11-23", help="the replayed day; trains on everything before it")
args = parser.parse_args()
before = (date.fromisoformat(args.day) - timedelta(days=1)).isoformat()

df = pd.read_csv("../data/wikipedia_hourly.csv", index_col="time_utc", parse_dates=True)
views = df["views"]

# Features for hour t: only hours that are fully over when the scaler decides
# (15 s before t starts, hour t-1 is still playing, so it is not used).
features = pd.DataFrame({
    "lag_2": views.shift(2),
    "lag_3": views.shift(3),
    "lag_4": views.shift(4),
    "lag_24": views.shift(24),
    "lag_168": views.shift(168),
    "hour": views.index.hour,
    "weekday": views.index.day_of_week,
}, index=views.index)

data = features.assign(target=views).dropna()
columns = list(features.columns)
train = data.loc[:before]                 # everything before the replayed day
replay = data[data.index.strftime("%Y-%m-%d") == args.day]   # the replayed day, only for a check
if len(replay) != 24:
    raise SystemExit(f"{args.day}: expected 24 hours in the data, found {len(replay)}")

model = HistGradientBoostingRegressor(random_state=0)
model.fit(train[columns], train["target"])
out = f"model-{args.day}.joblib"
joblib.dump({"model": model, "columns": columns}, out)

# Check on the replayed day, against the simple forecast (same hour yesterday)
prediction = model.predict(replay[columns])
mape = ((prediction - replay["target"]).abs() / replay["target"]).mean() * 100
yesterday = ((replay["lag_24"] - replay["target"]).abs() / replay["target"]).mean() * 100
print(f"Trained on {len(train)} hours, up to {train.index[-1]}")
print(f"{args.day} check: model {mape:.1f}% error, same hour yesterday {yesterday:.1f}%")
print(f"Saved {out}")