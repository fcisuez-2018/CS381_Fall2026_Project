# enums and errors used everywhere

from __future__ import annotations

from enum import StrEnum


class DataOrigin(StrEnum):
    REAL = "REAL"
    REAL_WITH_ASSUMPTIONS = "REAL_WITH_ASSUMPTIONS"
    SYNTHETIC = "SYNTHETIC"


class RunStatus(StrEnum):
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class Eligibility(StrEnum):
    ELIGIBLE = "eligible"
    EXCLUDED = "excluded"
    UNKNOWN = "unknown"


class GridDistanceSource(StrEnum):
    DATASET = "dataset"
    COMPUTED = "computed"


class SensorStation(StrEnum):
    COLLECTOR_PERIMETER = "collector_perimeter"
    CHIMNEY_BASE = "chimney_base"
    TURBINE_HUB = "turbine_hub"


class Command(StrEnum):
    BRAKE = "brake"
    RELEASE_BRAKE = "release_brake"


class CommandStatus(StrEnum):
    FAILED = "failed"
    DELIVERED = "delivered"
    ACKNOWLEDGED = "acknowledged"


class NotFoundError(LookupError):
    pass


class ConflictError(RuntimeError):
    pass


class UnauthorizedError(PermissionError):
    pass


class UnavailableError(RuntimeError):
    pass
