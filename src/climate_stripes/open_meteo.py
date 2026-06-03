"""Open-Meteo archive client.

Open-Meteo's archive API serves ERA5 reanalysis (1940–present) without auth, at any
latitude/longitude. Daily aggregates (``temperature_2m_min``, ``_max``, ``_mean``) are
exactly what we need for the night-heat story.

This is the right "drop-in BMKG replacement" because:
  * It covers SEA at modern resolution (0.25° ERA5).
  * It runs to within a day of the present.
  * It returns identical fields for any city, so multi-city comparison is fair.

For real station observations (as opposed to reanalysis), see
``climate_stripes.noaa_gsod``.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import pandas as pd
import requests

ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
MAX_RETRIES = 5
RETRY_BACKOFF_S = 30  # Open-Meteo asks for ~1 req/sec; back off generously on 429


def fetch_daily(
    lat: float,
    lon: float,
    start: str,
    end: str,
    timezone: str = "Asia/Jakarta",
    cache_dir: Path | None = None,
    cache_key: str | None = None,
) -> pd.DataFrame:
    """Return a daily DataFrame with columns ``date``, ``tmin``, ``tmax``, ``tmean``.

    ``cache_dir`` + ``cache_key`` enables file-based caching keyed on the city slug.
    """
    if cache_dir is not None and cache_key is not None:
        cache_dir.mkdir(parents=True, exist_ok=True)
        cached = cache_dir / f"{cache_key}.json"
        if cached.exists() and cached.stat().st_size > 0:
            payload = json.loads(cached.read_text())
            return _to_frame(payload)

    params = {
        "latitude": lat,
        "longitude": lon,
        "start_date": start,
        "end_date": end,
        "daily": "temperature_2m_min,temperature_2m_max,temperature_2m_mean",
        "timezone": timezone,
    }
    payload = _request_with_retry(params)
    if cache_dir is not None and cache_key is not None:
        (cache_dir / f"{cache_key}.json").write_text(json.dumps(payload))
    return _to_frame(payload)


def _request_with_retry(params: dict) -> dict:
    """Retry on transient 429s; fail fast when the daily cap is reported."""
    last_err: Exception | None = None
    for attempt in range(MAX_RETRIES):
        r = requests.get(ARCHIVE_URL, params=params, timeout=180)
        if r.status_code == 429:
            body = (r.text or "").lower()
            if "daily" in body and "limit" in body:
                # Hard cap until next day — no point waiting.
                raise RuntimeError(f"Open-Meteo daily limit hit: {r.text.strip()[:200]}")
            wait = RETRY_BACKOFF_S * (attempt + 1)
            print(f"  rate-limited (transient), sleeping {wait}s…")
            time.sleep(wait)
            continue
        try:
            r.raise_for_status()
        except requests.HTTPError as e:
            last_err = e
            time.sleep(RETRY_BACKOFF_S)
            continue
        time.sleep(2)
        return r.json()
    if last_err:
        raise last_err
    raise RuntimeError("Open-Meteo rate-limited after all retries")


def _to_frame(payload: dict) -> pd.DataFrame:
    d = payload["daily"]
    return pd.DataFrame(
        {
            "date": pd.to_datetime(d["time"]),
            "tmin": d["temperature_2m_min"],
            "tmax": d["temperature_2m_max"],
            "tmean": d["temperature_2m_mean"],
        }
    )


def daily_to_annual(df: pd.DataFrame, min_days: int = 320) -> pd.DataFrame:
    """Aggregate daily to annual mean for tmin/tmax/tmean.

    A year is dropped if it has fewer than ``min_days`` valid days for the metric.
    """
    g = df.groupby(df["date"].dt.year)
    counts = g[["tmin", "tmax", "tmean"]].count()
    means = g[["tmin", "tmax", "tmean"]].mean()
    masked = means.where(counts >= min_days)
    masked.index.name = "year"
    return masked
