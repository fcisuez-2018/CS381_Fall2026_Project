# joins all sources into one weather csv

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pandas as pd

from scpp.gridfetch.archives import fetch_land_cover, fetch_regions, fetch_temperature, fetch_terrain
from scpp.gridfetch.radiation import Node, RadiationCache, fetch_radiation, typical_day
from scpp.spatial.geometry import inside_reserve
from scpp.spatial.regions import REGIONS_FILE, load_regions, region_of

YEAR = 2025
STEPS = (0.1, 0.05)
GRID_FILE = "weather/satellite_grid_2025.csv"
CATALOG = "EUMETSAT_SARAH3 + ERA5_LAND"
BANDS = "shortwave_radiation,temperature_2m"


# grid points inside the regions
def grid_nodes(regions: list[dict], step: float) -> list[Node]:
    bounds = [region["bounds"] for region in regions]

    def axis_of(name: str) -> np.ndarray:
        first, last = min(b[f"min_{name}"] for b in bounds), max(b[f"max_{name}"] for b in bounds)
        return np.arange(np.floor(first / step), np.ceil(last / step) + 1)

    rows, columns = axis_of("lat"), axis_of("lon")
    longitude, latitude = (axis.ravel() for axis in np.meshgrid((columns * step).round(2), (rows * step).round(2)))
    inside = region_of(regions, latitude, longitude) != None  # noqa: E711
    return [(float(a), float(o)) for a, o in zip(latitude[inside], longitude[inside], strict=True)]


# one row per cell, month and hour. cells with gaps are left out
def assemble(nodes: list[Node], cache: RadiationCache, year: int, temperature: dict, terrain: dict,
             land_cover: dict) -> tuple[pd.DataFrame, list[Node]]:
    frames, dropped = [], []
    for node in nodes:
        sun = np.concatenate([typical_day(cache.values[year, month, node]) for month in range(1, 13)])
        air = np.concatenate([temperature[month, node] for month in range(1, 13)])
        if not (np.isfinite(sun).all() and np.isfinite(air).all()):
            dropped.append(node)
            continue
        lat, lon = node
        height, slope = terrain[node]
        cell = f"cell-{lat:.2f}-{lon:.2f}"
        times = [f"{year}-{month:02d}-15T{hour:02d}:00:00Z" for month in range(1, 13) for hour in range(24)]
        frames.append(pd.DataFrame({
            "record_id": [f"{cell}-{time[5:7]}{time[11:13]}" for time in times], "timestamp": times,
            "latitude": lat, "longitude": lon, "site_id": cell, "G_irrad": sun.round(1), "T_air_c": air.round(2),
            "elevation_m": round(height), "slope_deg": round(slope, 2), "land_cover_class": land_cover[node],
            "is_protected": bool(inside_reserve(np.array([lat]), np.array([lon]))[0]),
            "source_catalog": CATALOG, "source_bands": BANDS,
        }))
    return pd.concat(frames, ignore_index=True), dropped


def build_grid(data_dir: Path, cache_dir: Path, *, step: float = 0.1, say: Callable[[str], None] = print) -> Path:
    regions_path = data_dir / REGIONS_FILE
    if not regions_path.is_file():
        regions_path.parent.mkdir(parents=True, exist_ok=True)
        regions_path.write_text(json.dumps(fetch_regions(), ensure_ascii=False, separators=(",", ":")) + "\n",
                                encoding="utf-8")
    regions = load_regions(data_dir)["regions"]
    nodes = grid_nodes(regions, step)
    say(f"{len(nodes)} cells of {step} degrees")
    cache = RadiationCache(cache_dir / "sarah3.jsonl")
    missing = sum((YEAR, month, node) not in cache.values for node in nodes for month in range(1, 13))
    say(f"{missing} of {len(nodes) * 12} radiation answers still to fetch, at most 9,300 a day")
    fetch_radiation(cache, nodes, YEAR, say)
    say("Reading air temperature")
    temperature = fetch_temperature(nodes, YEAR)
    say("Reading elevation and land cover")
    terrain, land_cover = fetch_terrain(nodes), fetch_land_cover(nodes, step)
    frame, dropped = assemble(nodes, cache, YEAR, temperature, terrain, land_cover)
    target = data_dir / GRID_FILE
    target.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(target, index=False, lineterminator="\n")
    say(f"Wrote {len(frame)} rows for {len(nodes) - len(dropped)} cells to {target.name}")
    if dropped:
        say(f"Left out {len(dropped)} cells with no weather value: "
            + ", ".join(f"{lat:.2f} {lon:.2f}" for lat, lon in dropped))
    return target
