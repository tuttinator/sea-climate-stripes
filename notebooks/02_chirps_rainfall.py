"""CHIRPS rainfall → island-level annual anomaly stripes.

Pulls per-year CHIRPS monthly NetCDF (precip mm/month) cropped to the Indonesia bbox
(94°E–142°E, -12°S–7°N), masks by island polygons, computes annual totals, and
re-baselines to 1991–2020.

Note: full CHIRPS coverage starts in 1981. The per-year files are ~5 MB each (Asia
crop), so the full backfill (~45 files) is ≈ 250 MB. Files cache to data/raw/chirps/.

Run: ``uv run python notebooks/02_chirps_rainfall.py``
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

    import datetime as _dt

    import geopandas as gpd
    import numpy as np
    import pandas as pd
    import regionmask
    import requests
    import xarray as xr

    from climate_stripes.anomalies import anomaly_series
    from climate_stripes.export import rainfall_series_payload, write_json
    from climate_stripes.geometries import ISLAND_LABELS

    return (
        ISLAND_LABELS,
        Path,
        REPO,
        _dt,
        anomaly_series,
        gpd,
        np,
        pd,
        rainfall_series_payload,
        regionmask,
        requests,
        write_json,
        xr,
    )


@app.cell
def _(REPO):
    RAW = REPO / "data" / "raw" / "chirps"
    PROCESSED = REPO / "data" / "processed"
    ISLANDS_GEOJSON = REPO / "data" / "geo" / "indonesia_islands.geojson"
    RAW.mkdir(parents=True, exist_ok=True)
    BBOX = dict(lon=slice(94, 142), lat=slice(-12, 7))
    YEAR_START, YEAR_END = 1981, 2025
    BASELINE = (1991, 2020)
    return BASELINE, BBOX, ISLANDS_GEOJSON, PROCESSED, RAW, YEAR_END, YEAR_START


@app.cell
def _(RAW, requests):
    def fetch_year(year: int) -> "Path":
        # asia_monthly is a regional crop, much smaller than global.
        name = f"chirps-v2.0.{year}.monthly.nc"
        cached = RAW / name
        if cached.exists() and cached.stat().st_size > 0:
            return cached
        url = f"https://data.chc.ucsb.edu/products/CHIRPS-2.0/asia_monthly/netcdf/{name}"
        print(f"  ↓ {url}")
        r = requests.get(url, timeout=300)
        r.raise_for_status()
        cached.write_bytes(r.content)
        return cached

    return (fetch_year,)


@app.cell
def _(BBOX, YEAR_END, YEAR_START, fetch_year, xr):
    paths = [fetch_year(y) for y in range(YEAR_START, YEAR_END + 1)]
    ds = xr.open_mfdataset(paths, combine="by_coords")
    indo = ds.sel(longitude=BBOX["lon"], latitude=BBOX["lat"])
    return (indo,)


@app.cell
def _(ISLANDS_GEOJSON, gpd, indo, regionmask):
    islands = gpd.read_file(ISLANDS_GEOJSON)
    masks = regionmask.from_geopandas(
        islands, names="label", abbrevs="island", numbers=range(len(islands))
    )
    mask = masks.mask(indo["longitude"], indo["latitude"])
    return islands, mask


@app.cell
def _(BASELINE, anomaly_series, indo, islands, mask, np, pd):
    """Sum monthly to annual rainfall per island, then % anomaly vs baseline."""
    lat = indo["latitude"].values
    cos_lat = np.cos(np.deg2rad(lat))
    weight_2d = np.broadcast_to(cos_lat[:, None], indo["precip"].isel(time=0).shape)

    annual_by_island = {}
    for i, isl in islands.iterrows():
        mask_2d = (mask == i).values
        w = mask_2d * weight_2d
        if w.sum() == 0:
            continue
        precip = indo["precip"].values  # (time, lat, lon)
        valid = ~np.isnan(precip)
        w_full = np.broadcast_to(w, precip.shape) * valid
        ws = (precip * w_full).sum(axis=(1, 2), where=valid)
        wn = w_full.sum(axis=(1, 2))
        with np.errstate(invalid="ignore", divide="ignore"):
            monthly_mean = np.where(wn > 0, ws / wn, np.nan)
        # weighted spatial mean × month-days approximates spatial mean monthly total
        # but for stripes we care about anomaly %, so units drop out — keep as mean.
        times = pd.DatetimeIndex(indo["time"].values)
        df = pd.DataFrame({"year": times.year, "value": monthly_mean}).dropna()
        annual_mm = df.groupby("year")["value"].sum().astype("Float64")
        # Convert to % anomaly vs baseline mean.
        base = annual_mm.loc[
            (annual_mm.index >= BASELINE[0]) & (annual_mm.index <= BASELINE[1])
        ].mean()
        annual_by_island[isl["island"]] = ((annual_mm - base) / base * 100.0).astype("Float64")

    return (annual_by_island,)


@app.cell
def _(ISLAND_LABELS, PROCESSED, annual_by_island, rainfall_series_payload, write_json):
    payload = {
        "baseline": "1991-2020",
        "dataset": "CHIRPS v2.0 (Asia monthly)",
        "metric": "annual_rainfall_anomaly_pct",
        "unit": "%",
        "locations": [
            rainfall_series_payload(
                location_id=island,
                metric="annual_rainfall_anomaly_pct",
                dataset="CHIRPS v2.0",
                baseline="1991-2020",
                series=series,
            )
            | {"location_name": ISLAND_LABELS[island]}
            for island, series in annual_by_island.items()
        ],
    }
    out = write_json(PROCESSED / "islands_rainfall.json", payload)
    print(f"Wrote {out}")
    return


if __name__ == "__main__":
    app.run()
