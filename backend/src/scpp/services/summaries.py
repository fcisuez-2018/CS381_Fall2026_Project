# averages per site and month

from __future__ import annotations

import json
import threading
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np

from scpp.domain.models import Eligibility
from scpp.persistence import SQLiteDatabase
from scpp.spatial.regions import load_regions, region_of

_AVERAGES = """ROUND(AVG(latitude), 6), ROUND(AVG(longitude), 6),
    AVG(irradiance_w_m2), AVG(air_temp_c), AVG(wind_speed_ms),
    AVG(relative_humidity_pct), AVG(aerosol_depth), MAX(source_catalog), AVG(elevation_m), AVG(slope_deg),
    MAX(land_cover_class), MAX(in_reserve), AVG(grid_distance_dataset_km), AVG(grid_distance_computed_km),
    MAX(grid_rule_conflict), AVG(collector_dt_k), AVG(air_velocity_m_s), AVG(net_scpp_output_kw)"""
_COLUMNS = (
    "latitude", "longitude", "irradiance", "air_temp_c", "wind_ms", "humidity_pct", "aerosol", "source",
    "elevation_m", "slope_deg", "land_cover_class", "in_reserve", "grid_distance_dataset_km",
    "grid_distance_computed_km", "grid_rule_conflict", "delta_t_k", "air_speed_ms", "power_kw",
)


class SummaryService:
    def __init__(self, database: SQLiteDatabase, data_dir: Path) -> None:
        self.database, self.data_dir = database, data_dir
        self._lock = threading.Lock()

    # build averages for old runs too
    def ensure(self, run_id: str) -> None:
        with self._lock:
            with self.database.connect() as db:
                done = db.execute("SELECT 1 FROM site_periods WHERE run_id=? LIMIT 1", (run_id,)).fetchone()
            if done is None:
                self.build(run_id)

    def build(self, run_id: str) -> None:
        with self.database.connect() as db:
            rows = [tuple(row) for row in db.execute(
                f"""SELECT 0, site_id, {_AVERAGES} FROM site_results WHERE run_id=:run GROUP BY site_id
                    UNION ALL
                    SELECT CAST(substr(timestamp, 6, 2) AS INTEGER) AS month, site_id, {_AVERAGES}
                    FROM site_results WHERE run_id=:run GROUP BY month, site_id""", {"run": run_id})]
            status, rules = self._screening(db, run_id)
        if not rows:
            return
        regions = self._regions(sorted({(row[1], row[2], row[3]) for row in rows if row[0] == 0}))
        names = ("run_id", "period", "site_id", "region", "status", "failed_rules_json", *_COLUMNS)
        with self.database.write() as db:
            db.execute("DELETE FROM site_periods WHERE run_id=?", (run_id,))
            db.executemany(
                f"INSERT INTO site_periods ({', '.join(names)}) VALUES ({', '.join('?' * len(names))})",
                [(run_id, period, site, regions[site], status[site], rules[site], *values)
                 for period, site, *values in rows],
            )

    # suitable if any of its rows is
    @staticmethod
    def _screening(db: Any, run_id: str) -> tuple[dict[str, str], dict[str, str]]:
        found: dict[str, set[str]] = defaultdict(set)
        reasons: dict[str, set[str]] = defaultdict(set)
        for site, state, text in db.execute(
            "SELECT DISTINCT site_id, eligibility_status, exclusion_reasons_json FROM site_results WHERE run_id=?",
            (run_id,),
        ):
            found[site].add(state)
            reasons[site].update(json.loads(text))
        order = (Eligibility.ELIGIBLE, Eligibility.EXCLUDED, Eligibility.UNKNOWN)
        status = {site: next(item.value for item in order if item.value in states) for site, states in found.items()}
        return status, {site: json.dumps(sorted(reasons[site])) for site in found}

    def _regions(self, sites: list[tuple[str, float, float]]) -> dict[str, str | None]:
        latitude, longitude = (np.array([site[i] for site in sites]) for i in (1, 2))
        found = region_of(load_regions(self.data_dir)["regions"], latitude, longitude)
        return {site[0]: region for site, region in zip(sites, found, strict=True)}
