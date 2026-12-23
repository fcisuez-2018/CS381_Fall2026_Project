"""
Flask Web Dashboard & REST API (Presentation Layer).
Delegates all business logic to Application Layer services.
Never executes heavy physics or large file I/O directly on request threads.
"""

import os
from typing import Optional
import pandas as pd
from flask import Flask, jsonify, render_template, request
from ro_ddsl.application.acquisition import AcquisitionJobManager
from ro_ddsl.application.parametric import ParametricAnalysisService
from ro_ddsl.application.services import (
    AuditService,
    ConfigurationService,
    DataIngestionService,
    OptimizationService,
    ReportingService,
    SimulationService,
    TelemetryService,
)
from ro_ddsl.config import (
    BIRD_MIGRATION_CORRIDORS,
    GRID_LINE_WAYPOINTS,
    PROTECTED_RESERVES,
    STUDY_REGIONS,
    WEB_DASHBOARD_PORT,
)
from ro_ddsl.dal.database import TelemetryDatabase
from ro_ddsl.telemetry.server import SCPPTelemetryServer

template_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates")
app = Flask(__name__, template_folder=template_dir)

_db: Optional[TelemetryDatabase] = None
_telemetry_server: Optional[SCPPTelemetryServer] = None
_sim_service: Optional[SimulationService] = None
_acq_manager: Optional[AcquisitionJobManager] = None


def set_services(db: TelemetryDatabase, telemetry_server: Optional[SCPPTelemetryServer] = None):
    global _db, _telemetry_server, _sim_service, _acq_manager
    _db = db
    _telemetry_server = telemetry_server
    _sim_service = SimulationService(db)
    _acq_manager = AcquisitionJobManager(db)


def get_db() -> TelemetryDatabase:
    global _db
    if _db is None:
        _db = TelemetryDatabase()
    return _db


def get_sim_service() -> SimulationService:
    global _sim_service
    if _sim_service is None:
        _sim_service = SimulationService(get_db())
    return _sim_service


def get_acq_manager() -> AcquisitionJobManager:
    global _acq_manager
    if _acq_manager is None:
        _acq_manager = AcquisitionJobManager(get_db())
    return _acq_manager


@app.route("/")
def index():
    return render_template("dashboard.html")


@app.route("/api/telemetry/latest", methods=["GET"])
def api_latest_telemetry():
    limit = request.args.get("limit", default=30, type=int)
    return jsonify(TelemetryService(get_db(), _telemetry_server).get_latest(limit=limit))


@app.route("/api/siting/candidates", methods=["GET"])
def api_siting_candidates():
    db = get_db()
    limit = request.args.get("limit", default=1000, type=int)
    eligible_only = request.args.get("eligible_only", default=0, type=int) == 1
    min_lat = request.args.get("min_lat", type=float)
    max_lat = request.args.get("max_lat", type=float)
    min_lon = request.args.get("min_lon", type=float)
    max_lon = request.args.get("max_lon", type=float)
    bounds = None
    if None not in (min_lat, max_lat, min_lon, max_lon):
        bounds = {"min_lat": min_lat, "max_lat": max_lat, "min_lon": min_lon, "max_lon": max_lon}
    sites = db.get_siting_candidates(eligible_only=eligible_only, limit=limit, bounds=bounds)
    stats = db.get_aggregate_stats(bounds=bounds)
    return jsonify({"sites": sites, "stats": stats})


@app.route("/api/audit/logs", methods=["GET"])
def api_audit_logs():
    limit = request.args.get("limit", default=40, type=int)
    return jsonify(AuditService().get_recent(limit=limit))


@app.route("/api/command", methods=["POST"])
def api_remote_command():
    data = request.get_json(silent=True) or {}
    command = data.get("command", "")
    target = data.get("target", "ALL")
    params = data.get("params", {})
    res = TelemetryService(get_db(), _telemetry_server).send_command(command, target=target, params=params)
    return jsonify(res)


@app.route("/api/simulate/run", methods=["POST"])
def api_trigger_simulation():
    data = request.get_json(silent=True) or {}
    num_samples = int(data.get("num_samples", 1500))
    demo_mode = bool(data.get("demo_mode", False))
    auto_acquire = bool(data.get("auto_acquire", False))
    res = get_sim_service().run_background_pipeline(
        num_samples=num_samples,
        config=data.get("config"),
        demo_mode=demo_mode,
        auto_acquire=auto_acquire,
        acquisition_manager=get_acq_manager(),
    )
    if res.get("status") == "ACQUIRING":
        return jsonify(res), 202
    if res.get("status") in ("VALIDATION_FAILED", "DATASET_UNAVAILABLE", "UNSUPPORTED_MODEL"):
        return jsonify(res), 400
    return jsonify({
        "status": "STARTED",
        "run_id": res["run_id"],
        "validation": res["validation"],
        "resolved_sources": res.get("resolved_sources", []),
        "message": "Background configuration-driven simulation started.",
    })


@app.route("/api/simulate/coupled", methods=["POST"])
def api_run_coupled_sample():
    data = request.get_json(silent=True) or {}
    rows = data.get("rows") or [{
        "site_id": data.get("site_id", "SUEZ_SAMPLE_01"),
        "timestamp": data.get("timestamp", "2026-08-15T12:00:00Z"),
        "latitude": float(data.get("latitude", 29.85)),
        "longitude": float(data.get("longitude", 32.65)),
        "G_irrad": float(data.get("G_irrad", 850.0)),
        "T_air_c": float(data.get("T_air_c", 34.0)),
        "u10": float(data.get("u10", 4.0)),
        "v10": float(data.get("v10", 3.0)),
    }]
    df = pd.DataFrame(rows)
    res = SimulationService(get_db()).run_coupled_sample(df)
    return jsonify(res)


