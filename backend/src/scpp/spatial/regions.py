# finds which region a point is in

from __future__ import annotations

import functools
import json
from pathlib import Path
from typing import Any

import numpy as np

REGION_IDS = ("suez", "ismailia", "port_said", "sinai")
REGIONS_FILE = "regions/map_regions.json"


@functools.lru_cache(maxsize=4)
def load_regions(data_dir: Path) -> dict[str, Any]:
    return json.loads((data_dir / REGIONS_FILE).read_text(encoding="utf-8"))


# even odd test, works with holes too
def inside_outline(outline: dict[str, Any], latitude: np.ndarray, longitude: np.ndarray) -> np.ndarray:
    polygons = [outline["coordinates"]] if outline["type"] == "Polygon" else outline["coordinates"]
    inside = np.zeros(len(latitude), dtype=bool)
    for polygon in polygons:
        for ring in polygon:
            x, y = np.asarray(ring, dtype=float).T
            for x1, y1, x2, y2 in zip(x[:-1], y[:-1], x[1:], y[1:], strict=True):
                if y1 == y2:
                    continue
                crosses = (y1 > latitude) != (y2 > latitude)
                inside ^= crosses & (longitude < (x2 - x1) * (latitude - y1) / (y2 - y1) + x1)
    return inside


# None if outside all of them
def region_of(regions: list[dict[str, Any]], latitude: np.ndarray, longitude: np.ndarray) -> np.ndarray:
    result = np.full(len(latitude), None, dtype=object)
    for region in regions:
        hit = inside_outline(region["outline"], latitude, longitude)
        result[hit & (result == None)] = region["id"]  # noqa: E711
    return result
