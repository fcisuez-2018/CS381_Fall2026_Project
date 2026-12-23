# data that does not depend on a run: regions, datasets, models, terrain

from __future__ import annotations

import functools
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from scpp.config import Settings
from scpp.domain.datasets import DATASETS, DEFAULT_DATASET_ID, get_dataset
from scpp.domain.geography import GRID_LINES, LAND_COVER_CLASSES, PROTECTED_RESERVES, STUDY_REGIONS
from scpp.domain.models import NotFoundError
from scpp.simulation import (
    DEFAULT_MODEL_ID,
    GEOMETRY_RANGES,
    MODELS,
    SWEEP_PARAMETERS,
    Geometry,
    get_model,
)
from scpp.simulation.chimney_material import ChimneyMaterialModel

MAX_TERRAIN_CELLS = 10_000

# name -> (unit, min, max)
WEATHER_LIMITS: dict[str, tuple[str, float, float]] = {
    "G_irrad": ("W/m2", 0.0, 1500.0), "T_air_c": ("degC", -50.0, 70.0), "AOD": ("", 0.0, 10.0),
    "u10": ("m/s", -100.0, 100.0), "v10": ("m/s", -100.0, 100.0), "z0": ("m", 1e-6, 9.99),
    "theta_deg": ("deg", -360.0, 360.0), "RH": ("%", 0.0, 100.0),
}


class CatalogService:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def regions(self) -> list[dict[str, Any]]:
        return STUDY_REGIONS

    def layers(self) -> dict[str, Any]:
        note = "Hand-drawn approximation, not a surveyed boundary."
        return {
            "reserves": [{**item, "approximate": True} for item in PROTECTED_RESERVES],
            "grid_lines": [
                {**line, "points": [{"lat": lat, "lon": lon} for lat, lon in line["points"]], "approximate": True}
                for line in GRID_LINES
            ],
            "note": note,
        }

    def datasets(self) -> dict[str, Any]:
        return {"default": DEFAULT_DATASET_ID, "datasets": [dataset.to_dict() for dataset in DATASETS]}

    def models(self) -> dict[str, Any]:
        return {
            "default": DEFAULT_MODEL_ID,
            "models": [model.metadata() for model in MODELS.values()],
            "geometry_ranges": {
                name: {"min": low, "max": high, "unit": "m"} for name, (low, high) in GEOMETRY_RANGES.items()
            },
            "weather_ranges": {
                name: {"min": low, "max": high, "unit": unit} for name, (unit, low, high) in WEATHER_LIMITS.items()
            },
            "sweep_parameters": SWEEP_PARAMETERS,
        }

    def solve(self, payload: dict[str, Any]) -> dict[str, Any]:
        choices = {"chimney_material", "roof_cover"}
        unknown = sorted(set(payload) - {"model_id", "parameter_set", "weather", "geometry", *choices})
        if unknown:
            raise ValueError(f"Unknown fields: {', '.join(unknown)}")
        model_id = payload.get("model_id", DEFAULT_MODEL_ID)
        if not isinstance(model_id, str):
            raise ValueError("model_id must be text")
        model = get_model(model_id)
        parameter_set = payload.get("parameter_set") or model.parameter_sets[0]
        geometry = Geometry.from_dict(payload.get("geometry"))
        chosen = {name: payload[name] for name in choices if payload.get(name) is not None}
        if chosen and not isinstance(model, ChimneyMaterialModel):
            raise ValueError(f"The model '{model_id}' has no {' or '.join(sorted(chosen))}")
        config = model.make_config(parameter_set, geometry, **chosen)
        weather = self._weather(payload.get("weather"), model.weather_inputs)
        row = model.evaluate(pd.DataFrame([weather]), config).iloc[0]
        used = model.default_geometry(parameter_set)
        used |= {name: value for name, value in geometry.overrides().items() if name in used}
        result = {name: _clean(value) for name, value in row.items() if name not in weather}
        status = result.pop("model_status")
        return {
            "model_id": model.model_id, "parameter_set": parameter_set, "status": status, "weather": weather,
            "geometry": used, "ignored_inputs": list(model.ignored_inputs), "result": result,
        }

    @staticmethod
    def _weather(values: Any, required: tuple[str, ...]) -> dict[str, float]:
        if not isinstance(values, dict):
            raise ValueError("weather must be an object")
        unknown = sorted(set(values) - set(WEATHER_LIMITS))
        if unknown:
            raise ValueError(f"Unknown weather fields: {', '.join(unknown)}")
        missing = [name for name in required if values.get(name) is None]
        if missing:
            raise ValueError(f"This model needs these weather fields: {', '.join(missing)}")
        for name, value in values.items():
            if value is None:
                continue
            _, low, high = WEATHER_LIMITS[name]
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not low <= value <= high:
                raise ValueError(f"{name} must be a number between {low:g} and {high:g}")
        return {name: float(values[name]) for name in required}

    def terrain(
        self, *, max_slope: float | None = None, land_cover: list[int] | None = None,
        bounds: dict[str, float | None] | None = None, limit: int = 1_000, offset: int = 0,
    ) -> dict[str, Any]:
        if not 1 <= limit <= MAX_TERRAIN_CELLS:
            raise ValueError(f"limit must be between 1 and {MAX_TERRAIN_CELLS}")
        if offset < 0:
            raise ValueError("offset cannot be negative")
        dataset = get_dataset("taba_terrain")
        path = self.settings.data_dir / dataset.relative_path
        if not path.is_file():
            raise NotFoundError("The Taba terrain file is not installed")
        cells = _load_terrain(path)
        keep = np.ones(len(cells), dtype=bool)
        if max_slope is not None:
            keep &= (cells["mean_slope_deg"] <= max_slope).to_numpy()
        if land_cover:
            keep &= cells["land_cover_class"].isin(land_cover).to_numpy()
        for name, value in (bounds or {}).items():
            if value is None:
                continue
            side, axis = name.split("_")
            values = cells["latitude" if axis == "lat" else "longitude"].to_numpy()
            keep &= values >= value if side == "min" else values <= value
        page = cells[keep].iloc[offset:offset + limit]
        return {
            "dataset_id": dataset.dataset_id, "data_origin": dataset.data_origin.value,
            "limitations": list(dataset.limitations), "cell_size_m": 250, "total": len(cells),
            "matched": int(keep.sum()), "returned": len(page),
            "land_cover_classes": {str(code): name for code, name in LAND_COVER_CLASSES.items()},
            "cells": [{name: _clean(value) for name, value in row.items()} for row in page.to_dict("records")],
        }


@functools.lru_cache(maxsize=2)
def _load_terrain(path: Path) -> pd.DataFrame:
    columns = {
        "cell_id": "cell_id", "latitude": "latitude", "longitude": "longitude",
        "mean_elevation_m": "mean_elevation_m", "mean_slope_deg": "mean_slope_deg",
        "max_slope_deg": "max_slope_deg", "p90_slope_deg": "p90_slope_deg",
        "circular_mean_aspect_deg": "aspect_deg", "dominant_class": "land_cover_class",
    }
    return pd.read_csv(path, usecols=list(columns)).rename(columns=columns)[list(columns.values())]


# numpy to plain json, NaN to null
def _clean(value: Any) -> Any:
    if hasattr(value, "item"):
        value = value.item()
    return None if isinstance(value, float) and not math.isfinite(value) else value
