"""Forecast the next 48 hours from live OpenAQ data, or saved data if unavailable."""
import os
from functools import lru_cache

import lightgbm as lgb
import numpy as np
import pandas as pd
import requests
from dotenv import load_dotenv

from src.features import HORIZON, ROOT, add_horizon, base_features, clean, load_sensor, to_ist

load_dotenv(ROOT / ".env")
# default: ITO, New Delhi (CPCB). The training sensor, 14935, has no recent data.
SENSOR_ID = os.getenv("OPENAQ_SENSOR_ID", "12234753")
# CPCB (India) PM2.5 bands
BANDS = [(30, "Good"), (60, "Satisfactory"), (90, "Moderate"), (120, "Poor"), (250, "Very Poor")]


def category(v):
    return next((name for top, name in BANDS if v <= top), "Severe")


@lru_cache
def get_model():
    return lgb.Booster(model_file=str(ROOT / "models" / "pm25_lgbm.txt"))


def fetch_live(days=10):
    now = pd.Timestamp.now(tz="UTC")
    r = requests.get(f"https://api.openaq.org/v3/sensors/{SENSOR_ID}/hours",
                     headers={"X-API-Key": os.getenv("OPENAQ_API_KEY", "")},
                     params={"datetime_from": (now - pd.Timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                             "datetime_to": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "limit": 1000},
                     timeout=30)
    r.raise_for_status()
    df = pd.json_normalize(r.json()["results"])
    if df.empty:
        raise ValueError(f"sensor {SENSOR_ID} has no recent data")
    s = clean(to_ist(df["period.datetimeFrom.utc"]), df["value"]).dropna()
    if s.empty or now.tz_convert("Asia/Kolkata").tz_localize(None) - s.index[-1] > pd.Timedelta(hours=12):
        raise ValueError(f"sensor {SENSOR_ID} has no valid reading in the last 12h")
    return s.asfreq("h")


def forecast(s):
    """s: cleaned hourly series. Returns a Series of the next 48 hours."""
    s = s.loc[:s.last_valid_index()]
    base = base_features(s).iloc[[-1]]
    X = pd.concat([add_horizon(base, s, h) for h in range(1, HORIZON + 1)])
    times = s.index[-1] + pd.to_timedelta(np.arange(1, HORIZON + 1), unit="h")
    pred = np.expm1(get_model().predict(X) + np.log1p(X.lag_0.values))
    return pd.Series(pred.clip(min=0), index=times)


def get_forecast():
    try:
        s, source, note = fetch_live(), "live", ""
    except (requests.RequestException, ValueError, KeyError) as e:
        s, source = load_sensor(), "historical"
        note = f"Live data unavailable ({type(e).__name__}: {e}). Showing a demo from saved data."
    s = s.loc[:s.last_valid_index()]
    point = lambda t, v: {"time": t.isoformat(), "pm25": round(float(v), 1), "category": category(v)}
    return {"source": source, "note": note, "sensor_id": SENSOR_ID, "unit": "µg/m³",
            "history": [point(t, v) for t, v in s.iloc[-72:].dropna().items()],
            "forecast": [point(t, v) for t, v in forecast(s).items()]}
