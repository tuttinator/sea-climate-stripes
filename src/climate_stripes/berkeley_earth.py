"""Berkeley Earth fetcher + parser.

The S3 hosts ``Local/TAVG/Text/{LAT}{N|S}-{LON}{E|W}-TAVG-Trend.txt`` for city-scale
samples of the BE temperature field, and ``Regional/TAVG/{slug}-TAVG-Trend.txt`` for
country/region averages. Files are anomalies vs the 1951–1980 baseline; we re-baseline
to the user's choice in :mod:`climate_stripes.anomalies`.

The bundled :data:`CITY_COORDS` and :data:`COUNTRY_SLUGS` are confirmed available as of
the January 2021 BE analysis run. Coordinates that aren't in BE's curated index will
404, so don't add new entries without checking the city-list HTML first.
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import requests

S3_BASE = "https://berkeley-earth-temperature.s3.us-west-1.amazonaws.com"


@dataclass(frozen=True)
class City:
    """Reference to one of BE's ~100 curated city files on S3.

    Only used by the legacy per-city S3 fetcher. For the production pipeline we
    use :data:`CITY_CENTROIDS` and sample the gridded NetCDF instead — that
    works for any city (not just BE's curated set) and is current through the
    latest gridded analysis (2024 at the time of writing).
    """

    id: str
    name: str
    country: str
    be_coord: str  # e.g. "5.63S-106.55E", matches BE's S3 path
    iso_country: str


CITY_COORDS: list[City] = [
    City("jakarta", "Jakarta", "Indonesia", "5.63S-106.55E", "ID"),
    City("surabaya", "Surabaya", "Indonesia", "7.23S-112.70E", "ID"),
    City("singapore", "Singapore", "Singapore", "0.80N-103.66E", "SG"),
    City("bangkok", "Bangkok", "Thailand", "13.66N-99.91E", "TH"),
    City("manila", "Manila", "Philippines", "15.27N-120.83E", "PH"),
    City("hcmc", "Ho Chi Minh City", "Vietnam", "10.45N-107.18E", "VN"),
    City("sydney", "Sydney", "Australia", "34.56S-151.78E", "AU"),
]


@dataclass(frozen=True)
class CityCentroid:
    """City centroid for sampling gridded products (BE NetCDF, ERA5, etc.).

    ``lat`` and ``lon`` are decimal degrees of the city's centre. ``gsod_station``
    is an optional WMO ID for the closest long-record station — used as a backup
    diurnal source when ERA5 reanalysis is rate-limited.
    """

    id: str
    name: str
    country: str
    lat: float
    lon: float
    iso_country: str
    gsod_station: str | None = None


# Ordered by region, then population, so the hero dropdown reads naturally.
# gsod_station is the WMO ID of the nearest long-record station in NOAA's ISD index.
CITY_CENTROIDS: list[CityCentroid] = [
    # Indonesia
    CityCentroid(
        "jakarta", "Jakarta", "Indonesia", -6.21, 106.85, "ID", "96741099999"
    ),  # Tanjung Priok
    CityCentroid("surabaya", "Surabaya", "Indonesia", -7.25, 112.75, "ID", "96935099999"),  # Juanda
    CityCentroid("bandung", "Bandung", "Indonesia", -6.91, 107.61, "ID", "96783099999"),
    CityCentroid("medan", "Medan", "Indonesia", 3.59, 98.67, "ID", "96035099999"),  # Polonia
    CityCentroid(
        "semarang", "Semarang", "Indonesia", -6.97, 110.42, "ID", "96839099999"
    ),  # Ahmad Yani
    CityCentroid(
        "makassar", "Makassar", "Indonesia", -5.13, 119.40, "ID", "97180099999"
    ),  # Hasanuddin
    CityCentroid(
        "denpasar", "Denpasar", "Indonesia", -8.65, 115.22, "ID", "97230099999"
    ),  # Ngurah Rai
    CityCentroid("padang", "Padang", "Indonesia", -0.95, 100.35, "ID", "96163099999"),
    # Wider SEA
    CityCentroid("singapore", "Singapore", "Singapore", 1.35, 103.81, "SG", "48698099999"),
    CityCentroid("kl", "Kuala Lumpur", "Malaysia", 3.14, 101.69, "MY", "48647099999"),  # Subang
    CityCentroid(
        "bangkok", "Bangkok", "Thailand", 13.75, 100.50, "TH", "48456099999"
    ),  # Don Mueang
    CityCentroid("manila", "Manila", "Philippines", 14.60, 120.98, "PH", "98429099999"),
    CityCentroid(
        "hcmc", "Ho Chi Minh City", "Vietnam", 10.82, 106.63, "VN", "48900099999"
    ),  # Tan Son Nhat
    CityCentroid("hanoi", "Hanoi", "Vietnam", 21.03, 105.85, "VN", "48820099999"),  # Noi Bai
    # Australia
    CityCentroid(
        "sydney", "Sydney", "Australia", -33.87, 151.21, "AU", "94768099999"
    ),  # Observatory Hill
    CityCentroid(
        "melbourne", "Melbourne", "Australia", -37.81, 144.96, "AU", "94866099999"
    ),  # Intl
    CityCentroid("brisbane", "Brisbane", "Australia", -27.47, 153.03, "AU", "94576099999"),
    CityCentroid("perth", "Perth", "Australia", -31.95, 115.86, "AU", "94608099999"),  # Metro
    # New Zealand
    CityCentroid(
        "auckland", "Auckland", "New Zealand", -36.85, 174.76, "NZ", "93119099999"
    ),  # Intl
    CityCentroid(
        "wellington", "Wellington", "New Zealand", -41.29, 174.78, "NZ", "93436099999"
    ),  # Intl
    CityCentroid(
        "christchurch", "Christchurch", "New Zealand", -43.53, 172.64, "NZ", "93780099999"
    ),  # Intl
]


COUNTRY_SLUGS: dict[str, str] = {
    "indonesia": "Indonesia",
    "malaysia": "Malaysia",
    "singapore": "Singapore",
    "thailand": "Thailand",
    "vietnam": "Vietnam",
    "philippines": "Philippines",
    "australia": "Australia",
    "new-zealand": "New Zealand",
}


def city_url(city: City) -> str:
    return f"{S3_BASE}/Local/TAVG/Text/{city.be_coord}-TAVG-Trend.txt"


def country_url(slug: str) -> str:
    return f"{S3_BASE}/Regional/TAVG/{slug}-TAVG-Trend.txt"


def fetch(url: str, cache_dir: Path) -> str:
    """Download ``url`` to ``cache_dir`` and return its text, caching by filename."""
    cache_dir.mkdir(parents=True, exist_ok=True)
    cached = cache_dir / url.rsplit("/", 1)[-1]
    if cached.exists() and cached.stat().st_size > 0:
        return cached.read_text()
    resp = requests.get(url, timeout=60)
    resp.raise_for_status()
    cached.write_text(resp.text)
    return resp.text


def parse_tavg_trend(text: str) -> pd.DataFrame:
    """Parse a BE ``-TAVG-Trend.txt`` body into a monthly DataFrame.

    Returns columns: ``year`` (int), ``month`` (int), ``value`` (monthly anomaly °C,
    relative to BE's 1951–1980 baseline), ``unc`` (1-sigma uncertainty in °C).
    """
    rows = [
        line for line in text.splitlines() if line.strip() and not line.lstrip().startswith("%")
    ]
    df = pd.read_csv(
        io.StringIO("\n".join(rows)),
        sep=r"\s+",
        header=None,
        usecols=[0, 1, 2, 3],
        names=["year", "month", "value", "unc"],
        na_values=["NaN"],
    )
    df["year"] = df["year"].astype(int)
    df["month"] = df["month"].astype(int)
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    df["unc"] = pd.to_numeric(df["unc"], errors="coerce")
    return df
