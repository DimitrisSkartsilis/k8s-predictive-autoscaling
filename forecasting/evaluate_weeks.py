import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

df = pd.read_csv("../data/wikipedia_hourly.csv", index_col="time_utc", parse_dates=True)
views = df["views"]

# Same features as ml_forecast.py.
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

# Simple forecasts are just one of the lag columns.
SIMPLE = {"last hour": "lag_1", "same hour yesterday": "lag_24", "same hour last week": "lag_168"}

WEEKS = [("2026-11-01", "2026-11-07"), ("2026-11-08", "2026-11-14"),
         ("2026-11-15", "2026-11-21"), ("2026-11-22", "2026-11-28")]


def mape(prediction: pd.Series, actual: pd.Series) -> float:
    return ((prediction - actual).abs() / actual).mean() * 100


rows = []
for start, end in WEEKS:
    train = data[data.index < start]                 # everything before the test week
    test = data.loc[start:end]                       # the test week itself
    model = HistGradientBoostingRegressor(random_state=0).fit(train[columns], train["target"])
    prediction = pd.Series(model.predict(test[columns]), index=test.index)

    row = {"test week": f"{start} to {end}", "train hours": len(train)}
    for name, column in SIMPLE.items():
        row[name] = mape(test[column], test["target"])
    row["gradient boosting"] = mape(prediction, test["target"])
    rows.append(row)

table = pd.DataFrame(rows).set_index("test week")
table.loc["average"] = table.mean()
print("MAPE (%) per test week, one hour ahead\n")
print(table.round(1).to_string())