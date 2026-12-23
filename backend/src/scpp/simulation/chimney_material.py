# manzanares model + heat loss and friction in the chimney wall
# material values are typical numbers, not measured

from __future__ import annotations

import math
from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from scpp.simulation.base import CONVERGED, NIGHT, Geometry, SimulationModel
from scpp.simulation.manzanares import (
    MANZANARES_VALIDATION_PARAMETERS as BASE,
)
from scpp.simulation.manzanares import (
    calculate_chimney_area,
    calculate_collector_area,
)

INSIDE_FILM, OUTSIDE_FILM = 10.0, 15.0  # W/m2K
REFERENCE_TRANSMITTANCE = 0.90
TOLERANCE, MAX_ITERATIONS = 1e-10, 500


@dataclass(frozen=True, slots=True)
class ChimneyMaterial:
    id: str
    label: str
    thickness_m: float
    conductivity_w_mk: float
    friction_factor: float

    @property
    def wall_loss_w_m2k(self) -> float:
        return 1 / (1 / INSIDE_FILM + self.thickness_m / self.conductivity_w_mk + 1 / OUTSIDE_FILM)


@dataclass(frozen=True, slots=True)
class RoofCover:
    id: str
    label: str
    transmittance: float


CHIMNEY_MATERIALS = {item.id: item for item in (
    ChimneyMaterial("steel", "Steel sheet", 0.0012, 50.0, 0.012),
    ChimneyMaterial("concrete", "Reinforced concrete", 0.25, 1.7, 0.016),
    ChimneyMaterial("fabric", "Coated fabric", 0.0015, 0.2, 0.011),
    ChimneyMaterial("steel_insulated", "Insulated steel", 0.05, 0.04, 0.012),
)}
ROOF_COVERS = {item.id: item for item in (
    RoofCover("glass", "Glass", 0.90),
    RoofCover("etfe", "ETFE film", 0.93),
    RoofCover("polycarbonate", "Polycarbonate", 0.83),
)}
DEFAULT_MATERIAL, DEFAULT_COVER = "concrete", "glass"


def materials() -> dict:
    return {
        "chimney_materials": [asdict(item) for item in CHIMNEY_MATERIALS.values()],
        "roof_covers": [asdict(item) for item in ROOF_COVERS.values()],
        "default": {"chimney_material": DEFAULT_MATERIAL, "roof_cover": DEFAULT_COVER},
        "note": "Typical engineering values, not measurements.",
    }


@dataclass(frozen=True, slots=True)
class ChimneyConfig:
    collector_diameter_m: float
    chimney_height_m: float
    chimney_diameter_m: float
    wall_loss_w_m2k: float
    friction_factor: float
    transmittance_absorptance: float


def solve(config: ChimneyConfig, irradiance: np.ndarray, ambient_k: np.ndarray) -> dict[str, np.ndarray]:
    g, cp, rho = BASE.gravitational_acceleration_m_s2, BASE.specific_heat_capacity_air_j_kgk, BASE.air_density_kg_m3
    height, diameter = config.chimney_height_m, config.chimney_diameter_m
    area = calculate_chimney_area(diameter)
    heat = (BASE.collector_heat_removal_factor * config.transmittance_absorptance * irradiance
            * calculate_collector_area(config.collector_diameter_m))
    sunny = heat > 0
    lift = (2 / 3) * g * height * heat / ambient_k
    drag = 1 + config.friction_factor * height / diameter
    wall = config.wall_loss_w_m2k * math.pi * diameter * height
    kept, speed, flow = np.ones_like(heat), np.zeros_like(heat), np.zeros_like(heat)
    converged = ~sunny
    for _ in range(MAX_ITERATIONS):
        speed = np.cbrt(lift * kept / (drag * rho * area * cp))
        flow = rho * speed * area
        loss = np.divide(wall, flow * cp, out=np.zeros_like(heat), where=sunny)
        updated = np.divide(-np.expm1(-loss), loss, out=np.ones_like(heat), where=loss > 0)
        converged = ~sunny | (np.abs(updated - kept) < TOLERANCE)
        kept = updated
        if converged.all():
            break
    rise = np.divide(heat, flow * cp, out=np.zeros_like(heat), where=sunny)
    power = BASE.turbine_generator_efficiency * lift * kept / cp
    return {
        "collector_dt_k": rise, "air_velocity_m_s": speed, "mass_flow_rate_kg_s": flow,
        "buoyancy_pressure_pa": rho * g * height * rise * kept / ambient_k,
        "net_scpp_output_kw": power / 1000, "converged": converged, "sunny": sunny,
    }


class ChimneyMaterialModel(SimulationModel):
    model_id = "manzanares_chimney_v1"
    name = "Manzanares with chimney materials (provisional)"
    description = (
        "Manzanares model with heat loss through the chimney wall and friction along it. Material values are "
        "typical figures, not measurements. Runs use reinforced concrete and a glass roof."
    )
    parameter_sets = ("manzanares_validation",)
    weather_inputs = ("G_irrad", "T_air_c")
    geometry_inputs = ("collector_diameter_m", "chimney_height_m", "chimney_diameter_m")
    ignored_inputs = ("AOD", "u10", "v10", "z0", "theta_deg", "RH")

    def make_config(self, parameter_set: str, geometry: Geometry, *, chimney_material: str = DEFAULT_MATERIAL,
                    roof_cover: str = DEFAULT_COVER) -> ChimneyConfig:
        self.check_parameter_set(parameter_set)
        for name, value, known in (("chimney_material", chimney_material, CHIMNEY_MATERIALS),
                                   ("roof_cover", roof_cover, ROOF_COVERS)):
            if not isinstance(value, str) or value not in known:
                raise ValueError(f"{name} must be one of: {', '.join(known)}")
        material, cover = CHIMNEY_MATERIALS[chimney_material], ROOF_COVERS[roof_cover]
        return ChimneyConfig(
            **(self.default_geometry(parameter_set) | geometry.overrides()),
            wall_loss_w_m2k=material.wall_loss_w_m2k, friction_factor=material.friction_factor,
            transmittance_absorptance=(
                BASE.transmittance_absorptance_product * cover.transmittance / REFERENCE_TRANSMITTANCE
            ),
        )

    def default_geometry(self, parameter_set: str) -> dict[str, float]:
        self.check_parameter_set(parameter_set)
        return {name: getattr(BASE, name) for name in self.geometry_inputs}

    def evaluate(self, frame: pd.DataFrame, config: ChimneyConfig) -> pd.DataFrame:
        missing = sorted(set(self.weather_inputs) - set(frame.columns))
        if missing:
            raise ValueError(f"Missing physics columns: {', '.join(missing)}")
        sun, air = (pd.to_numeric(frame[name], errors="coerce").to_numpy(dtype=float) for name in self.weather_inputs)
        if not (np.isfinite(sun).all() and np.isfinite(air).all()) or (sun < 0).any() or (air <= -273.15).any():
            raise ValueError("G_irrad and T_air_c must be finite and physically possible")
        out = solve(config, sun, air + 273.15)
        converged, sunny = out.pop("converged"), out.pop("sunny")
        result = frame.copy()
        for name, values in out.items():
            result[name] = np.where(converged, values, np.nan)
        result["model_status"] = np.where(~converged, "NON_CONVERGED", np.where(sunny, CONVERGED, NIGHT))
        return result
