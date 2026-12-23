# creates all services once

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from scpp.config import Settings
from scpp.persistence import AuditRepository, SQLiteDatabase
from scpp.services.catalog import CatalogService
from scpp.services.configurations import ConfigurationService
from scpp.services.dashboard import DashboardService
from scpp.services.explore import ExploreService
from scpp.services.live_series import LiveSeriesService
from scpp.services.runs import RunService
from scpp.services.telemetry import TelemetryService


@dataclass(frozen=True)
class Services:
    settings: Settings
    database: SQLiteDatabase
    catalog: CatalogService
    runs: RunService
    dashboard: DashboardService
    explore: ExploreService
    live: LiveSeriesService
    telemetry: TelemetryService
    configurations: ConfigurationService
    audit: AuditRepository

    @classmethod
    def build(cls, settings: Settings) -> Services:
        database = SQLiteDatabase(settings.database_path)
        database.initialize()
        runs = RunService(settings, database)
        return cls(
            settings, database, CatalogService(settings), runs, DashboardService(database),
            ExploreService(database, settings.data_dir, runs.summaries), LiveSeriesService(database),
            TelemetryService(settings, database), ConfigurationService(database), AuditRepository(database),
        )

    def health(self) -> dict[str, Any]:
        try:
            with self.database.connect() as db:
                db.execute("SELECT 1 FROM simulation_runs LIMIT 1").fetchone()
            database = {"status": "ok"}
        except Exception as exc:  # health must answer even when the database cannot
            database = {"status": "error", "message": type(exc).__name__}
        server = self.telemetry.server
        telemetry = {
            "status": "running" if server.running else "stopped", "host": server.host, "port": server.port,
            "sensors": server.sensors(),
        }
        healthy = database["status"] == "ok" and server.running
        return {
            "status": "ok" if healthy else "degraded", "api": {"status": "ok"}, "database": database,
            "telemetry": telemetry, "active_run_id": self.runs.active_run_id,
        }
