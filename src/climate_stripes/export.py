"""D3-ready JSON writers — single source of truth for the schema."""

from __future__ import annotations

import json
import math
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import pandas as pd


def _clean(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    if pd.isna(value):
        return None
    return value


def temperature_series_payload(
    *,
    location_id: str,
    location_name: str,
    country: str,
    dataset: str,
    baseline: str,
    series: pd.Series,
    unit: str = "degC",
    metric: str = "annual_mean_temperature_anomaly",
    quality: dict[int, str] | None = None,
) -> dict[str, Any]:
    """Build the temperature payload — see README for the schema."""
    quality = quality or {}
    points = []
    for year, value in series.sort_index().items():
        cleaned = _clean(value)
        if cleaned is None:
            continue
        point: dict[str, Any] = {"year": int(year), "value": round(float(cleaned), 3)}
        if year in quality:
            point["quality"] = quality[year]
        points.append(point)
    return {
        "location_id": location_id,
        "location_name": location_name,
        "country": country,
        "dataset": dataset,
        "metric": metric,
        "baseline": baseline,
        "unit": unit,
        "series": points,
    }


def rainfall_series_payload(
    *,
    location_id: str,
    metric: str,
    dataset: str,
    baseline: str,
    series: pd.Series,
    events: Iterable[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    points = [
        {"year": int(y), "value": round(float(v), 2)}
        for y, v in series.sort_index().items()
        if _clean(v) is not None
    ]
    return {
        "location_id": location_id,
        "metric": metric,
        "baseline": baseline,
        "dataset": dataset,
        "series": points,
        "events": list(events or []),
    }


def write_json(path: str | Path, payload: Any) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
    return p
