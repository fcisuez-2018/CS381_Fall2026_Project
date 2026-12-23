# list of the data files and what each one can be used for

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

from scpp.domain.models import DataOrigin, NotFoundError


@dataclass(frozen=True, slots=True)
class Dataset:
    dataset_id: str
    title: str
    relative_path: str
    kind: str  # weather | terrain
    data_origin: DataOrigin
    rows: int
    runnable: bool
    purpose: str
    limitations: tuple[str, ...]
    assumed_columns: tuple[str, ...] = ()
    default_chunk_size: int = 50_000
    absent_columns: tuple[str, ...] = ()
    # rows are an average day of each month
    typical_day: bool = False
    cell_size_deg: float | None = None
    grid_distance_source: str = "dataset"
    attribution: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


DEFAULT_DATASET_ID = "nasa_power_2025"

GRID_DATASET_ID = "satellite_grid_2025"
GRID_ROWS = 191_520  # updated when `scpp fetch-grid` writes a new file

DATASETS: tuple[Dataset, ...] = (
    Dataset(
        GRID_DATASET_ID, "Satellite grid, Suez Canal and Sinai, 2025",
        "weather/satellite_grid_2025.csv", "weather", DataOrigin.REAL_WITH_ASSUMPTIONS, GRID_ROWS, True,
        "Heatmap of the whole study area.",
        (
            "Each month is a typical day: the average of 8 to 21 of that month in 2025, hour by hour. "
            "It is not a long-term average.",
            "Solar radiation is measured by satellite (EUMETSAT SARAH3, 5 km pixels). Air temperature comes from the "
            "ERA5-Land weather reanalysis, on a 10 km grid.",
            "Cells are 10 km apart and show the satellite pixel at their centre. 11 cells on the coast are left out, "
            "because ERA5-Land counts them as sea.",
            "Averages include night hours, so they are lower than those of the NASA sites, which have daytime "
            "samples only.",
            "Slope uses a 3x3 grid about 1.1 km apart, so local steep ground is not visible.",
            "Reserves and power lines are hand-drawn approximations.",
        ),
        ("is_protected", "distance_to_hv_line_km"),
        8_000, absent_columns=("AOD", "u10", "v10", "z0", "theta_deg", "RH"), typical_day=True, cell_size_deg=0.1,
        grid_distance_source="computed",
        attribution=(
            "Weather by Open-Meteo.com (CC BY 4.0), from EUMETSAT CM SAF SARAH-3 and Copernicus ERA5-Land. "
            "Elevation: Copernicus DEM. Land cover: ESA WorldCover 2021 (CC BY 4.0)."
        ),
    ),
    Dataset(
        DEFAULT_DATASET_ID, "NASA POWER weather, Suez and Sinai, 2025",
        "weather/nasa_power_suez_sinai_2025.csv", "weather", DataOrigin.REAL_WITH_ASSUMPTIONS, 8_760, True,
        "Default dataset for simulation runs.",
        (
            "Three daytime samples a day (07:00, 10:00 and 13:00 UTC), so it supports mean power but not energy.",
            "Weather and slope are real. z0, theta_deg, land_cover_class, is_protected and "
            "distance_to_hv_line_km are assumed values.",
            "Slope uses a 3x3 grid about 1.1 km apart, so local steep ground is not visible.",
            "Nearby sites can share the same weather grid cell.",
        ),
        ("z0", "theta_deg", "land_cover_class", "is_protected", "distance_to_hv_line_km"),
        # small chunks so the pool has work
        500,
    ),
    Dataset(
        "taba_terrain", "Taba terrain and land cover, 250 m cells",
        "terrain/taba_250m_terrain_worldcover.csv", "terrain", DataOrigin.REAL, 6_363, False,
        "Terrain map layer.",
        (
            "SRTM terrain and ESA WorldCover only; there is no weather, so it cannot be simulated.",
            "Covers the area around Taba, not the whole study area.",
            "Aspect is empty for flat cells.",
        ),
    ),
    Dataset(
        "synthetic_6_sites", "Synthetic year, 6 invented sites",
        "synthetic/synthetic_6sites_12months.csv", "weather", DataOrigin.SYNTHETIC, 6_570, True,
        "Tests and demonstrations.",
        (
            "Generated values, not measurements.",
            "Some land_cover_class values are not ESA WorldCover codes, so those sites screen as unknown.",
        ),
        default_chunk_size=500,
    ),
)


def get_dataset(dataset_id: str) -> Dataset:
    for dataset in DATASETS:
        if dataset.dataset_id == dataset_id:
            return dataset
    raise NotFoundError(f"Unknown dataset '{dataset_id}'")
