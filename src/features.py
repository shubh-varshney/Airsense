"""Data loading, cleaning and feature building."""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
HORIZON = 48  # hours
LAGS = [0, 1, 2, 3, 6, 12, 24, 48, 72, 168]


def clean(times, values):
    """Hourly series with sensor errors removed and gaps up to 3h filled."""
    s = pd.Series(np.asarray(values, dtype=float), index=pd.DatetimeIndex(times)).sort_index()
    s = s.where((s > 0) & (s <= 1000))
    return s.resample("h").mean().interpolate(limit=3, limit_area="inside")


def to_ist(utc):
    return pd.to_datetime(utc, utc=True).dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)


def load_sensor():
    """OpenAQ sensor, 2018-2022."""
    df = pd.read_csv(RAW / "pm25_all_years.csv", usecols=["value", "period.datetimeFrom.utc"])
    return clean(to_ist(df["period.datetimeFrom.utc"]), df["value"])


def load_city():
    """Average of all Delhi stations, 2015-2020."""
    df = pd.read_csv(RAW / "station_hour.csv", usecols=["StationId", "Datetime", "PM2.5"])
    df = df[df.StationId.str.startswith("DL")]
    mean = df.groupby("Datetime")["PM2.5"].mean()
    return clean(pd.to_datetime(mean.index), mean.values)


def same_hour(s, h):
    """Latest known value at the same hour of day as the target (t + h)."""
    return s.shift(24 * int(np.ceil(h / 24)) - h)


def base_features(s):
    X = pd.DataFrame({f"lag_{k}": s.shift(k) for k in LAGS})
    for w in (24, 72, 168):
        r = s.rolling(w, min_periods=w // 2)
        X[f"mean_{w}"], X[f"std_{w}"] = r.mean(), r.std()
    return X


def add_horizon(X, s, h):
    """Features for forecasting h hours ahead. Uses only data up to time t."""
    X = X.copy()
    t = X.index + pd.Timedelta(hours=h)
    X["same_hour"] = same_hour(s, h).reindex(X.index)
    X["horizon"] = h
    X["dow"] = t.dayofweek
    for name, val, period in (("hour", t.hour, 24), ("doy", t.dayofyear, 365.25)):
        X[f"{name}_sin"] = np.sin(2 * np.pi * val / period)
        X[f"{name}_cos"] = np.cos(2 * np.pi * val / period)
    return X


def make_dataset(s, start=None, end=None, step=1):
    """Rows whose origin is >= start and whose target is < end."""
    base = base_features(s)
    base = base[base.lag_0.notna()].iloc[::step]
    if start:
        base = base[base.index >= start]
    Xs, ys = [], []
    for h in range(1, HORIZON + 1):
        X = add_horizon(base, s, h)
        y = s.shift(-h).reindex(X.index)
        ok = y.notna()
        if end:
            ok &= X.index + pd.Timedelta(hours=h) < pd.Timestamp(end)
        Xs.append(X[ok])
        ys.append(y[ok])
    return pd.concat(Xs), pd.concat(ys)
