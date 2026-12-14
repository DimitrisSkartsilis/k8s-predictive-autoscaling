import joblib
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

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
train = data.loc[:"2026-11-22"]          # everything before the replayed day
replay = data.loc["2026-11-23"]          # the replayed day, only for a check

model = HistGradientBoostingRegressor(random_state=0)
model.fit(train[columns], train["target"])
joblib.dump({"model": model, "columns": columns}, "model.joblib")

# Check on 23 Nov, against the simple forecast (same hour yesterday)
prediction = model.predict(replay[columns])
mape = ((prediction - replay["target"]).abs() / replay["target"]).mean() * 100
yesterday = ((replay["lag_24"] - replay["target"]).abs() / replay["target"]).mean() * 100
print(f"Trained on {len(train)} hours, up to {train.index[-1]}")
print(f"23 Nov check: model {mape:.1f}% error, same hour yesterday {yesterday:.1f}%")
print("Saved model.joblib")