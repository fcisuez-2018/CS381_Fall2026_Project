# regions, reserves and power lines. reserves and lines are drawn by hand so they are approximate

from __future__ import annotations

from typing import Any

STUDY_REGIONS: list[dict[str, Any]] = [
    {"id": "SUEZ_SINAI_FULL", "name": "Suez Canal & Sinai Peninsula (Full Sector)", "group": "Full Sector",
     "min_lat": 27.50, "max_lat": 31.50, "min_lon": 32.00, "max_lon": 35.00, "zoom": 7},
    # suez canal cities
    {"id": "PORT_SAID", "name": "Port Said", "group": "Suez Canal Cities",
     "min_lat": 31.15, "max_lat": 31.35, "min_lon": 32.20, "max_lon": 32.40, "zoom": 11},
    {"id": "PORT_FUAD", "name": "Port Fuad", "group": "Suez Canal Cities",
     "min_lat": 31.18, "max_lat": 31.32, "min_lon": 32.30, "max_lon": 32.45, "zoom": 11},
    {"id": "QANTARA_WEST", "name": "El Qantara West", "group": "Suez Canal Cities",
     "min_lat": 30.78, "max_lat": 30.92, "min_lon": 32.22, "max_lon": 32.35, "zoom": 11},
    {"id": "QANTARA_EAST", "name": "El Qantara East", "group": "Suez Canal Cities",
     "min_lat": 30.78, "max_lat": 30.92, "min_lon": 32.35, "max_lon": 32.50, "zoom": 11},
    {"id": "ISMAILIA", "name": "Ismailia", "group": "Suez Canal Cities",
     "min_lat": 30.50, "max_lat": 30.70, "min_lon": 32.18, "max_lon": 32.38, "zoom": 11},
    {"id": "FAYED", "name": "Fayed", "group": "Suez Canal Cities",
     "min_lat": 30.25, "max_lat": 30.42, "min_lon": 32.22, "max_lon": 32.38, "zoom": 11},
    {"id": "SUEZ_CITY", "name": "Suez", "group": "Suez Canal Cities",
     "min_lat": 29.88, "max_lat": 30.08, "min_lon": 32.45, "max_lon": 32.65, "zoom": 11},
    {"id": "AIN_SOKHNA", "name": "Ain Sokhna", "group": "Suez Canal Cities",
     "min_lat": 29.48, "max_lat": 29.72, "min_lon": 32.25, "max_lon": 32.45, "zoom": 11},
    {"id": "ZAAFARANA", "name": "Zaafarana (Gulf of Suez)", "group": "Suez Canal Cities",
     "min_lat": 29.00, "max_lat": 29.25, "min_lon": 32.55, "max_lon": 32.75, "zoom": 11},
    # north and central sinai
    {"id": "EL_ARISH", "name": "El Arish", "group": "North & Central Sinai Sites",
     "min_lat": 31.05, "max_lat": 31.22, "min_lon": 33.70, "max_lon": 33.92, "zoom": 11},
    {"id": "BIR_EL_ABD", "name": "Bir el-Abd", "group": "North & Central Sinai Sites",
     "min_lat": 30.92, "max_lat": 31.12, "min_lon": 32.92, "max_lon": 33.15, "zoom": 11},
    {"id": "SHEIKH_ZUWEID", "name": "Sheikh Zuweid", "group": "North & Central Sinai Sites",
     "min_lat": 31.15, "max_lat": 31.30, "min_lon": 34.02, "max_lon": 34.22, "zoom": 11},
    {"id": "RAFAH", "name": "Rafah", "group": "North & Central Sinai Sites",
     "min_lat": 31.20, "max_lat": 31.35, "min_lon": 34.15, "max_lon": 34.30, "zoom": 11},
    {"id": "EL_HASSANA", "name": "El Hassana (Central Sinai)", "group": "North & Central Sinai Sites",
     "min_lat": 30.35, "max_lat": 30.58, "min_lon": 33.68, "max_lon": 33.92, "zoom": 11},
    {"id": "NAKHL", "name": "Nakhl (Central Sinai)", "group": "North & Central Sinai Sites",
     "min_lat": 29.80, "max_lat": 30.02, "min_lon": 33.65, "max_lon": 33.88, "zoom": 11},
    # south sinai
    {"id": "RAS_SIDR", "name": "Ras Sidr", "group": "South Sinai Sites",
     "min_lat": 29.48, "max_lat": 29.70, "min_lon": 32.62, "max_lon": 32.82, "zoom": 11},
    {"id": "ABU_ZENIMA", "name": "Abu Zenima", "group": "South Sinai Sites",
     "min_lat": 28.95, "max_lat": 29.15, "min_lon": 33.02, "max_lon": 33.22, "zoom": 11},
    {"id": "ABU_RUDEIS", "name": "Abu Rudeis", "group": "South Sinai Sites",
     "min_lat": 28.80, "max_lat": 28.98, "min_lon": 33.10, "max_lon": 33.28, "zoom": 11},
    {"id": "EL_TOR", "name": "El Tor", "group": "South Sinai Sites",
     "min_lat": 28.15, "max_lat": 28.35, "min_lon": 33.52, "max_lon": 33.72, "zoom": 11},
    {"id": "SAINT_KATHERINE", "name": "Saint Katherine", "group": "South Sinai Sites",
     "min_lat": 28.45, "max_lat": 28.65, "min_lon": 33.85, "max_lon": 34.05, "zoom": 11},
    {"id": "SHARM_EL_SHEIKH", "name": "Sharm El-Sheikh", "group": "South Sinai Sites",
     "min_lat": 27.80, "max_lat": 28.00, "min_lon": 34.22, "max_lon": 34.42, "zoom": 11},
    {"id": "DAHAB", "name": "Dahab", "group": "South Sinai Sites",
     "min_lat": 28.40, "max_lat": 28.60, "min_lon": 34.42, "max_lon": 34.60, "zoom": 11},
    {"id": "NUWEIBA", "name": "Nuweiba", "group": "South Sinai Sites",
     "min_lat": 28.95, "max_lat": 29.15, "min_lon": 34.58, "max_lon": 34.76, "zoom": 11},
    {"id": "TABA", "name": "Taba", "group": "South Sinai Sites",
     "min_lat": 29.40, "max_lat": 29.60, "min_lon": 34.78, "max_lon": 34.96, "zoom": 11},
]

