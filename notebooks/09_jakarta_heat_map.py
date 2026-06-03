"""Jabodetabek heat map: BMKG stations + Voronoi kelurahan + coastline + waterways.

Outputs ``data/processed/jakarta_heat.json`` shaped for a slider-driven time-series
choropleth:

  * ``stations`` — list with annual Tmin/Tmax/Tmean per station + 1991-2020 baseline.
  * ``kelurahan`` — Jabodetabek (Jakarta + Bogor + Depok + Tangerang + Tangsel + Bekasi)
    GADM level-4 polygons, each with a ``nearest_station`` property.
  * ``coastline`` — Natural Earth 10m coastline cropped to the Jabodetabek bbox.
  * ``waterways`` — OSM rivers + canals (simplified).
  * ``bbox`` — Jabodetabek viewport for the d3-geo projection.
  * ``year_range`` — [first, last] year for the slider.

Run: ``uv run python notebooks/09_jakarta_heat_map.py``
"""

import marimo

__generated_with = "0.10.0"
app = marimo.App(width="medium")


@app.cell
def _():
    import json
    import sys
    from pathlib import Path

    REPO = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(REPO / "src"))

    import numpy as np
    import pandas as pd
    from shapely.geometry import mapping

    from climate_stripes.jakarta import (
        JABODETABEK_BBOX,
        JAKARTA_STATIONS,
        download_coastline,
        fetch_waterways,
        jabodetabek_kelurahan,
    )
    from climate_stripes.noaa_gsod import daily_to_annual, fetch_station

    return (
        JABODETABEK_BBOX,
        JAKARTA_STATIONS,
        Path,
        REPO,
        daily_to_annual,
        download_coastline,
        fetch_station,
        fetch_waterways,
        jabodetabek_kelurahan,
        json,
        mapping,
        np,
        pd,
    )


@app.cell
def _(REPO):
    GSOD_CACHE = REPO / "data" / "raw" / "noaa_gsod"
    GADM_CACHE = REPO / "data" / "raw" / "gadm"
    NE_CACHE = REPO / "data" / "raw" / "natural_earth"
    OSM_CACHE = REPO / "data" / "raw" / "osm"
    PROCESSED = REPO / "data" / "processed"
    BASELINE = (1991, 2020)
    return BASELINE, GADM_CACHE, GSOD_CACHE, NE_CACHE, OSM_CACHE, PROCESSED


@app.cell
def _(BASELINE, GSOD_CACHE, JAKARTA_STATIONS, daily_to_annual, fetch_station, np, pd):
    """For each station, build annual Tmin/Tmax/Tmean rows + baseline + slope."""

    def slope_per_decade(years: np.ndarray, vals: np.ndarray) -> float | None:
        finite = np.isfinite(vals)
        if finite.sum() < 10:
            return None
        return float(np.polyfit(years[finite], vals[finite], 1)[0] * 10)

    station_rows = []
    for st in JAKARTA_STATIONS:
        try:
            _daily = fetch_station(st.id, st.year_start, st.year_end, GSOD_CACHE)
        except Exception as e:
            print(f"  ✗ {st.id} {st.name}: fetch failed ({e})")
            continue
        if _daily.empty:
            print(f"  ✗ {st.id} {st.name}: no GSOD data")
            continue
        _ann = daily_to_annual(_daily, min_days=250).dropna(how="all")
        if _ann.empty:
            print(f"  ✗ {st.id} {st.name}: no annual values after QC")
            continue
        # Per-year payload
        annual = []
        for y, row in _ann.iterrows():
            entry = {"year": int(y)}
            for m in ("tmin", "tmax", "tmean"):
                v = row.get(m)
                if pd.notna(v):
                    entry[m] = round(float(v), 2)
            annual.append(entry)
        # Baseline
        _base_window = _ann.loc[(_ann.index >= BASELINE[0]) & (_ann.index <= BASELINE[1])]
        baseline = {}
        for m in ("tmin", "tmax", "tmean"):
            vals = _base_window[m].dropna()
            if len(vals) >= 5:
                baseline[m] = round(float(vals.mean()), 2)
        # Slopes
        _yrs = _ann.index.to_numpy().astype(float)
        slopes = {
            f"{m}_per_decade": slope_per_decade(_yrs, _ann[m].astype(float).to_numpy())
            for m in ("tmin", "tmax", "tmean")
        }
        station_rows.append(
            {
                "id": st.id,
                "name": st.name,
                "lat": st.lat,
                "lon": st.lon,
                "operating": st.operating,
                "year_first": int(_ann.index.min()),
                "year_last": int(_ann.index.max()),
                "n_years": int(_ann.notna().any(axis=1).sum()),
                "annual": annual,
                "baseline_1991_2020": baseline,
                **slopes,
            }
        )
        print(
            f"  ✓ {st.id} {st.name}  {st.year_start}–{_ann.index.max()}  Tmin slope: {slopes['tmin_per_decade']}"
        )
    return (station_rows,)


