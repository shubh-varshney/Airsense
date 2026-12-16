# AirSense - 48-hour PM2.5 forecasts for Delhi

LightGBM model + FastAPI + web dashboard. Uses live OpenAQ readings, with saved data as a fallback.

## Run
```
air\Scripts\activate
pip install -r requirements.txt
copy .env.example .env        # only if .env does not exist; add your OpenAQ key
python -m src.train           # creates models/ (about 30 s)
uvicorn Api.main:app          # open http://localhost:8000
pytest
```
Training needs `data/raw/station_hour.csv` (not in git, too large) and `data/raw/pm25_all_years.csv`.
Set `OPENAQ_SENSOR_ID` in `.env` to use another station (default: ITO, 12234753).

## Results
Trained on data before 2022, tested on Jan-Oct 2022 (MAE, µg/m³):

| Hours ahead | Model | Same as now | Same hour yesterday |
|---|---|---|---|
| 1-6 | 30.3 | **30.0** | 46.9 |
| 7-24 | **42.5** | 51.2 | 47.9 |
| 25-48 | **51.8** | 64.6 | 60.8 |
| All | **45.1** | 54.5 | 53.7 |

## Limitations
- No weather inputs (wind, rain), which strongly affect PM2.5.
- The 2022 test data is sparse and has no November or December.
- Training data ends in 2021, and the live station differs from the test sensor, so live accuracy is unmeasured.

## Layout
`src/` features, training, prediction · `Api/` server · `app/` dashboard · `tests/` · `scripts/` data collection
