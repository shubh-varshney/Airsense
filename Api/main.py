"""Run: uvicorn Api.main:app"""
import json
import time

from fastapi import FastAPI
from fastapi.responses import FileResponse

from src.features import ROOT
from src.predict import get_forecast

app = FastAPI(title="AirSense")
_cache = {"at": 0.0, "data": None}


@app.get("/")
def home():
    return FileResponse(ROOT / "app" / "index.html")


@app.get("/api/forecast")
def api_forecast():
    if _cache["data"] is None or time.time() - _cache["at"] > 900:  # 15 min
        _cache.update(data=get_forecast(), at=time.time())
    return _cache["data"]


@app.get("/api/metrics")
def api_metrics():
    return json.loads((ROOT / "models" / "metrics.json").read_text())
