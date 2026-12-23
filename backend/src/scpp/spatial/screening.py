# decides if a site is suitable

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from scpp.domain.geography import EXCLUDED_LAND_COVER, LAND_COVER_CLASSES
from scpp.domain.models import Eligibility, GridDistanceSource
from scpp.spatial.geometry import distance_to_grid_km, inside_reserve

SLOPE = "slope_above_limit"
RESERVE = "protected_reserve"
LAND_COVER = "excluded_land_cover"
GRID = "grid_distance_above_limit"

_BOOLEANS = {"true": True, "false": False, "1": True, "0": False, "1.0": True, "0.0": False,
             "yes": True, "no": False}


@dataclass(frozen=True, slots=True)
class ScreeningConfig:
    max_slope_deg: float = 8.0
    max_grid_distance_km: float = 15.0
    grid_distance_source: GridDistanceSource = GridDistanceSource.DATASET

    def __post_init__(self) -> None:
        if self.max_slope_deg < 0:
            raise ValueError("max_slope_deg must be non-negative")
        if self.max_grid_distance_km < 0:
            raise ValueError("max_grid_distance_km must be non-negative")


def _numbers(frame: pd.DataFrame, column: str) -> np.ndarray:
    if column not in frame.columns:
        return np.full(len(frame), np.nan)
    values = pd.to_numeric(frame[column], errors="coerce").to_numpy(dtype=float)
    return np.where(values < 0, np.nan, values)


# (is true, is missing)
def _flags(frame: pd.DataFrame, column: str) -> tuple[np.ndarray, np.ndarray]:
    if column not in frame.columns:
        return np.zeros(len(frame), dtype=bool), np.ones(len(frame), dtype=bool)
    text = frame[column].astype("string").str.strip().str.lower()
    missing = (text.isna() | (text == "")).fillna(True)
    if (~missing & ~text.isin(list(_BOOLEANS))).any():
        raise ValueError(f"{column} contains invalid boolean values")
    is_true = text.map(_BOOLEANS).eq(True).fillna(False)
    return is_true.to_numpy(dtype=bool), missing.to_numpy(dtype=bool)


# excluded if any rule fails, unknown if data is missing
class ScreeningEngine:

    def __init__(self, config: ScreeningConfig | None = None) -> None:
        self.config = config or ScreeningConfig()

    def evaluate(self, frame: pd.DataFrame) -> pd.DataFrame:
        result = frame.copy()
        limit = self.config.max_grid_distance_km
        latitude, longitude = (frame[name].to_numpy(dtype=float) for name in ("latitude", "longitude"))

        slope = _numbers(frame, "slope_deg")
        land_cover = _numbers(frame, "land_cover_class")
        flagged, flag_missing = _flags(frame, "is_protected")
        in_circle = inside_reserve(latitude, longitude)
        from_dataset = _numbers(frame, "distance_to_hv_line_km")
        computed = distance_to_grid_km(latitude, longitude)
        distance = from_dataset if self.config.grid_distance_source is GridDistanceSource.DATASET else computed

        failed = {
            SLOPE: slope > self.config.max_slope_deg,
            RESERVE: flagged | in_circle,
            LAND_COVER: np.isin(land_cover, list(EXCLUDED_LAND_COVER)),
            GRID: distance > limit,
        }
        missing = {
            "slope_deg": np.isnan(slope),
            "is_protected": flag_missing & ~in_circle,
            "land_cover_class": ~np.isin(land_cover, list(LAND_COVER_CLASSES)),
            "distance_to_hv_line_km": np.isnan(distance),
        }
        any_failed = np.any(list(failed.values()), axis=0)
        any_missing = np.any(list(missing.values()), axis=0)
        result["eligibility_status"] = np.where(
            any_failed, Eligibility.EXCLUDED.value,
            np.where(any_missing, Eligibility.UNKNOWN.value, Eligibility.ELIGIBLE.value),
        )
        result["exclusion_reasons"] = _names(failed, len(frame))
        result["missing_inputs"] = _names(missing, len(frame))
        result["in_reserve"] = np.where(flag_missing & ~in_circle, np.nan, failed[RESERVE])
        result["grid_distance_dataset_km"] = from_dataset
        result["grid_distance_computed_km"] = computed
        # we dont know which distance is right, so flag it when they disagree
        conflict = pd.Series((from_dataset > limit) != (computed > limit), index=frame.index, dtype="boolean")
        result["grid_rule_conflict"] = conflict.mask(np.isnan(from_dataset))
        return result


def _names(masks: dict[str, np.ndarray], size: int) -> list[tuple[str, ...]]:
    names = list(masks)
    matrix = np.column_stack([masks[name] for name in names]) if size else np.zeros((0, len(names)), dtype=bool)
    cache: dict[bytes, tuple[str, ...]] = {}
    labels = []
    for row in matrix:
        key = row.tobytes()
        if key not in cache:
            cache[key] = tuple(name for name, hit in zip(names, row, strict=True) if hit)
        labels.append(cache[key])
    return labels
