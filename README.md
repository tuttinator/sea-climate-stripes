# climate-stripes-sea

[![CI](https://github.com/tuttinator/climate-stripes-sea/actions/workflows/ci.yml/badge.svg)](https://github.com/tuttinator/climate-stripes-sea/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python 3.12](https://img.shields.io/badge/python-3.12-blue.svg)](https://www.python.org/downloads/)
[![Style: ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)

Python notebooks + data pipeline for **Climate stripes for Indonesia and Southeast Asia** — published at [caleb-tutty.com/posts/d3-warming-stripes](https://caleb-tutty.com/posts/d3-warming-stripes).

The notebooks fetch and process climate data, the helpers do the shared maths,
the final Svelte D3 components live in the `caleb-tutty.com` blog repo. The
sibling [`kelurahan-analysis`](https://github.com/tuttinator/kelurahan-analysis)
repo carries the reusable Indonesian sub-national bits (GADM admin polygons,
OSM, NOAA GSOD, BPS demographics) for any future post that needs them.

## What's in this repo

| Path | Purpose |
| --- | --- |
| `notebooks/` | [marimo](https://marimo.io/) notebooks (`.py`, git-friendly), one per data source |
| `src/climate_stripes/` | shared helpers (anomaly maths, station QC, JSON export, data clients) |
| `data/raw/` | downloaded source data — **gitignored** |
| `data/processed/` | small JSON outputs committed to the repo |
| `data/geo/` | admin boundaries (Natural Earth, GADM) |
| `prototype/` | static HTML + plain JS scratchpad for D3 iteration |
| `outputs/` | symlink target consumed by the blog repo |

## Quick start

```bash
mise install                                       # python 3.12, uv
cp .env.example .env                               # only needed for ERA5-Land / MODIS notebooks
uv sync                                            # create .venv + install deps
uv run marimo edit notebooks/01_berkeley_earth_cities.py
```

To copy processed JSON into the blog's static assets:

```bash
make sync-blog
# or:
rsync -av data/processed/ ../caleb-tutty.com/static/data/climate-stripes/
```

## Notebooks

Status column shows what's working end-to-end (✅), scaffolded but blocked on
external work (🟡), and shipped against an alternate source (🔁).

| # | Notebook | Source | Status | Notes |
| - | -------- | ------ | ------ | ----- |
| 00 | `00_setup_and_geometries.py` | Natural Earth | ✅ | Admin polygons → Indonesian island masks |
| 01 | `01_berkeley_earth_cities.py` | [Berkeley Earth](https://berkeleyearth.org/temperature-city-list/) gridded NetCDF | ✅ | 21 cities + 8 countries, annual anomalies, three baselines |
| 02 | `02_chirps_rainfall.py` | [CHIRPS](https://www.chc.ucsb.edu/data/chirps) | 🟡 | Skeleton; CHC public mirror has no Asia subset, full global download is 7+ GB |
| 03 | `03_era5_land_islands.py` | Berkeley Earth gridded (in place of ERA5-Land) | 🔁 | Area-weighted island temperature anomaly. ERA5-Land path documented inside but auth-gated |
| 04 | `04_modis_night_lst_jakarta.py` | [Open-Meteo](https://open-meteo.com/) ERA5 + NOAA GSOD | 🔁 | Daily Tmin / Tmax / Tmean per city. MODIS LST path needs NASA Earthdata creds + per-kelurahan aggregation |
| 05 | `05_ecostress_jakarta_zoom.py` | ECOSTRESS L2 LSTE | 🟡 | Skeleton; needs NASA Earthdata + L2G ingestion |
| 06 | `06_ndvi_tree_cover_jakarta.py` | MOD13Q1 NDVI | 🟡 | Skeleton; needs NASA Earthdata + kelurahan aggregation |
| 07 | `07_bmkg_station_validation.py` | NOAA GSOD (BMKG via WMO) | ✅ | Jakarta / Tanjung Priok station vs BE gridded vs ERA5 |
| 08 | `08_enso_events.py` | [NOAA CPC ONI](https://www.cpc.ncep.noaa.gov/data/indices/oni.ascii.txt), BoM IOD, curated haze | ✅ | Year-by-year ENSO + IOD + haze overlay |
| 09 | `09_jakarta_heat_map.py` | NOAA GSOD + BE gridded + OSM Overpass + GADM | ✅ | Jakarta stations + Voronoi kelurahan + waterways bundled for the heat map |

### What's actually live on the post

Per the [current blog post](https://caleb-tutty.com/posts/d3-warming-stripes),
the published page is intentionally focused on two figures: the **21-city
warming-stripes hero** and the **SEA / AU / NZ barcode** comparison. The
Jakarta-station heat map (notebook 09) is built and ready but withheld from the
shipping post pending more design iteration. The other in-progress notebooks
(islands, ENSO timeline, BMKG validation, night heat) are wired against working
components in the blog repo — see the commented-out `<JakartaStationsMap />`
import in the `.svx` for the wiring pattern.

## A note on 2026 ENSO labelling

The May 2026 [NOAA CPC outlook](https://www.cpc.ncep.noaa.gov/products/analysis_monitoring/lanina/enso_evolution-status-fcsts-web.pdf)
gave an 82% chance of El Niño in May–Jul 2026 and 96% in Dec 2026–Feb 2027.
[BMKG](https://www.bmkg.go.id) signalled El Niño development for the second
half of 2026. The visualisation labels 2026 as a **forecast**, not an observed
event.

## BMKG manual download workflow

The BMKG Data Online portal has no public API. NOAA GSOD (notebook 07) covers
the same WMO-reported stations 1973–present without auth. For the older
Kemayoran / Halim records that GSOD misses:

1. Register at https://dataonline.bmkg.go.id/
2. Use **Ketersediaan Data** to find long-record stations.
3. Download daily data per station as CSV / XLS.
4. Drop the files into `data/raw/bmkg/<station_slug>/`.
5. Re-run `notebooks/07_bmkg_station_validation.py`.

Initial target stations: Kemayoran (Jakarta, 1949–1987), Polonia (Medan),
Ngurah Rai (Denpasar).

## D3-ready JSON schemas

`src/climate_stripes/export.py` is the single source of truth for these shapes.

Temperature:

```json
{
  "location_id": "jakarta",
  "location_name": "Jakarta",
  "country": "Indonesia",
  "dataset": "Berkeley Earth (gridded)",
  "metric": "annual_mean_temperature_anomaly",
  "baseline": "1961-2010",
  "unit": "degC",
  "series": [{ "year": 1866, "value": -0.82, "quality": "estimated" }]
}
```

Rainfall:

```json
{
  "location_id": "java",
  "metric": "annual_rainfall_anomaly_pct",
  "baseline": "1991-2020",
  "dataset": "CHIRPS",
  "series": [{ "year": 1981, "value": 4.2 }],
  "events": [{ "year": 1997, "type": "el_nino", "label": "Strong El Niño" }]
}
```

Multi-source diurnal (per-city Tmin / Tmax / Tmean):

```json
{
  "baseline": "1961-2010",
  "dataset": "Open-Meteo (ERA5)",
  "metrics_available": ["tmin", "tmax", "tmean"],
  "unit": "degC",
  "locations": [
    {
      "location_id": "jakarta",
      "location_name": "Jakarta",
      "country": "Indonesia",
      "dataset": "Open-Meteo (ERA5 reanalysis)",
      "baseline": "1961-2010",
      "metrics": {
        "tmin": [{ "year": 1940, "value": -0.32 }],
        "tmax": [{ "year": 1940, "value": -0.11 }],
        "tmean": [{ "year": 1940, "value": -0.22 }]
      }
    }
  ]
}
```

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). PRs welcome — especially anything that
unblocks CHIRPS rainfall, MODIS night-LST kelurahan aggregation, or extends the
BMKG record before 1973.

## Licences

| Source | License |
| --- | --- |
| [Berkeley Earth](https://berkeleyearth.org) | CC BY 4.0 |
| [CHIRPS](https://www.chc.ucsb.edu/data/chirps) | public domain |
| [ERA5 / ERA5-Land](https://cds.climate.copernicus.eu/) (via Copernicus or Open-Meteo) | Copernicus Climate Change Service licence |
| [MODIS / ECOSTRESS](https://www.earthdata.nasa.gov/) | NASA open data |
| [NOAA GSOD](https://www.ncei.noaa.gov/products/land-based-station/global-summary-day) | US Government work / public domain |
| [BMKG](https://www.bmkg.go.id) | public, attribution required |
| [Natural Earth](https://www.naturalearthdata.com/) | public domain |
| [GADM](https://gadm.org/) | free for academic / non-commercial use |
| [OpenStreetMap](https://www.openstreetmap.org/) | ODbL |
| This repo's code | [MIT](LICENSE) |

## Citation

If you build on this work, please link back to the blog post or this repo —
or use the GitHub *Cite this repository* button (powered by `CITATION.cff`)
if and when one ships.
