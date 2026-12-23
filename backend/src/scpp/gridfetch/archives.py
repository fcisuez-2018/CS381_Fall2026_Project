# region borders, temperature, terrain and land cover

from __future__ import annotations

import json
import math
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from typing import Any

import numpy as np

from scpp.gridfetch.radiation import DAYS, FIRST_DAY, Node

BOUNDARIES = "https://www.geoboundaries.org/api/current/gbOpen/EGY/ADM1/"
WORLDCOVER = (
    "/vsicurl/https://esa-worldcover.s3.eu-central-1.amazonaws.com/v200/2021/map/"
    "ESA_WorldCover_10m_2021_v200_{tile}_Map.tif"
)
REGIONS = {
    "suez": ("Suez", ("Suez",)),
    "ismailia": ("Ismailia", ("Ismailia",)),
    "port_said": ("Port Said", ("Port Said",)),
    "sinai": ("Whole of Sinai", ("North Sinai", "South Sinai")),
}
CHUNK_HOURS = 504  # one temperature file in the archive holds three weeks


def _json(url: str) -> Any:
    request = urllib.request.Request(url, headers={"User-Agent": "scpp-fetch-grid"})
    with urllib.request.urlopen(request, timeout=90) as response:
        return json.load(response)


def fetch_regions() -> dict[str, Any]:
    from shapely.geometry import mapping, shape
    from shapely.ops import unary_union

    about = _json(BOUNDARIES)
    features = _json(about["simplifiedGeometryGeoJSON"])["features"]
    areas = {item["properties"]["shapeName"].lower(): shape(item["geometry"]).buffer(0) for item in features}
    regions = []
    for region_id, (label, wanted) in REGIONS.items():
        parts = [area for name, area in areas.items() if any(w.lower() in name for w in wanted)]
        if len(parts) != len(wanted):
            raise RuntimeError(f"Expected {', '.join(wanted)} in the boundaries, found {len(parts)} areas")
        area = unary_union(parts).buffer(0.004).buffer(-0.004).simplify(0.004)
        west, south, east, north = (round(v, 3) for v in area.bounds)
        outline = json.loads(json.dumps(mapping(area)), parse_float=lambda text: round(float(text), 4))
        regions.append({
            "id": region_id, "label": label,
            "bounds": {"min_lat": south, "max_lat": north, "min_lon": west, "max_lon": east}, "outline": outline,
        })
    return {
        "attribution": f"Boundaries: geoBoundaries {about['boundaryYearRepresented']}, "
                       f"from {about['boundarySource']}, {about['boundaryLicense']}",
        "source": BOUNDARIES, "license": about["boundaryLicense"], "regions": regions,
    }


def _archive():
    import s3fs
    from omfiles import OmFileReader

    files = s3fs.S3FileSystem(anon=True)
    return lambda name: OmFileReader.from_fsspec(files, f"openmeteo/data/{name}")


# mean temperature per hour and month, NaN over sea
def fetch_temperature(nodes: list[Node], year: int) -> dict[tuple[int, Node], np.ndarray]:
    open_file = _archive()
    lat = np.array([round((a + 90) * 10) for a, _ in nodes])
    lon = np.array([round((o + 180) * 10) for _, o in nodes])
    box = slice(lat.min(), lat.max() + 1), slice(lon.min(), lon.max() + 1)

    def month_table(month: int) -> np.ndarray:
        begin = int(datetime(year, month, FIRST_DAY, tzinfo=UTC).timestamp()) // 3600
        hours = np.arange(begin, begin + DAYS * 24 + 1)
        parts = []
        for chunk in range(hours[0] // CHUNK_HOURS, hours[-1] // CHUNK_HOURS + 1):
            wanted = hours[hours // CHUNK_HOURS == chunk] - chunk * CHUNK_HOURS
            reader = open_file(f"copernicus_era5_land/temperature_2m/chunk_{chunk}.om")
            if reader.shape[2] != CHUNK_HOURS:
                raise RuntimeError("The temperature archive has an unexpected layout")
            parts.append(reader[box[0], box[1], slice(int(wanted[0]), int(wanted[-1]) + 1)])
        table = np.concatenate(parts, axis=2)
        # radiation is an hourly mean, so take the temperature at the half hour
        middle = (table[:, :, :-1] + table[:, :, 1:]) / 2
        return middle.reshape(*middle.shape[:2], DAYS, 24).mean(axis=2)

    with ThreadPoolExecutor(12) as pool:  # the time goes into waiting for many small reads
        tables = list(pool.map(month_table, range(1, 13)))
    return {
        (month + 1, node): tables[month][a - lat.min(), o - lon.min()]
        for month in range(12) for node, a, o in zip(nodes, lat, lon, strict=True)
    }


# slope from the 8 heights around
def slope_deg(heights: np.ndarray, latitude: float, step: float = 0.01) -> float:
    dx, dy = 111_320 * math.cos(math.radians(latitude)) * step, 110_540 * step
    gx = (heights[:, 2].sum() - heights[:, 0].sum()) / (6 * dx)
    gy = (heights[2].sum() - heights[0].sum()) / (6 * dy)
    return math.degrees(math.atan(math.hypot(gx, gy)))


# height and slope
def fetch_terrain(nodes: list[Node]) -> dict[Node, tuple[float, float]]:
    open_file = _archive()
    wanted = {
        (node, dy, dx): (round((node[0] + dy * 0.01) * 1200), round((node[1] + dx * 0.01 + 180) * 1200))
        for node in nodes for dy in (-1, 0, 1) for dx in (-1, 0, 1)
    }
    columns = [column for _, column in wanted.values()]
    west, east = min(columns), max(columns) + 1

    def tile(degree: int) -> tuple[int, np.ndarray]:
        return degree, open_file(f"copernicus_dem90/static/lat_{degree}.om")[:, west:east]

    with ThreadPoolExecutor(6) as pool:
        tiles = dict(pool.map(tile, sorted({row // 1200 for row, _ in wanted.values()})))
    result = {}
    for node in nodes:
        heights = np.empty((3, 3))
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                row, column = wanted[node, dy, dx]
                heights[dy + 1, dx + 1] = tiles[row // 1200][row % 1200, column - west]
        result[node] = float(heights[1, 1]), slope_deg(heights, node[0])
    return result


# most common land type in each cell
def fetch_land_cover(nodes: list[Node], step: float) -> dict[Node, int | None]:
    import rasterio
    from rasterio.windows import from_bounds

    def tile_name(node: Node) -> str:
        south, west = math.floor(node[0] / 3) * 3, math.floor(node[1] / 3) * 3
        return f"N{south:02d}E{west:03d}"

    result: dict[Node, int | None] = {}
    size = round(step / 0.05) * 38
    with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY="4", GDAL_HTTP_RETRY_DELAY="2"):
        for tile in sorted({tile_name(node) for node in nodes}):
            with rasterio.open(WORLDCOVER.format(tile=tile)) as image:
                for lat, lon in (node for node in nodes if tile_name(node) == tile):
                    # cells on the edge continue in the next tile
                    west, south = max(lon - step / 2, image.bounds.left), max(lat - step / 2, image.bounds.bottom)
                    east, north = min(lon + step / 2, image.bounds.right), min(lat + step / 2, image.bounds.top)
                    window = from_bounds(west, south, east, north, image.transform)
                    codes, counts = np.unique(image.read(1, window=window, out_shape=(size, size)), return_counts=True)
                    known = codes > 0
                    result[lat, lon] = int(codes[known][counts[known].argmax()]) if known.any() else None
    return result
