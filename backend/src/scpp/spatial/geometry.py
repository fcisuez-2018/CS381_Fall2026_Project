# distance to reserves and power lines

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from scpp.domain.geography import GRID_LINES, PROTECTED_RESERVES

EARTH_RADIUS_KM = 6371.0


# distance on the globe in km
def haversine_km(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = (np.radians(np.asarray(v, dtype=float)) for v in (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_KM * np.arcsin(np.sqrt(a))


# point to line segment
def _distance_to_segment_km(lat, lon, start, end):
    scale = np.radians(1.0) * EARTH_RADIUS_KM
    east = scale * np.cos(np.radians(lat))
    ax, ay = (start[1] - lon) * east, (start[0] - lat) * scale
    bx, by = (end[1] - lon) * east, (end[0] - lat) * scale
    dx, dy = bx - ax, by - ay
    length_squared = dx**2 + dy**2
    # closest point on the segment
    along = np.clip(-(ax * dx + ay * dy) / np.where(length_squared == 0, 1.0, length_squared), 0.0, 1.0)
    return np.hypot(ax + along * dx, ay + along * dy)


# distance to nearest power line
def distance_to_grid_km(latitude, longitude, lines: Sequence[dict] = GRID_LINES) -> np.ndarray:
    lat, lon = np.atleast_1d(np.asarray(latitude, dtype=float)), np.atleast_1d(np.asarray(longitude, dtype=float))
    distances = [
        _distance_to_segment_km(lat, lon, start, end)
        for line in lines
        for start, end in zip(line["points"], line["points"][1:], strict=False)
    ]
    return np.min(distances, axis=0)


def inside_reserve(latitude, longitude, reserves: Sequence[dict] = PROTECTED_RESERVES) -> np.ndarray:
    lat, lon = np.atleast_1d(np.asarray(latitude, dtype=float)), np.atleast_1d(np.asarray(longitude, dtype=float))
    inside = np.zeros(lat.shape, dtype=bool)
    for reserve in reserves:
        inside |= haversine_km(lat, lon, reserve["lat"], reserve["lon"]) < reserve["radius_km"]
    return inside
