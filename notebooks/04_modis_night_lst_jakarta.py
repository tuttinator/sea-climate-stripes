"""Night-heat (and day-heat) series for all 21 SEA + AU + NZ cities, via Open-Meteo ERA5.

The story this section tells is the **diurnal asymmetry** of urban warming:
nighttime minimum temperatures rise faster than daytime maxima, because urban surfaces
release stored heat after sunset and dense built environments don't cool overnight.

The original plan called for MODIS night land-surface temperature, which needs a NASA
Earthdata account and adds substantial complexity (HDF granule mosaics, kelurahan
joins). For the v1 story, ERA5 daily Tmin / Tmax / Tmean per city — same fields as a
weather station's daily summary, but auth-free and globally consistent — is the right
tool. Swap in MODIS later for the per-kelurahan zoom story.

Run: ``uv run python notebooks/04_modis_night_lst_jakarta.py``
"""

import marimo

__generated_with = "0.10.0"
app = marimo.App(width="medium")


@app.cell
def _():
    import sys
    from pathlib import Path

    REPO = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(REPO / "src"))

    import pandas as pd

    from climate_stripes.anomalies import (
        DEFAULT_BASELINES,
        anomaly_series,
        trim_to_contiguous,
    )
    from climate_stripes.berkeley_earth import CITY_CENTROIDS
    from climate_stripes.export import write_json
    from climate_stripes.noaa_gsod import daily_to_annual as gsod_annual
    from climate_stripes.noaa_gsod import fetch_station
    from climate_stripes.open_meteo import daily_to_annual, fetch_daily

    return (
        CITY_CENTROIDS,
        DEFAULT_BASELINES,
        Path,
        REPO,
        anomaly_series,
        daily_to_annual,
        fetch_daily,
        fetch_station,
        gsod_annual,
        pd,
        trim_to_contiguous,
        write_json,
    )


@app.cell
def _(REPO):
    CACHE = REPO / "data" / "raw" / "open_meteo"
    GSOD_CACHE = REPO / "data" / "raw" / "noaa_gsod"
    PROCESSED = REPO / "data" / "processed"
    START = "1940-01-01"
    END = "2025-12-31"
    GSOD_YEAR_START, GSOD_YEAR_END = 1949, 2024
    PRIMARY_BASELINE = "1961-2010"
    METRICS = ("tmin", "tmax", "tmean")
    CACHE.mkdir(parents=True, exist_ok=True)
    GSOD_CACHE.mkdir(parents=True, exist_ok=True)
    return (
        CACHE,
        END,
        GSOD_CACHE,
        GSOD_YEAR_END,
        GSOD_YEAR_START,
        METRICS,
        PRIMARY_BASELINE,
        PROCESSED,
        START,
    )


@app.cell
def _(
    CACHE,
    CITY_CENTROIDS,
    END,
    GSOD_CACHE,
    GSOD_YEAR_END,
    GSOD_YEAR_START,
    START,
    daily_to_annual,
    fetch_daily,
    fetch_station,
    gsod_annual,
):
    """Try ERA5 (Open-Meteo) first; fall back to NOAA GSOD when rate-limited.

    Reports the source per city so the JSON can label what's what.
    """
    import requests as _requests

    annual_by_city: dict[str, tuple[str, pd.DataFrame]] = {}
    for _c in CITY_CENTROIDS:
        _cache_file = CACHE / f"{_c.id}.json"
        _source = None
        if _cache_file.exists():
            _source = "era5"
        try:
            _daily = fetch_daily(
                lat=_c.lat,
                lon=_c.lon,
                start=START,
                end=END,
                timezone="GMT",
                cache_dir=CACHE,
                cache_key=_c.id,
            )
            _annual = daily_to_annual(_daily, min_days=320)
            annual_by_city[_c.id] = ("era5", _annual)
            print(f"  ✓ {_c.id} (ERA5)")
        except (_requests.RequestException, RuntimeError) as e:
            if _source == "era5":
                # already cached, shouldn't reach here
                raise
            if _c.gsod_station is None:
                print(f"  ✗ {_c.id} — no GSOD fallback configured")
                continue
            print(f"  → {_c.id} ERA5 unavailable ({e}); falling back to GSOD {_c.gsod_station}")
            _gsod_daily = fetch_station(_c.gsod_station, GSOD_YEAR_START, GSOD_YEAR_END, GSOD_CACHE)
            if _gsod_daily.empty:
                print(f"  ✗ {_c.id} — GSOD station {_c.gsod_station} returned no data")
                continue
            _annual = gsod_annual(_gsod_daily, min_days=300)
            annual_by_city[_c.id] = ("gsod", _annual)
            print(f"  ✓ {_c.id} (GSOD)")
    return (annual_by_city,)


@app.cell
def _(
    CITY_CENTROIDS,
    DEFAULT_BASELINES,
    METRICS,
    PRIMARY_BASELINE,
    PROCESSED,
    annual_by_city,
    anomaly_series,
    trim_to_contiguous,
    write_json,
):
    """Re-baseline each metric, trim, emit a multi-metric per-city JSON."""
    SOURCE_LABEL = {
        "era5": "Open-Meteo (ERA5 reanalysis)",
        "gsod": "NOAA GSOD (WMO station)",
    }
    for _bname, _bwin in DEFAULT_BASELINES.items():
        _locations = []
        for c in CITY_CENTROIDS:
            if c.id not in annual_by_city:
                continue
            source, annual = annual_by_city[c.id]
            metric_payloads = {}
            for _m in METRICS:
                if _m not in annual.columns:
                    continue
                # GSOD stations have shorter records; loosen baseline requirement
                # to 10 years so we don't drop whole cities.
                series = trim_to_contiguous(
                    anomaly_series(annual[_m].astype("Float64"), _bwin, min_baseline_years=10)
                )
                metric_payloads[_m] = [
                    {"year": int(y), "value": round(float(v), 3)}
                    for y, v in series.items()
                    if not pd.isna(v)
                ]
            _locations.append(
                {
                    "location_id": c.id,
                    "location_name": c.name,
                    "country": c.country,
                    "dataset": SOURCE_LABEL[source],
                    "baseline": _bname,
                    "unit": "degC",
                    "metrics": metric_payloads,
                }
            )
        _payload = {
            "baseline": _bname,
            "dataset": "Open-Meteo (ERA5)",
            "metrics_available": list(METRICS),
            "unit": "degC",
            "note": (
                "Annual mean of daily Tmin, Tmax, Tmean from ERA5 reanalysis at each "
                "city's centroid. Tmin is the night-heat signal."
            ),
            "locations": _locations,
        }
        _out = write_json(PROCESSED / f"cities_diurnal__{_bname}.json", _payload)
        print(f"Wrote {_out}")
        if _bname == PRIMARY_BASELINE:
            write_json(PROCESSED / "cities_diurnal.json", _payload)
    return


@app.cell
def _(PROCESSED, annual_by_city):
    """Convenience: print warming rates Tmin vs Tmax for Jakarta so we can sanity-check."""
    import numpy as _np

    src, df = annual_by_city["jakarta"]
    a = df.dropna()
    print(f"  Jakarta source: {src}")
    if len(a) > 10:
        years = a.index.to_numpy().astype(float)
        for _m in ("tmin", "tmax", "tmean"):
            vals = a[_m].astype(float).to_numpy()
            slope = _np.polyfit(years, vals, 1)[0] * 10
            print(f"  Jakarta {_m} trend: {slope:+.3f} °C/decade")
    return


if __name__ == "__main__":
    app.run()
