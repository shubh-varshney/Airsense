import numpy as np
import pandas as pd
import requests
from fastapi.testclient import TestClient

from src import predict
from src.features import add_horizon, base_features, clean, make_dataset


def series(n=400):
    t = pd.date_range("2022-01-01", periods=n, freq="h")
    return pd.Series(100 + 30 * np.sin(np.arange(n) / 4), index=t)


def test_clean_removes_bad_values():
    s = clean(pd.date_range("2022-01-01", periods=10, freq="h"), [50, -800, 50, 1700, 50] + [np.nan] * 4 + [50])
    assert s.iloc[:5].eq(50).all()
    assert s.isna().any()  # long gaps are not fully filled


def test_features_do_not_see_the_future():
    s = series()
    changed = s.copy()
    changed.iloc[301:] = 999
    for h in (1, 24, 25, 48):
        a, b = (add_horizon(base_features(x), x, h).iloc[300] for x in (s, changed))
        pd.testing.assert_series_equal(a, b)


def test_targets_are_aligned_and_before_end():
    s = series()
    X, y = make_dataset(s, end="2022-01-10")
    t = X.index + pd.to_timedelta(X.horizon, unit="h")
    assert t.max() < pd.Timestamp("2022-01-10")
    assert np.allclose(s.loc[t].values, y.values)


def test_category():
    assert [predict.category(v) for v in (10, 60, 100, 400)] == ["Good", "Satisfactory", "Poor", "Severe"]


def test_api_falls_back_to_saved_data(monkeypatch):
    from Api.main import app

    def offline(*a, **k):
        raise requests.ConnectionError("offline")
    monkeypatch.setattr(predict.requests, "get", offline)
    c = TestClient(app)
    d = c.get("/api/forecast").json()
    assert d["source"] == "historical" and len(d["forecast"]) == 48
    assert all(0 <= p["pm25"] <= 1000 for p in d["forecast"])
    assert c.get("/").status_code == 200 and "model" in c.get("/api/metrics").json()
