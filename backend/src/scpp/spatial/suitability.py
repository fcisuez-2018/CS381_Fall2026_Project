# score from 0 to 1 for suitable sites

from __future__ import annotations

from typing import Any

from scpp.spatial.screening import ScreeningConfig

# no road data yet, always missing
WEIGHTS: dict[str, float] = {
    "energy_potential": 0.45,
    "slope_flatness": 0.25,
    "grid_proximity": 0.20,
    "road_accessibility": 0.10,
}


def _closeness(value: float | None, limit: float) -> float | None:
    if value is None or limit <= 0:
        return None
    return round(min(1.0, max(0.0, 1.0 - value / limit)), 4)


# missing criteria are skipped and the weights rescaled
def score_sites(sites: list[dict[str, Any]], config: ScreeningConfig) -> list[dict[str, Any]]:
    best = max((site["mean_power_kw"] for site in sites), default=0.0)
    scored = []
    for site in sites:
        scores = {
            "energy_potential": round(site["mean_power_kw"] / best, 4) if best > 0 else 0.0,
            "slope_flatness": _closeness(site.get("slope_deg"), config.max_slope_deg),
            "grid_proximity": _closeness(site.get("grid_distance_km"), config.max_grid_distance_km),
            "road_accessibility": _closeness(site.get("road_distance_km"), 50.0),
        }
        available = {name: value for name, value in scores.items() if value is not None}
        weight = sum(WEIGHTS[name] for name in available)
        scored.append({
            **site,
            "suitability_score": round(sum(WEIGHTS[n] * v for n, v in available.items()) / weight, 4),
            "criterion_scores": scores,
            "missing_criteria": [name for name, value in scores.items() if value is None],
        })
    return scored
