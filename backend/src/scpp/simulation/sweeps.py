# changes one input and keeps the rest fixed

from __future__ import annotations

import math
from typing import Any

from scpp.simulation.base import VALID_STATUSES, Geometry
from scpp.simulation.manzanares import ManzanaresBasedAnalyticalModel, ManzanaresInputs
from scpp.simulation.registry import MODELS

DEFAULT_IRRADIANCE = 800.0
MAX_POINTS = 200

SWEEP_PARAMETERS: dict[str, dict[str, Any]] = {
    "gsr_w_m2": {"unit": "W/m2", "values": [float(v) for v in range(100, 1050, 50)]},
    "collector_diameter_m": {"unit": "m", "values": [float(v) for v in range(100, 525, 25)]},
    "chimney_height_m": {"unit": "m", "values": [float(v) for v in range(50, 525, 25)]},
    "chimney_diameter_m": {"unit": "m", "values": [float(v) for v in range(4, 21)]},
    "t_ambient_k": {"unit": "K", "values": [280.0 + 2.5 * i for i in range(17)]},
}


def run_sweep(
    varied_parameter: str,
    values: list[float] | None = None,
    parameter_set: str = "manzanares_validation",
    geometry: Geometry | None = None,
    irradiance: float = DEFAULT_IRRADIANCE,
) -> dict[str, Any]:
    if varied_parameter not in SWEEP_PARAMETERS:
        raise ValueError(
            f"Unsupported parameter '{varied_parameter}'. Allowed: {', '.join(SWEEP_PARAMETERS)}"
        )
    points = SWEEP_PARAMETERS[varied_parameter]["values"] if values is None else values
    if not isinstance(points, list) or not 1 <= len(points) <= MAX_POINTS:
        raise ValueError(f"values must be a list of 1 to {MAX_POINTS} numbers")
    for value in [*points, irradiance]:
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError("sweep values and irradiance must be finite numbers")

    base = MODELS["manzanares"].make_config(parameter_set, geometry or Geometry())
    solver = ManzanaresBasedAnalyticalModel()
    series = []
    for value in map(float, points):
        inputs = ManzanaresInputs.from_parameter_set(base, gsr_w_m2=float(irradiance))
        setattr(inputs, varied_parameter, value)
        if varied_parameter == "t_ambient_k":
            inputs.t_inlet_k = value
        out = solver.solve(inputs)
        valid = out.convergence_status in VALID_STATUSES
        series.append({
            "x": value,
            "status": out.convergence_status,
            "electrical_power_kw": round(out.electrical_power_w / 1000.0, 4) if valid else None,
            "collector_efficiency": round(out.collector_efficiency, 6) if valid else None,
            "chimney_efficiency": round(out.chimney_efficiency, 6) if valid else None,
            "overall_efficiency": round(out.overall_efficiency, 6) if valid else None,
            "temperature_rise_k": round(out.temperature_rise_k, 4) if valid else None,
            "air_velocity_m_s": round(out.air_velocity_m_s, 4) if valid else None,
            "mass_flow_rate_kg_s": round(out.mass_flow_rate_kg_s, 4) if valid else None,
            "buoyancy_pressure_pa": round(out.buoyancy_pressure_pa, 4) if valid else None,
        })
    fixed = {
        "gsr_w_m2": float(irradiance),
        "collector_diameter_m": base.collector_diameter_m,
        "chimney_height_m": base.chimney_height_m,
        "chimney_diameter_m": base.chimney_diameter_m,
        "t_ambient_k": base.ambient_temperature_k,
    }
    fixed.pop(varied_parameter)
    return {
        "model_id": "manzanares",
        "parameter_set": parameter_set,
        "varied_parameter": varied_parameter,
        "unit": SWEEP_PARAMETERS[varied_parameter]["unit"],
        "fixed_parameters": fixed,
        "points": series,
    }
