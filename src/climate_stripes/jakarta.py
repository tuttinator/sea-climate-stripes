"""Jakarta-specific helpers: GADM kelurahan polygons, OSM waterways, WMO stations."""

from __future__ import annotations

import io
import json
import zipfile
from dataclasses import dataclass
from pathlib import Path

import geopandas as gpd
import pandas as pd
import requests

GADM_IDN_4_URL = "https://geodata.ucdavis.edu/gadm/gadm4.1/json/gadm41_IDN_4.json.zip"
NE_COASTLINE_URL = "https://naciscdn.org/naturalearth/10m/physical/ne_10m_coastline.zip"
OVERPASS_URLS = (
    "https://overpass.private.coffee/api/interpreter",
    "https://overpass.openstreetmap.fr/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
)

# Tight Jakarta bbox — used for Overpass waterway query, NOT for map fitSize.
JAKARTA_BBOX = (106.65, -6.40, 107.00, -6.05)
# Wider Jabodetabek bbox — used to crop coastline + as the map's viewport.
JABODETABEK_BBOX = (106.30, -6.70, 107.20, -6.00)

# (province → list of NAME_2 values to include). KepulauanSeribu is the offshore
# DKI archipelago — dropped because it drags the map's fitSize 100 km north.
JABODETABEK_FILTER: dict[str, tuple[str, ...]] = {
    "JakartaRaya": (
        "JakartaBarat",
        "JakartaPusat",
        "JakartaSelatan",
        "JakartaTimur",
        "JakartaUtara",
    ),
    "JawaBarat": ("Bogor", "KotaBogor", "Depok", "Bekasi", "KotaBekasi"),
    "Banten": ("Tangerang", "KotaTangerang", "TangerangSelatan"),
}


@dataclass(frozen=True)
class JakartaStation:
    """One WMO station in or near Jakarta."""

    id: str  # 11-char USAF+WBAN
    name: str  # short display name
    lat: float
    lon: float
    year_start: int
    year_end: int
    operating: bool  # still reporting?


# Ten Jakarta-area WMO stations confirmed in NOAA ISD-history. The 'operating'
# flag distinguishes long records that ended (Kemayoran, Halim 99999, Bogor) from
# stations still reporting today.
JAKARTA_STATIONS: list[JakartaStation] = [
    # ──── DKI Jakarta proper ────
    JakartaStation("96741099999", "Tanjung Priok (port)", -6.10, 106.867, 1973, 2025, True),
    JakartaStation("96743099999", "Kemayoran (historical)", -6.15, 106.85, 1949, 1987, False),
    JakartaStation("96745099999", "Jakarta Observatory", -6.183, 106.833, 1942, 2025, True),
    JakartaStation("96747099999", "Halim (historical)", -6.267, 106.891, 1946, 1997, False),
    JakartaStation("96749099999", "Soekarno-Hatta (west)", -6.126, 106.656, 1985, 2025, True),
    # ──── Greater Jakarta ────
    JakartaStation("96739099999", "Tangerang/Budiarto", -6.30, 106.567, 1952, 2025, True),
    JakartaStation("96742999999", "Soekarno-Hatta (old)", -6.15, 106.717, 1985, 1990, False),
    JakartaStation("96749500000", "Halim (post-2005)", -6.267, 106.891, 2005, 2025, True),
    JakartaStation("96753099999", "Bogor / Dermaga", -6.50, 106.75, 1973, 1997, False),
    JakartaStation("96755099999", "Bogor / Atang Sanjaya", -6.55, 106.90, 1950, 1997, False),
]


def download_gadm_idn_kelurahan(cache_dir: Path) -> gpd.GeoDataFrame:
    """Download GADM Indonesia level-4 (kelurahan/desa) and return a GeoDataFrame.

    Filters to DKI Jakarta on read. Cached.
    """
    cache_dir.mkdir(parents=True, exist_ok=True)
    json_path = cache_dir / "gadm41_IDN_4.json"
    if not json_path.exists():
        print(f"Downloading {GADM_IDN_4_URL} (~8 MB) …")
        r = requests.get(GADM_IDN_4_URL, timeout=180)
        r.raise_for_status()
        with zipfile.ZipFile(io.BytesIO(r.content)) as z:
            members = z.namelist()
            target = next((m for m in members if m.endswith(".json")), None)
            if target is None:
                raise RuntimeError(f"GADM ZIP has no JSON: {members}")
            json_path.write_bytes(z.read(target))
    gdf = gpd.read_file(json_path)
    return gdf


