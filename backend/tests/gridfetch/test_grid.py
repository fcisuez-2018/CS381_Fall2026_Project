# grid tests that dont need internet

import time

import numpy as np
import pytest

from scpp.gridfetch.archives import slope_deg
from scpp.gridfetch.build import assemble, grid_nodes
from scpp.gridfetch.radiation import DAYS, RadiationCache, _checked, typical_day
from scpp.spatial.regions import inside_outline, load_regions

NODE = (29.5, 33.8)


def test_typical_day_starts_at_midnight_and_skips_gaps():
    day = np.arange(24.0)
    values = np.tile(day, DAYS)
    values[5] = np.nan
    result = typical_day(values.tolist())
    # 05:00 means 04:00 to 05:00
    assert result[4] == 5 and result[23] == 0
    values[5::24] = np.nan
    assert np.isnan(typical_day(values.tolist())[4])


def test_cache_continues_and_respects_the_limits(tmp_path):
    path = tmp_path / "cache" / "r.jsonl"
    RadiationCache(path).add(2025, 1, {NODE: [1.0, None]})
    cache = RadiationCache(path)
    assert cache.values == {(2025, 1, NODE): [1.0, None]}
    now = time.time()
    assert cache.wait_seconds(50, now) == 0
    cache.times = [now - 10] * 490
    assert 50 < cache.wait_seconds(50, now) <= 61
    cache.times = [now - 100] * 9_290
    assert cache.wait_seconds(50, now) > 80_000


def test_a_shifted_pixel_is_refused():
    answer = {"latitude": 29.55, "longitude": 33.8, "utc_offset_seconds": 0,
              "hourly_units": {"shortwave_radiation": "W/m²"}, "hourly": {"shortwave_radiation": [0.0] * 24 * DAYS}}
    with pytest.raises(RuntimeError, match="Asked for"):
        _checked([NODE], [answer])


def test_slope_of_a_plane():
    row = np.array([0.0, 1105.4, 2210.8])  # rises 1 m per meter to the north
    assert slope_deg(np.column_stack([row] * 3), 29.5) == pytest.approx(45)


def test_outline_with_a_hole():
    square = [[0, 0], [4, 0], [4, 4], [0, 4], [0, 0]]
    hole = [[1, 1], [3, 1], [3, 3], [1, 3], [1, 1]]
    points = np.array([[0.5, 0.5], [2, 2], [5, 2]])
    inside = inside_outline({"type": "Polygon", "coordinates": [square, hole]}, points[:, 0], points[:, 1])
    assert inside.tolist() == [True, False, False]


def test_cells_sit_on_satellite_pixels_and_gaps_drop_the_cell(tmp_path, data_dir):
    nodes = grid_nodes(load_regions(data_dir)["regions"], 0.1)
    assert NODE in nodes and set(nodes) <= set(grid_nodes(load_regions(data_dir)["regions"], 0.05))
    other = (29.6, 33.8)
    cache = RadiationCache(tmp_path / "r.jsonl")
    for month in range(1, 13):
        cache.values[2025, month, NODE] = [100.0] * 24 * DAYS
        cache.values[2025, month, other] = [None] * 24 * DAYS
    temperature = {(month, node): np.full(24, 20.0) for month in range(1, 13) for node in (NODE, other)}
    terrain, cover = {NODE: (700.4, 1.234)}, {NODE: 60}
    frame, dropped = assemble([NODE, other], cache, 2025, temperature, terrain, cover)
    assert dropped == [other] and len(frame) == 288 and set(frame["site_id"]) == {"cell-29.50-33.80"}