@app.cell
def _(GADM_CACHE, jabodetabek_kelurahan, mapping, np, station_rows):
    """Voronoi: assign each kelurahan to its nearest station (with valid Tmin)."""
    kel = jabodetabek_kelurahan(GADM_CACHE)
    print(f"  {len(kel)} Jabodetabek kelurahan loaded")

    # Voronoi uses only still-operating stations — historical ones don't have
    # data after closure, which leaves their assigned kelurahan blank in any
    # year past the closure date. Closed stations still appear as ghost dots on
    # the map for context, just without owning any polygon.
    valid = [s for s in station_rows if s.get("tmin_per_decade") is not None and s.get("operating")]
    print(f"  {len(valid)} active stations used for Voronoi: " + ", ".join(s["id"] for s in valid))
    st_id = [s["id"] for s in valid]

    import geopandas as _gpd
    from shapely.geometry import Point as _Point

    # Equal-area projection for accurate centroid + nearest distance.
    kel_proj = kel.to_crs(epsg=3857)
    cx = kel_proj.geometry.centroid.x.to_numpy()
    cy = kel_proj.geometry.centroid.y.to_numpy()
    st_gdf = _gpd.GeoDataFrame(
        {"i": range(len(valid))},
        geometry=[_Point(s["lon"], s["lat"]) for s in valid],
        crs="EPSG:4326",
    ).to_crs(epsg=3857)
    sx = st_gdf.geometry.x.to_numpy()
    sy = st_gdf.geometry.y.to_numpy()

    nearest_idx = []
    nearest_dist = []
    for i in range(len(cx)):
        d2 = (sx - cx[i]) ** 2 + (sy - cy[i]) ** 2
        j = int(np.argmin(d2))
        nearest_idx.append(j)
        nearest_dist.append(float(np.sqrt(d2[j]) / 1000.0))

    kel["nearest_station"] = [st_id[j] for j in nearest_idx]
    kel["distance_km"] = [round(d, 2) for d in nearest_dist]
    kel["geometry"] = kel.geometry.simplify(0.0005, preserve_topology=True)

    kel_features = []
    for _, _r in kel.iterrows():
        kel_features.append(
            {
                "type": "Feature",
                "geometry": mapping(_r.geometry),
                "properties": {
                    "id": _r.get("GID_4", _r.get("NAME_4")),
                    "name": _r["NAME_4"],
                    "kecamatan": _r.get("NAME_3"),
                    "kota": _r.get("NAME_2"),
                    "nearest_station": _r["nearest_station"],
                    "distance_km": _r["distance_km"],
                },
            }
        )
    kel_fc = {"type": "FeatureCollection", "features": kel_features}
    return (kel_fc,)


@app.cell
def _(JABODETABEK_BBOX, NE_CACHE, download_coastline, mapping):
    """Cropped coastline."""
    cl = download_coastline(NE_CACHE, JABODETABEK_BBOX)
    coastline_fc = {
        "type": "FeatureCollection",
        "features": [
            {"type": "Feature", "geometry": mapping(g), "properties": {}} for g in cl.geometry
        ],
    }
    print(f"  {len(coastline_fc['features'])} coastline segments")
    return (coastline_fc,)


@app.cell
def _(OSM_CACHE, fetch_waterways):
    waterways = fetch_waterways(OSM_CACHE)
    print(f"  {len(waterways['features'])} waterway features")
    return (waterways,)


@app.cell
def _(JABODETABEK_BBOX, PROCESSED, coastline_fc, json, kel_fc, station_rows, waterways):
    """Bundle everything."""
    years = sorted({entry["year"] for s in station_rows for entry in s["annual"]})
    payload = {
        "bbox": list(JABODETABEK_BBOX),
        "year_range": [years[0], years[-1]] if years else [None, None],
        "baseline": "1991-2020",
        "stations": station_rows,
        "kelurahan": kel_fc,
        "coastline": coastline_fc,
        "waterways": waterways,
        "note": (
            "Each Jabodetabek kelurahan is assigned to its nearest WMO station. "
            "For the slider year, every kelurahan takes that station's actual "
            "Tmin/Tmax/Tmean (mode = absolute) or its anomaly vs the 1991-2020 "
            "baseline (mode = anomaly)."
        ),
    }
    out = PROCESSED / "jakarta_heat.json"
    out.write_text(json.dumps(payload))
    print(f"Wrote {out} ({out.stat().st_size / 1024:.1f} kB)")
    return


if __name__ == "__main__":
    app.run()