PROTECTED_RESERVES: list[dict[str, Any]] = [
    {"name": "Ras Mohammed National Park", "lat": 27.75, "lon": 34.25, "radius_km": 18.0},
    {"name": "Nabq Managed Resource Protected Area", "lat": 28.18, "lon": 34.42, "radius_km": 16.0},
    {"name": "Abu Galum Protected Area", "lat": 28.87, "lon": 34.55, "radius_km": 15.0},
    {"name": "Saint Katherine Protected Area", "lat": 28.55, "lon": 33.95, "radius_km": 28.0},
    {"name": "Zaranik Protected Area", "lat": 31.12, "lon": 33.45, "radius_km": 20.0},
    {"name": "Ashtoum el-Gamil Reserve", "lat": 31.28, "lon": 32.18, "radius_km": 12.0},
    {"name": "Taba Protected Area", "lat": 29.50, "lon": 34.80, "radius_km": 22.0},
]

# each line is a list of (lat, lon) points
GRID_LINES: list[dict[str, Any]] = [
    {"id": "suez-zaafarana", "name": "Suez - Ain Sokhna - Zaafarana",
     "points": [(29.97, 32.56), (29.50, 32.40), (29.11, 32.65)]},
    {"id": "suez-port-said", "name": "Suez - Ismailia - Port Said",
     "points": [(29.97, 32.56), (30.59, 32.27), (31.26, 32.30)]},
    {"id": "suez-nuweiba", "name": "Suez - central Sinai - Nuweiba",
     "points": [(29.97, 32.56), (29.90, 33.20), (29.60, 34.00), (29.00, 34.65)]},
    {"id": "qantara-el-arish", "name": "Qantara - El Arish",
     "points": [(30.85, 32.32), (31.05, 33.00), (31.13, 33.80)]},
]

# esa worldcover classes
LAND_COVER_CLASSES: dict[int, str] = {
    10: "tree cover", 20: "shrubland", 30: "grassland", 40: "cropland", 50: "built-up",
    60: "bare or sparse vegetation", 70: "snow and ice", 80: "permanent water",
    90: "herbaceous wetland", 95: "mangroves", 100: "moss and lichen",
}
EXCLUDED_LAND_COVER = frozenset({50, 80, 90})
