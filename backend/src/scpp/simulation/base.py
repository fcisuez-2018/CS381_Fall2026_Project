# interface for all models

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, fields
from typing import Any

import pandas as pd

# limits come from the matlab document
GEOMETRY_RANGES: dict[str, tuple[float, float]] = {
    "collector_diameter_m": (100.0, 500.0),
    "chimney_height_m": (50.0, 500.0),
    "chimney_diameter_m": (4.0, 20.0),
}

CONVERGED = "CONVERGED"
NIGHT = "ZERO_IRRADIANCE_NIGHT"
VALID_STATUSES = frozenset({CONVERGED, NIGHT})


# plant size, None means use the default
@dataclass(frozen=True, slots=True)
class Geometry:

    collector_diameter_m: float | None = None
    chimney_height_m: float | None = None
    chimney_diameter_m: float | None = None

    @classmethod
    def from_dict(cls, values: dict[str, Any] | None) -> Geometry:
        if values is None:
            return cls()
        if not isinstance(values, dict):
            raise ValueError("geometry must be an object")
        unknown = sorted(set(values) - {item.name for item in fields(cls)})
        if unknown:
            raise ValueError(f"Unknown geometry fields: {', '.join(unknown)}")
        checked = {}
        for name, value in values.items():
            if value is None:
                continue
            low, high = GEOMETRY_RANGES[name]
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError(f"{name} must be a finite number")
            if not low <= value <= high:
                raise ValueError(f"{name} must be between {low:g} and {high:g} m")
            checked[name] = float(value)
        return cls(**checked)

    def overrides(self) -> dict[str, float]:
        return {name: value for name, value in asdict(self).items() if value is not None}


# weather rows in, same rows + results out. power is NaN if there is no valid answer
class SimulationModel(ABC):

    model_id: str
    name: str
    description: str
    parameter_sets: tuple[str, ...]
    weather_inputs: tuple[str, ...]
    geometry_inputs: tuple[str, ...]
    ignored_inputs: tuple[str, ...]

    @abstractmethod
    def make_config(self, parameter_set: str, geometry: Geometry) -> Any:
        ...

    @abstractmethod
    def default_geometry(self, parameter_set: str) -> dict[str, float]:
        ...

    @abstractmethod
    def evaluate(self, frame: pd.DataFrame, config: Any) -> pd.DataFrame:
        ...

    def check_parameter_set(self, parameter_set: str) -> None:
        if parameter_set not in self.parameter_sets:
            raise ValueError(
                f"Unknown parameter set '{parameter_set}' for model '{self.model_id}'. "
                f"Allowed: {', '.join(self.parameter_sets)}"
            )

    def metadata(self) -> dict[str, Any]:
        return {
            "model_id": self.model_id,
            "name": self.name,
            "description": self.description,
            "inputs": {
                "weather": list(self.weather_inputs),
                "geometry": list(self.geometry_inputs),
                "ignored": list(self.ignored_inputs),
            },
            "parameter_sets": [
                {"id": name, "default_geometry": self.default_geometry(name)} for name in self.parameter_sets
            ],
        }