def dki_kelurahan(cache_dir: Path) -> gpd.GeoDataFrame:
    """Return GADM level-4 polygons filtered to DKI Jakarta province."""
    gdf = download_gadm_idn_kelurahan(cache_dir)
    candidates = ("JakartaRaya", "Jakarta Raya", "Jakarta", "DKI Jakarta")
    mask = gdf["NAME_1"].isin(candidates) if "NAME_1" in gdf.columns else None
    if mask is None or mask.sum() == 0:
        raise RuntimeError("Couldn't find DKI Jakarta in GADM. Columns: " + ", ".join(gdf.columns))
    return gdf.loc[mask].copy().reset_index(drop=True)


def jabodetabek_kelurahan(cache_dir: Path) -> gpd.GeoDataFrame:
    """Return GADM level-4 polygons across Greater Jakarta (Jabodetabek).

    Includes DKI (minus Kepulauan Seribu), Bogor, Depok, Bekasi, Tangerang and
    Tangerang Selatan. KotaBogor/KotaBekasi/KotaTangerang explicitly included
    where GADM splits kota from kabupaten.
    """
    gdf = download_gadm_idn_kelurahan(cache_dir)
    parts = []
    for prov, kotas in JABODETABEK_FILTER.items():
        sub = gdf[(gdf["NAME_1"] == prov) & (gdf["NAME_2"].isin(kotas))]
        parts.append(sub)
    return gpd.GeoDataFrame(pd.concat(parts, ignore_index=True), crs=gdf.crs).reset_index(drop=True)


def download_coastline(
    cache_dir: Path, bbox: tuple[float, float, float, float] | None = None
) -> gpd.GeoDataFrame:
    """Download Natural Earth 10m coastline; optionally crop to a bbox."""
    import io as _io
    import zipfile as _zip

    cache_dir.mkdir(parents=True, exist_ok=True)
    shp = cache_dir / "ne_10m_coastline.shp"
    if not shp.exists():
        print(f"Downloading {NE_COASTLINE_URL} …")
        r = requests.get(NE_COASTLINE_URL, timeout=120)
        r.raise_for_status()
        with _zip.ZipFile(_io.BytesIO(r.content)) as z:
            z.extractall(cache_dir)
    gdf = gpd.read_file(shp)
    if bbox is not None:
        from shapely.geometry import box as _box

        clip = _box(*bbox)
        gdf = gdf[gdf.intersects(clip)].copy()
        gdf["geometry"] = gdf.geometry.intersection(clip)
        gdf = gdf[~gdf.geometry.is_empty].reset_index(drop=True)
    return gdf


def fetch_waterways(cache_dir: Path) -> dict:
    """Pull Jakarta rivers + major canals from OSM Overpass; return GeoJSON FeatureCollection."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    cached = cache_dir / "jakarta_waterways.geojson"
    if cached.exists() and cached.stat().st_size > 0:
        return json.loads(cached.read_text())
    lon_min, lat_min, lon_max, lat_max = JAKARTA_BBOX
    query = (
        "[out:json][timeout:90];"
        "("
        f'way["waterway"="river"]({lat_min},{lon_min},{lat_max},{lon_max});'
        f'way["waterway"="canal"]({lat_min},{lon_min},{lat_max},{lon_max});'
        ");"
        "out geom;"
    )
    raw = None
    last_err: Exception | None = None
    for url in OVERPASS_URLS:
        print(f"  Querying Overpass {url} …")
        try:
            r = requests.post(url, data={"data": query}, timeout=240)
            r.raise_for_status()
            raw = r.json()
            break
        except (requests.RequestException, ValueError) as e:
            print(f"    failed: {e}")
            last_err = e
            continue
    if raw is None:
        raise RuntimeError(f"All Overpass mirrors failed; last error: {last_err}")
    # Convert Overpass 'way' objects with 'geometry' to GeoJSON LineString features,
    # simplified to ~30m tolerance to keep the shipped JSON tractable.
    from shapely.geometry import LineString
    from shapely.geometry import mapping as _mapping

    SIMPLIFY_TOLERANCE_DEG = 0.0003  # ≈ 30 m at Jakarta's latitude
    MIN_POINTS = 3
    features = []
    for el in raw.get("elements", []):
        if el.get("type") != "way" or "geometry" not in el:
            continue
        coords = [(pt["lon"], pt["lat"]) for pt in el["geometry"]]
        if len(coords) < MIN_POINTS:
            continue
        line = LineString(coords).simplify(SIMPLIFY_TOLERANCE_DEG, preserve_topology=False)
        if line.is_empty or len(list(line.coords)) < 2:
            continue
        tags = el.get("tags", {})
        features.append(
            {
                "type": "Feature",
                "geometry": _mapping(line),
                "properties": {
                    "name": tags.get("name"),
                    "waterway": tags.get("waterway"),
                    "osm_id": el.get("id"),
                },
            }
        )
    fc = {"type": "FeatureCollection", "features": features}
    cached.write_text(json.dumps(fc))
    return fc
