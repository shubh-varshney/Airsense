"""Train and evaluate: python -m src.train"""
import json

import lightgbm as lgb
import numpy as np
import pandas as pd

from src.features import ROOT, load_city, load_sensor, make_dataset

TEST_START = "2022-01-01"


def scores(y, p):
    return {"MAE": round(float(np.abs(y - p).mean()), 2),
            "RMSE": round(float(np.sqrt(((y - p) ** 2).mean())), 2)}


def main():
    sensor, city = load_sensor(), load_city()
    parts = [make_dataset(s, end=TEST_START, step=3) for s in (sensor, city)]
    X, y = pd.concat([p[0] for p in parts]), pd.concat([p[1] for p in parts])
    Xt, yt = make_dataset(sensor, start=TEST_START)
    print(f"train rows: {len(X):,}  test rows: {len(Xt):,}")

    model = lgb.LGBMRegressor(objective="l1", n_estimators=300, learning_rate=0.04, num_leaves=31,
                              min_child_samples=200, subsample=0.8, subsample_freq=1,
                              colsample_bytree=0.8, random_state=42, verbose=-1)
    # target: log change from the current value (best variant on 2021 validation data)
    model.fit(X, np.log1p(y) - np.log1p(X.lag_0))
    pred = np.expm1(model.predict(Xt) + np.log1p(Xt.lag_0.values))

    # compare on identical rows, where every method has a value
    ok = Xt.same_hour.notna().values
    y_, h = yt.values[ok], Xt.horizon.values[ok]
    methods = {"model": pred[ok], "persistence": Xt.lag_0.values[ok],
               "same_hour_yesterday": Xt.same_hour.values[ok]}
    metrics = {"test_period": f"{TEST_START} to {sensor.index.max():%Y-%m-%d}", "rows": int(ok.sum())}
    for name, p in methods.items():
        metrics[name] = scores(y_, p)
        for a, b in ((1, 6), (7, 24), (25, 48)):
            m = (h >= a) & (h <= b)
            metrics[name][f"MAE_{a}-{b}h"] = scores(y_[m], p[m])["MAE"]

    (ROOT / "models").mkdir(exist_ok=True)
    model.booster_.save_model(ROOT / "models" / "pm25_lgbm.txt")
    (ROOT / "models" / "metrics.json").write_text(json.dumps(metrics, indent=2))
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
