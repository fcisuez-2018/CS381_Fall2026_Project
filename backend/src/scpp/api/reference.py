# routes for health, regions, datasets, models, sweeps and saved configs

from __future__ import annotations

from flask import Blueprint, jsonify, request

from scpp.api.parsing import int_arg, json_body, number_arg
from scpp.services.catalog import MAX_TERRAIN_CELLS
from scpp.services.container import Services
from scpp.simulation import Geometry, run_sweep


def reference_blueprint(services: Services) -> Blueprint:
    api = Blueprint("reference", __name__)
    catalog = services.catalog

    @api.get("/health")
    def health():
        report = services.health()
        return jsonify(report), 200 if report["database"]["status"] == "ok" else 503

    @api.get("/regions")
    def regions():
        return jsonify({"regions": catalog.regions()})

    @api.get("/layers")
    def layers():
        return jsonify(catalog.layers())

    @api.get("/terrain/taba")
    def terrain():
        raw = [code for code in request.args.get("land_cover", "").split(",") if code]
        if not all(code.strip().isdigit() for code in raw):
            raise ValueError("land_cover must be a comma-separated list of class codes")
        return jsonify(catalog.terrain(
            max_slope=number_arg("max_slope"),
            land_cover=[int(code) for code in raw],
            bounds={name: number_arg(name) for name in ("min_lat", "max_lat", "min_lon", "max_lon")},
            limit=int_arg("limit", 1_000, high=MAX_TERRAIN_CELLS),
            offset=int_arg("offset", 0, low=0, high=10_000_000),
        ))

    @api.get("/datasets")
    def datasets():
        return jsonify(catalog.datasets())

    @api.get("/models")
    def models():
        return jsonify(catalog.models())

    @api.post("/models/solve")
    def solve():
        return jsonify(catalog.solve(json_body()))

    @api.post("/parametric")
    def parametric():
        body = json_body()
        unknown = sorted(set(body) - {"varied_parameter", "values", "parameter_set", "geometry", "irradiance"})
        if unknown:
            raise ValueError(f"Unknown fields: {', '.join(unknown)}")
        settings = {name: value for name, value in body.items() if value is not None}
        settings["geometry"] = Geometry.from_dict(settings.get("geometry"))
        for name in ("varied_parameter", "parameter_set"):
            if not isinstance(settings.get(name, ""), str):
                raise ValueError(f"{name} must be text")
        return jsonify(run_sweep(settings.pop("varied_parameter", "gsr_w_m2"), **settings))

    @api.get("/configurations")
    def list_configurations():
        rows = services.configurations.list(config_id=request.args.get("config_id"), limit=int_arg("limit", 100))
        return jsonify({"configurations": rows})

    @api.post("/configurations")
    def save_configuration():
        return jsonify(services.configurations.save(json_body())), 201

    @api.get("/audit")
    def audit():
        rows = services.audit.list_events(entity_id=request.args.get("entity_id"), limit=int_arg("limit", 100))
        return jsonify({"events": rows})

    return api