@app.route("/api/models", methods=["GET"])
def api_models():
    svc = get_sim_service()
    return jsonify({
        "models": svc.get_model_library(),
        "components": svc.get_physics_components(),
    })


@app.route("/api/sensors", methods=["GET"])
def api_sensors():
    return jsonify({"sensors": TelemetryService(get_db(), _telemetry_server).list_sensors()})


@app.route("/api/config/validate", methods=["POST"])
def api_validate_config():
    data = request.get_json(silent=True) or {}
    return jsonify(get_sim_service().validate_configuration(data))


@app.route("/api/runs/<run_id>", methods=["GET"])
def api_run_status(run_id: str):
    return jsonify(get_sim_service().get_run_status(run_id))


@app.route("/api/acquisition/check", methods=["POST"])
def api_acquisition_check():
    data = request.get_json(silent=True) or {}
    return jsonify(get_acq_manager().check_cache(
        dataset_ids=data.get("dataset_ids", []),
        aoi_bounds=data.get("aoi_bounds", {}),
        start_date=data.get("start_date", "2026-06-01"),
        end_date=data.get("end_date", "2026-08-31"),
    ))


@app.route("/api/acquisition/start", methods=["POST"])
def api_acquisition_start():
    data = request.get_json(silent=True) or {}
    job = get_acq_manager().start_acquisition(
        dataset_id=data.get("dataset_id", ""),
        region_id=data.get("region_id", ""),
        aoi_bounds=data.get("aoi_bounds", {}),
        start_date=data.get("start_date", "2026-06-01"),
        end_date=data.get("end_date", "2026-08-31"),
    )
    return jsonify(job)


@app.route("/api/acquisition/jobs", methods=["GET"])
def api_acquisition_jobs():
    return jsonify({"jobs": get_acq_manager().list_jobs(), "history": get_db().list_acquired_datasets(limit=30)})


@app.route("/api/acquisition/job/<task_id>", methods=["GET"])
def api_acquisition_job_status(task_id: str):
    return jsonify(get_acq_manager().get_job(task_id))


@app.route("/api/acquisition/cancel/<task_id>", methods=["POST"])
def api_acquisition_cancel(task_id: str):
    return jsonify(get_acq_manager().cancel_job(task_id))


@app.route("/api/parametric/run", methods=["POST"])
def api_parametric_run():
    data = request.get_json(silent=True) or {}
    try:
        res = ParametricAnalysisService.run_sweep(
            varied_param=data.get("varied_param", "gsr_w_m2"),
            values=data.get("values"),
            parameter_set=data.get("parameter_set", "baseline"),
        )
        return jsonify(res)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400


@app.route("/api/models/validate-formula", methods=["POST"])
def api_validate_formula():
    data = request.get_json(silent=True) or {}
    equations = data.get("equations", {})
    inputs = data.get("inputs", [])
    return jsonify(SimulationService(get_db()).validate_custom_formula(equations, inputs))


@app.route("/api/datasets/catalogs", methods=["GET"])
def api_dataset_catalogs():
    svc = DataIngestionService()
    return jsonify({"catalogs": svc.list_catalogs(), "gee_adapter": svc.check_gee_adapter()})


@app.route("/api/regions", methods=["GET"])
def api_regions():
    return jsonify({"regions": STUDY_REGIONS})


@app.route("/api/geospatial/layers", methods=["GET"])
def api_geospatial_layers():
    return jsonify({
        "reserves": PROTECTED_RESERVES,
        "bird_corridors": BIRD_MIGRATION_CORRIDORS,
        "grid_waypoints": GRID_LINE_WAYPOINTS,
    })


@app.route("/api/config/default", methods=["GET"])
def api_default_config():
    return jsonify(ConfigurationService(get_db()).get_default_config().to_dict())


@app.route("/api/config/list", methods=["GET"])
def api_list_configs():
    return jsonify({"configurations": ConfigurationService(get_db()).list_configs()})


@app.route("/api/config/save", methods=["POST"])
def api_save_config():
    data = request.get_json(silent=True) or {}
    return jsonify(ConfigurationService(get_db()).save_config(data))


@app.route("/api/runs", methods=["GET"])
def api_list_runs():
    return jsonify({"runs": get_db().list_simulation_runs(limit=20)})


@app.route("/api/suitability/ranking", methods=["GET"])
def api_suitability_ranking():
    opt = OptimizationService(get_db())
    top_n = request.args.get("top_n", default=25, type=int)
    return jsonify({"criteria": opt.get_criteria_metadata(), "ranked_sites": opt.rank_stored_candidates(top_n=top_n)})


@app.route("/api/reports/summary", methods=["GET"])
def api_summary_report():
    return jsonify(ReportingService(get_db()).generate_summary_report())


def run_web_dashboard(
    db: Optional[TelemetryDatabase] = None,
    telemetry_server: Optional[SCPPTelemetryServer] = None,
    port: int = WEB_DASHBOARD_PORT,
    debug: bool = False,
):
    """Starts the Flask Web Dashboard."""
    set_services(db or TelemetryDatabase(), telemetry_server)
    app.run(host="0.0.0.0", port=port, debug=debug, use_reloader=False)


if __name__ == "__main__":
    run_web_dashboard()
