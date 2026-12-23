# routes to start runs and read results

from __future__ import annotations

from flask import Blueprint, jsonify

from scpp.api.parsing import int_arg, json_body
from scpp.services.container import Services
from scpp.services.runs import RunRequest


def runs_blueprint(services: Services) -> Blueprint:
    api = Blueprint("runs", __name__)
    dashboard = services.dashboard

    @api.post("/runs")
    def start_run():
        run_id = services.runs.start(RunRequest.from_dict(json_body()))
        location = f"/api/runs/{run_id}"
        return jsonify({"run_id": run_id, "status": "running", "url": location}), 202, {"Location": location}

    @api.get("/runs")
    def list_runs():
        return jsonify({"runs": dashboard.list_runs(int_arg("limit", 50))})

    @api.get("/runs/<run_id>")
    def get_run(run_id: str):
        return jsonify(dashboard.run(run_id))

    @api.get("/runs/<run_id>/daily")
    def daily(run_id: str):
        return jsonify(dashboard.daily(run_id))

    @api.get("/runs/<run_id>/monthly")
    def monthly(run_id: str):
        return jsonify(dashboard.monthly(run_id))

    @api.get("/runs/<run_id>/seasonal")
    def seasonal(run_id: str):
        return jsonify(dashboard.seasonal(run_id))

    @api.get("/runs/<run_id>/sites")
    def sites(run_id: str):
        return jsonify(dashboard.sites(run_id))

    @api.get("/runs/<run_id>/rankings")
    def rankings(run_id: str):
        return jsonify(dashboard.rankings(run_id))

    return api
