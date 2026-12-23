# routes for the map, data grid and charts pages

from __future__ import annotations

from flask import Blueprint, Response, jsonify, request

from scpp.api.parsing import int_arg
from scpp.services.container import Services
from scpp.services.explore import MAX_PAGE_SIZE
from scpp.services.live_series import MAX_MINUTES
from scpp.simulation import materials


def explore_blueprint(services: Services) -> Blueprint:
    api = Blueprint("explore", __name__)
    explore = services.explore

    def names(argument: str) -> list[str]:
        return [name for name in request.args.get(argument, "").split(",") if name]

    def selection() -> dict:
        return {
            "period": request.args.get("period"), "region": request.args.get("region", "all"),
            "sort": request.args.get("sort"), "filters": request.args.get("filter"),
        }

    @api.get("/map/regions")
    def regions():
        return jsonify(explore.regions())

    @api.get("/map/cells")
    def cells():
        return jsonify(explore.cells(
            request.args.get("run_id", ""), request.args.get("region", "all"),
            request.args.get("metric", "power_kw"), request.args.get("period"),
        ))

    @api.get("/map/midday")
    def midday():
        return jsonify(explore.midday(
            request.args.get("run_id", ""), request.args.get("cell", ""), request.args.get("month")))

    @api.get("/data/<source>")
    def data(source: str):
        return jsonify(explore.data(
            source, **selection(), page=int_arg("page", 1, high=1_000_000),
            page_size=int_arg("page_size", 200, high=MAX_PAGE_SIZE),
        ))

    @api.get("/data/<source>/export")
    def export(source: str):
        lines = explore.export(source, **selection(), columns=names("columns"))
        return Response(lines, mimetype="text/csv", headers={"Content-Disposition": "attachment; filename=data.csv"})

    @api.get("/charts/series")
    def series():
        kind, variables = request.args.get("kind", "time"), names("variables")
        source = request.args.get("source", "")
        if source == "sensors":
            minutes = int_arg("minutes", 5, high=MAX_MINUTES)
            return jsonify(services.live.series(kind=kind, variables=variables, minutes=minutes))
        return jsonify(explore.series(
            source, kind=kind, variables=variables, region=request.args.get("region", "all"),
            period=request.args.get("period"), cell=request.args.get("cell"), group_by=request.args.get("group_by"),
        ))

    @api.get("/materials")
    def list_materials():
        return jsonify(materials())

    return api
