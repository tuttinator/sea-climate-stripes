"""CHIRPS rainfall → island-level annual anomaly stripes.

Pulls per-year CHIRPS *global* monthly NetCDF (precip mm/month), crops to the
Indonesia bbox (94°E–142°E, -12°S–7°N), masks by island polygons, computes annual
totals, and re-baselines to 1991–2020.

Source note: the CHC public mirror has no Asia subset (the ``asia_monthly`` path is
empty). The only working source is the global monthly product, served either as one
~7.5 GB file or — what we use here — as 45 per-year global files under ``byYear/``
(~171 MB each, ~7.5 GB total) which can be fetched in parallel. Each file is cropped
to the Indonesia bbox on open, so only the regional subset is held in memory; the
cropped subset is cached to data/raw/chirps/chirps-v2.0.indonesia.monthly.nc for fast
re-runs. Full CHIRPS coverage starts in 1981.

Bulk download (much faster than the notebook's serial fetch — beats the server's
per-connection throttle):

    U=https://data.chc.ucsb.edu/products/CHIRPS-2.0/global_monthly/netcdf/byYear
    mkdir -p data/raw/chirps/byYear
    seq 1981 2025 | xargs -P 8 -I {} curl -fsSL --retry 5 -C - \
      -o data/raw/chirps/byYear/chirps-v2.0.{}.monthly.nc \
      "$U/chirps-v2.0.{}.monthly.nc"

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
    # The CHC mirror has no Asia subset, so we pull the per-year GLOBAL monthly files
    # (byYear/) and crop locally. Each is ~171 MB; the serial fetch below is a fallback
    # — prefer the parallel `xargs` download in the module docstring for the backfill.
    GLOBAL = "https://data.chc.ucsb.edu/products/CHIRPS-2.0/global_monthly/netcdf/byYear"

    def fetch_year(year: int) -> "Path":
        name = f"chirps-v2.0.{year}.monthly.nc"
        cached = RAW / "byYear" / name
        cached.parent.mkdir(parents=True, exist_ok=True)
        if cached.exists() and cached.stat().st_size > 0:
            return cached
        url = f"{GLOBAL}/{name}"
        print(f"  ↓ {url}")
        with requests.get(url, stream=True, timeout=600) as r:
            r.raise_for_status()
            with cached.open("wb") as fh:
                for chunk in r.iter_content(chunk_size=1 << 20):
                    fh.write(chunk)
        return cached

    return (fetch_year,)


@app.cell
def _(BBOX, RAW, YEAR_END, YEAR_START, fetch_year, xr):
    # Crop each global file to the Indonesia bbox on open (keeps memory tiny), then
    # concat along time. Cache the cropped subset so re-runs skip the 7.5 GB of globals.
    SUBSET = RAW / "chirps-v2.0.indonesia.monthly.nc"
    if SUBSET.exists() and SUBSET.stat().st_size > 0:
        indo = xr.open_dataset(SUBSET)
    else:
        parts = []
        for _y in range(YEAR_START, YEAR_END + 1):
            with xr.open_dataset(fetch_year(_y)) as _ds:
                parts.append(_ds.sel(longitude=BBOX["lon"], latitude=BBOX["lat"]).load())
        indo = xr.concat(parts, dim="time").sortby("time")
        indo.to_netcdf(SUBSET)
    return (indo,)


@app.cell
def _(ISLANDS_GEOJSON, gpd, indo, regionmask):
    islands = gpd.read_file(ISLANDS_GEOJSON).reset_index(drop=True)
    # regionmask numbers regions 0..n-1 by position when `numbers` is omitted; that
    # matches the positional `islands.iterrows()` index used downstream. (Passing a
    # range here is rejected by newer regionmask — `numbers` must be a column name.)
    masks = regionmask.from_geopandas(islands, names="label", abbrevs="island")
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
def _(PROCESSED, YEAR_END, YEAR_START):
    """ENSO/IOD/haze overlay from notebook 08, clipped to the rainfall years.

    ENSO and IOD are basin-wide, so the same overlay annotates every island. Optional:
    if 08 hasn't been run, fall back to no events rather than failing.
    """
    import json as _json

    _enso = PROCESSED / "enso_events.json"
    if _enso.exists():
        overlay_events = [
            e
            for e in _json.loads(_enso.read_text())["events"]
            if YEAR_START <= e["year"] <= YEAR_END
        ]
    else:
        print("  ! enso_events.json missing — run notebook 08 for the overlay")
        overlay_events = []
    return (overlay_events,)


@app.cell
def _(
    ISLAND_LABELS,
    PROCESSED,
    annual_by_island,
    overlay_events,
    rainfall_series_payload,
    write_json,
):
    payload = {
        "baseline": "1991-2020",
        "dataset": "CHIRPS v2.0 (global monthly)",
        "metric": "annual_rainfall_anomaly_pct",
        "unit": "%",
        "locations": [
            rainfall_series_payload(
                location_id=island,
                metric="annual_rainfall_anomaly_pct",
                dataset="CHIRPS v2.0",
                baseline="1991-2020",
                series=series,
                events=overlay_events,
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
