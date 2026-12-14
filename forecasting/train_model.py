import joblib
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

df = pd.read_csv("../data/wikipedia_hourly.csv", index_col="time_utc", parse_dates=True)
views = df["views"]

# Same features as ml_forecast.py
features = pd.DataFrame({
    "lag_1": views.shift(1),
    "lag_2": views.shift(2),
    "lag_3": views.shift(3),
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

# Check: how well it predicts 23 Nov (with the true past hours as inputs)
prediction = model.predict(replay[columns])
mape = ((prediction - replay["target"]).abs() / replay["target"]).mean() * 100
print(f"Trained on {len(train)} hours, up to {train.index[-1]}")
print(f"23 Nov check: {mape:.1f}% error")
print("Saved model.joblib")