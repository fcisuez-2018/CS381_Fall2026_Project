# list of available models

from __future__ import annotations

import math
from dataclasses import replace
from typing import Any

import numpy as np
import pandas as pd

from scpp.domain.models import NotFoundError
from scpp.simulation.appendix import PHYSICS_REQUIRED, SCPPPhysicsConfig, SCPPThermodynamicsEngine
from scpp.simulation.base import CONVERGED, VALID_STATUSES, Geometry, SimulationModel
from scpp.simulation.chimney_material import ChimneyMaterialModel
from scpp.simulation.manzanares import (
    BASELINE_PARAMETERS,
    MANZANARES_VALIDATION_PARAMETERS,
    ManzanaresBasedAnalyticalModel,
    ManzanaresInputs,
    ManzanaresParameterSet,
)

DEFAULT_MODEL_ID = "manzanares"


class AppendixModel(SimulationModel):
    model_id = "appendix"
    name = "Project brief appendix"
    description = (
        "Closed-form equations from the project brief. Responds to dust, wind and humidity. "
        "Collector size has no effect."
    )
    parameter_sets = ("brief",)
    weather_inputs = ("G_irrad", "T_air_c", "AOD", "u10", "v10", "z0", "theta_deg", "RH")
    geometry_inputs = ("chimney_height_m", "chimney_diameter_m")
    ignored_inputs = ("collector_diameter_m",)

    def make_config(self, parameter_set: str, geometry: Geometry) -> SCPPPhysicsConfig:
        self.check_parameter_set(parameter_set)
        changes: dict[str, float] = {}
        if geometry.chimney_height_m is not None:
            changes["chimney_height_m"] = geometry.chimney_height_m
        if geometry.chimney_diameter_m is not None:
            changes["chimney_area_m2"] = math.pi / 4.0 * geometry.chimney_diameter_m**2
        config = SCPPPhysicsConfig(**changes)
        config.validate()
        return config

    def default_geometry(self, parameter_set: str) -> dict[str, float]:
        self.check_parameter_set(parameter_set)
        config = SCPPPhysicsConfig()
        return {
            "chimney_height_m": config.chimney_height_m,
            "chimney_diameter_m": round(math.sqrt(4.0 * config.chimney_area_m2 / math.pi), 3),
        }

    def evaluate(self, frame: pd.DataFrame, config: SCPPPhysicsConfig) -> pd.DataFrame:
        result = SCPPThermodynamicsEngine(config).evaluate_chunk_vectorized(frame)
        result["model_status"] = CONVERGED
        return result


class ManzanaresModel(SimulationModel):
    model_id = "manzanares"
    name = "Manzanares analytical model"
    description = (
        "Iterative 15-equation model from the MATLAB reference document. Responds to the full plant "
        "geometry. Dust, wind and humidity have no effect."
    )
    parameter_sets = ("manzanares_validation", "baseline")
    weather_inputs = ("G_irrad", "T_air_c")
    geometry_inputs = ("collector_diameter_m", "chimney_height_m", "chimney_diameter_m")
    ignored_inputs = ("AOD", "u10", "v10", "z0", "theta_deg", "RH")

    _SETS = {
        "manzanares_validation": MANZANARES_VALIDATION_PARAMETERS,
        "baseline": BASELINE_PARAMETERS,
    }
    # result column -> output field
    _DETAILS = {
        "collector_dt_k": "temperature_rise_k",
        "air_velocity_m_s": "air_velocity_m_s",
        "mass_flow_rate_kg_s": "mass_flow_rate_kg_s",
        "buoyancy_pressure_pa": "buoyancy_pressure_pa",
        "collector_efficiency": "collector_efficiency",
        "chimney_efficiency": "chimney_efficiency",
        "overall_efficiency": "overall_efficiency",
    }

    def make_config(self, parameter_set: str, geometry: Geometry) -> ManzanaresParameterSet:
        self.check_parameter_set(parameter_set)
        config = replace(self._SETS[parameter_set], **geometry.overrides())
        ManzanaresInputs.from_parameter_set(config, gsr_w_m2=0.0).validate()
        return config

    def default_geometry(self, parameter_set: str) -> dict[str, float]:
        self.check_parameter_set(parameter_set)
        return {name: getattr(self._SETS[parameter_set], name) for name in self.geometry_inputs}

    def evaluate(self, frame: pd.DataFrame, config: ManzanaresParameterSet) -> pd.DataFrame:
        missing = sorted(set(self.weather_inputs) - set(frame.columns))
        if missing:
            raise ValueError(f"Missing physics columns: {', '.join(missing)}")
        inputs = {}
        for name in self.weather_inputs:
            inputs[name] = pd.to_numeric(frame[name], errors="coerce").to_numpy(dtype=float)
            if not np.isfinite(inputs[name]).all():
                raise ValueError(f"{name} must contain only finite numeric values")

        solver = ManzanaresBasedAnalyticalModel()
        columns: dict[str, list[Any]] = {name: [] for name in self._DETAILS}
        power: list[float] = []
        status: list[str] = []
        for irradiance, celsius in zip(inputs["G_irrad"].tolist(), inputs["T_air_c"].tolist(), strict=True):
            out = solver.solve(ManzanaresInputs.from_parameter_set(config, irradiance, celsius + 273.15))
            valid = out.convergence_status in VALID_STATUSES
            status.append(out.convergence_status)
            power.append(out.electrical_power_w / 1000.0 if valid else math.nan)
            for name, attribute in self._DETAILS.items():
                value = getattr(out, attribute) if valid else None
                columns[name].append(math.nan if value is None else value)

        result = frame.copy()
        for name, values in columns.items():
            result[name] = np.asarray(values, dtype=float)
        result["net_scpp_output_kw"] = np.asarray(power, dtype=float)
        result["model_status"] = status
        return result


MODELS: dict[str, SimulationModel] = {
    model.model_id: model for model in (ManzanaresModel(), AppendixModel(), ChimneyMaterialModel())
}


def get_model(model_id: str) -> SimulationModel:
    try:
        return MODELS[model_id]
    except KeyError:
        raise NotFoundError(f"Unknown model '{model_id}'") from None


__all__ = ["DEFAULT_MODEL_ID", "MODELS", "PHYSICS_REQUIRED", "AppendixModel", "ManzanaresModel", "get_model"]
