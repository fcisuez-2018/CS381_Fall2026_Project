# checks for weather rows

from __future__ import annotations

from collections.abc import Iterable

import numpy as np
import pandas as pd

CANONICAL_REQUIRED = {
    "record_id", "timestamp", "site_id", "latitude", "longitude", "G_irrad", "T_air_c",
    "AOD", "u10", "v10", "z0", "theta_deg", "RH", "source_catalog", "source_bands",
}
# only the appendix model needs these
APPENDIX_ONLY = frozenset({"AOD", "u10", "v10", "z0", "theta_deg", "RH"})
# can be missing, screening then says unknown
SCREENING_COLUMNS = ("slope_deg", "land_cover_class", "is_protected", "distance_to_hv_line_km")

NUMERIC_RANGES: dict[str, tuple[float | None, float | None]] = {
    "latitude": (-90, 90), "longitude": (-180, 180), "G_irrad": (0, None),
    "T_air_c": (-273.15, None), "AOD": (0, None), "z0": (0, None), "RH": (0, 100),
    "u10": (None, None), "v10": (None, None), "theta_deg": (None, None),
}
OPTIONAL_RANGES: dict[str, tuple[float | None, float | None]] = {
    "slope_deg": (0, 90), "distance_to_hv_line_km": (0, None),
}
_EXCLUSIVE_MINIMUM = {"z0", "T_air_c"}


def _range_errors(column: str, values: pd.Series, lower: float | None, upper: float | None) -> list[str]:
    errors = []
    if lower is not None and (values <= lower if column in _EXCLUSIVE_MINIMUM else values < lower).any():
        errors.append(f"{column} contains values below its allowed minimum ({lower})")
    if upper is not None and (values > upper).any():
        errors.append(f"{column} contains values above its allowed maximum ({upper})")
    return errors


def validate_environmental_frame(
    frame: pd.DataFrame, *, require_eligibility_masks: bool = False, absent: Iterable[str] = (),
) -> list[str]:
    errors: list[str] = []
    absent = set(absent) & APPENDIX_ONLY
    missing = sorted(CANONICAL_REQUIRED - absent - set(frame.columns))
    if missing:
        return [f"Missing required columns: {', '.join(missing)}"]
    if require_eligibility_masks:
        unscreened = sorted(set(SCREENING_COLUMNS) - set(frame.columns))
        if unscreened:
            errors.append(f"Missing eligibility fields: {', '.join(unscreened)}")
    for column in ("record_id", "site_id", "source_catalog", "source_bands"):
        if frame[column].isna().any() or frame[column].astype(str).str.strip().eq("").any():
            errors.append(f"{column} must contain non-empty values")
    if pd.to_datetime(frame["timestamp"], errors="coerce", utc=True).isna().any():
        errors.append("timestamp contains missing or unparseable values")
    for column, (lower, upper) in NUMERIC_RANGES.items():
        if column in absent:
            continue
        values = pd.to_numeric(frame[column], errors="coerce")
        if not np.isfinite(values.to_numpy(dtype=float)).all():
            errors.append(f"{column} must contain finite numeric values")
            continue
        errors += _range_errors(column, values, lower, upper)
    for column, (lower, upper) in OPTIONAL_RANGES.items():
        if column not in frame.columns:
            continue
        values = pd.to_numeric(frame[column], errors="coerce")
        if (values.isna() & frame[column].notna()).any():
            errors.append(f"{column} must be numeric or empty")
        errors += _range_errors(column, values.dropna(), lower, upper)
    return errors


# bands that are missing or fully empty
def missing_bands(frame: pd.DataFrame, requested: Iterable[str]) -> list[str]:
    return [band for band in requested if band not in frame.columns or frame[band].isna().all()]
