"""Indonesia island geometries from Natural Earth admin-1 provinces.

Provinces map to one of six island groups. The classification is regional rather
than strictly geological — Bali sits with Nusa Tenggara, the Riau and Bangka-Belitung
archipelagos with Sumatra — to keep the small-multiples narrative readable.
"""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import geopandas as gpd
import requests

NE_URL = "https://naciscdn.org/naturalearth/10m/cultural/ne_10m_admin_1_states_provinces.zip"

# Province → island. Names follow Natural Earth's "name" field (English).
# Multiple spellings/aliases handled below to absorb the usual NE quirks.
ISLANDS: dict[str, str] = {
    # Sumatra
    "Aceh": "sumatra",
    "Sumatera Utara": "sumatra",
    "North Sumatra": "sumatra",
    "Sumatera Barat": "sumatra",
    "West Sumatra": "sumatra",
    "Riau": "sumatra",
    "Riau Islands": "sumatra",
    "Kepulauan Riau": "sumatra",
    "Jambi": "sumatra",
    "Sumatera Selatan": "sumatra",
    "South Sumatra": "sumatra",
    "Bangka-Belitung": "sumatra",
    "Bangka Belitung": "sumatra",
    "Kepulauan Bangka Belitung": "sumatra",
    "Bengkulu": "sumatra",
    "Lampung": "sumatra",
    # Java
    "Banten": "java",
    "Jakarta Raya": "java",
    "DKI Jakarta": "java",
    "Daerah Khusus Ibukota Jakarta": "java",
    "Jawa Barat": "java",
    "West Java": "java",
    "Jawa Tengah": "java",
    "Central Java": "java",
    "Yogyakarta": "java",
    "Daerah Istimewa Yogyakarta": "java",
    "Jawa Timur": "java",
    "East Java": "java",
    # Bali & Nusa Tenggara
    "Bali": "nusa_tenggara",
    "Nusa Tenggara Barat": "nusa_tenggara",
    "West Nusa Tenggara": "nusa_tenggara",
    "Nusa Tenggara Timur": "nusa_tenggara",
    "East Nusa Tenggara": "nusa_tenggara",
    # Kalimantan
    "Kalimantan Barat": "kalimantan",
    "West Kalimantan": "kalimantan",
    "Kalimantan Tengah": "kalimantan",
    "Central Kalimantan": "kalimantan",
    "Kalimantan Selatan": "kalimantan",
    "South Kalimantan": "kalimantan",
    "Kalimantan Timur": "kalimantan",
    "East Kalimantan": "kalimantan",
    "Kalimantan Utara": "kalimantan",
    "North Kalimantan": "kalimantan",
    # Sulawesi
    "Sulawesi Utara": "sulawesi",
    "North Sulawesi": "sulawesi",
    "Sulawesi Tengah": "sulawesi",
    "Central Sulawesi": "sulawesi",
    "Sulawesi Selatan": "sulawesi",
    "South Sulawesi": "sulawesi",
    "Sulawesi Tenggara": "sulawesi",
    "Southeast Sulawesi": "sulawesi",
    "Gorontalo": "sulawesi",
    "Sulawesi Barat": "sulawesi",
    "West Sulawesi": "sulawesi",
    # Maluku & Papua (grouped as "papua")
    "Maluku": "papua",
    "Maluku Utara": "papua",
    "North Maluku": "papua",
    "Papua Barat": "papua",
    "West Papua": "papua",
    "Papua": "papua",
    "Papua Tengah": "papua",
    "Central Papua": "papua",
    "Papua Pegunungan": "papua",
    "Highland Papua": "papua",
    "Papua Selatan": "papua",
    "South Papua": "papua",
    "Papua Barat Daya": "papua",
    "Southwest Papua": "papua",
}

ISLAND_LABELS: dict[str, str] = {
    "sumatra": "Sumatra",
    "java": "Java",
    "kalimantan": "Kalimantan",
    "sulawesi": "Sulawesi",
    "nusa_tenggara": "Bali & Nusa Tenggara",
    "papua": "Maluku & Papua",
}


def download_ne_provinces(cache_dir: Path) -> Path:
    cache_dir.mkdir(parents=True, exist_ok=True)
    shp = cache_dir / "ne_10m_admin_1_states_provinces.shp"
    if shp.exists():
        return shp
    print(f"Downloading {NE_URL} ...")
    resp = requests.get(NE_URL, timeout=120)
    resp.raise_for_status()
    with zipfile.ZipFile(io.BytesIO(resp.content)) as z:
        z.extractall(cache_dir)
    return shp


def load_indonesia_islands(cache_dir: Path) -> gpd.GeoDataFrame:
    """Return one polygon per island group (dissolved provinces)."""
    shp = download_ne_provinces(cache_dir)
    gdf = gpd.read_file(shp)
    idn = gdf[gdf["admin"] == "Indonesia"].copy()
    name_col = next(c for c in ("name", "name_en", "name_local") if c in idn.columns)
    idn["island"] = idn[name_col].map(ISLANDS)
    unmatched = sorted(set(idn.loc[idn["island"].isna(), name_col]))
    if unmatched:
        raise ValueError(
            f"Indonesian provinces not mapped to an island: {unmatched}. "
            "Update ISLANDS in geometries.py."
        )
    islands = (
        idn.dissolve(by="island", as_index=False)
        .assign(label=lambda d: d["island"].map(ISLAND_LABELS))
        .loc[:, ["island", "label", "geometry"]]
    )
    return islands
