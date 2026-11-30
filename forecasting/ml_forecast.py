import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

df = pd.read_csv("../data/wikipedia_hourly.csv", index_col="time_utc", parse_dates=True)
views = df["views"]

# Features for each hour t: only values from before t, plus the calendar.
features = pd.DataFrame({
    "lag_1": views.shift(1),
    "lag_2": views.shift(2),
    "lag_3": views.shift(3),
    "lag_24": views.shift(24),
    "lag_168": views.shift(168),
    "hour": views.index.hour,
    "weekday": views.index.day_of_week,
}, index=views.index)

data = features.assign(target=views).dropna()   # drop the first week, where lag_168 doesn't exist yet
train = data.loc[:"2026-11-21"]
test = data.loc["2026-11-22":]
columns = list(features.columns)

model = HistGradientBoostingRegressor(random_state=0)   # fixed seed, so results are repeatable
model.fit(train[columns], train["target"])             # learn from the training weeks
prediction = model.predict(test[columns])              # predict the unseen test week

error = prediction - test["target"]
mae = error.abs().mean() / 1e6
mape = (error.abs() / test["target"]).mean() * 100
print(f"Trained on {len(train)} hours, tested on {len(test)} hours")
print(f"{'gradient boosting':<26}{mae:>15.3f}{mape:>8.1f}%")
print(f"{'(to beat: same hour yesterday)':<26}{0.272:>15.3f}{3.5:>8.1f}%")