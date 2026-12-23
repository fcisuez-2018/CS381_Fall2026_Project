# settings, read from environment variables

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

_PROJECT_ROOT = Path(__file__).resolve().parents[2]


# project folder, or the current one
def _default_root() -> Path:
    return _PROJECT_ROOT if (_PROJECT_ROOT / "data" / "weather").is_dir() else Path.cwd()


@dataclass(frozen=True, slots=True)
class Settings:
    data_dir: Path
    database_path: Path
    log_level: str = "INFO"
    queue_maxsize: int = 20
    worker_processes: int = max(1, os.cpu_count() or 1)
    api_host: str = "127.0.0.1"
    api_port: int = 5000
    cors_origins: tuple[str, ...] = ("http://localhost:5173",)
    telemetry_host: str = "127.0.0.1"
    telemetry_port: int = 8765
    max_sensors: int = 32
    command_token: str | None = None

    @classmethod
    def from_env(cls, environ: dict[str, str] | None = None) -> Settings:
        env = os.environ if environ is None else environ
        root = _default_root()
        settings = cls(
            data_dir=Path(env.get("SCPP_DATA_DIR", root / "data")),
            database_path=Path(env.get("SCPP_DATABASE_PATH", root / "var" / "scpp.sqlite3")),
            log_level=env.get("SCPP_LOG_LEVEL", "INFO").upper(),
            queue_maxsize=int(env.get("SCPP_QUEUE_MAXSIZE", "20")),
            worker_processes=int(env.get("SCPP_WORKER_PROCESSES", str(max(1, os.cpu_count() or 1)))),
            api_host=env.get("SCPP_API_HOST", "127.0.0.1"),
            api_port=int(env.get("SCPP_API_PORT", "5000")),
            cors_origins=tuple(
                origin.strip()
                for origin in env.get("SCPP_CORS_ORIGINS", "http://localhost:5173").split(",")
                if origin.strip()
            ),
            telemetry_host=env.get("SCPP_TELEMETRY_HOST", "127.0.0.1"),
            telemetry_port=int(env.get("SCPP_TELEMETRY_PORT", "8765")),
            max_sensors=int(env.get("SCPP_MAX_SENSORS", "32")),
            command_token=env.get("SCPP_COMMAND_TOKEN") or None,
        )
        settings.validate()
        return settings

    def validate(self) -> None:
        for name in ("queue_maxsize", "worker_processes", "max_sensors"):
            if getattr(self, name) <= 0:
                raise ValueError(f"{name} must be greater than zero")
        for name in ("api_port", "telemetry_port"):
            if not 0 <= getattr(self, name) <= 65535:
                raise ValueError(f"{name} must be between 0 and 65535 (0 picks a free port)")
        if self.log_level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise ValueError("log_level must be a standard logging level")

    # safe to print, no token
    def public_dict(self) -> dict[str, str]:
        values = {name: str(getattr(self, name)) for name in self.__slots__ if name != "command_token"}
        values["command_token"] = "set" if self.command_token else "not set"
        return values
