# the scpp command: serve, simulate, sensor, benchmark, fetch-grid

from __future__ import annotations

import argparse
import dataclasses
import json
import sys
import time
from pathlib import Path

from scpp.config import Settings
from scpp.domain.datasets import DATASETS, DEFAULT_DATASET_ID
from scpp.domain.models import DataOrigin, GridDistanceSource, SensorStation
from scpp.logging_config import configure_logging
from scpp.simulation import DEFAULT_MODEL_ID, MODELS


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="scpp", description="Solar chimney power plant simulator")
    commands = parser.add_subparsers(dest="command", required=True)

    serve = commands.add_parser("serve", help="start the API, telemetry server and database")
    serve.add_argument("--host", help="API address (default 127.0.0.1)")
    serve.add_argument("--port", type=int, help="API port (default 5000)")
    serve.add_argument("--telemetry-port", type=int, help="telemetry port (default 8765)")
    serve.add_argument("--demo-sensors", action="store_true", help="add three simulated sensors")

    simulate = commands.add_parser("simulate", help="run one simulation and print its ranking")
    source = simulate.add_mutually_exclusive_group()
    source.add_argument("--dataset", default=DEFAULT_DATASET_ID, choices=[d.dataset_id for d in DATASETS if d.runnable])
    source.add_argument("--csv", type=Path, help="your own canonical weather CSV; needs --data-origin")
    simulate.add_argument("--data-origin", choices=list(DataOrigin), help="origin of the --csv file")
    simulate.add_argument("--model", default=DEFAULT_MODEL_ID, choices=list(MODELS))
    simulate.add_argument("--parameter-set")
    simulate.add_argument("--collector-diameter", type=float, metavar="M")
    simulate.add_argument("--chimney-height", type=float, metavar="M")
    simulate.add_argument("--chimney-diameter", type=float, metavar="M")
    simulate.add_argument("--grid-distance-source", choices=list(GridDistanceSource),
                          help="default: the dataset's usual one")
    simulate.add_argument("--processes", type=int)
    simulate.add_argument("--chunk-size", type=int)

    sensor = commands.add_parser("sensor", help="run one simulated sensor")
    sensor.add_argument("--station", default="turbine_hub", choices=list(SensorStation))
    sensor.add_argument("--site", default="site-suez-001")
    sensor.add_argument("--sensor-id")
    sensor.add_argument("--host", help="telemetry server address")
    sensor.add_argument("--port", type=int, help="telemetry server port")
    sensor.add_argument("--interval", type=float, default=1.0, help="seconds between readings")
    sensor.add_argument("--count", type=int, help="stop after this many readings")

    benchmark = commands.add_parser("benchmark", help="time both models with one worker and with all cores")
    benchmark.add_argument("--appendix-rows", type=int, default=500_000)
    benchmark.add_argument("--manzanares-rows", type=int, default=50_000)
    benchmark.add_argument("--workers", type=int, nargs="+", help="worker counts (default: 1 and all cores)")
    benchmark.add_argument("--chunk-size", type=int, default=5_000)

    grid = commands.add_parser("fetch-grid", help="download the satellite weather grid (needs the 'grid' extra)")
    grid.add_argument("--step", type=float, default=0.1, choices=[0.1, 0.05],
                      help="cell size in degrees; 0.05 takes about four days of free requests (default 0.1)")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    try:
        settings = Settings.from_env()
        configure_logging(settings.log_level)
        return {"serve": _serve, "simulate": _simulate, "sensor": _sensor, "benchmark": _benchmark,
                "fetch-grid": _fetch_grid}[args.command](args, settings)
    except KeyboardInterrupt:
        return 130
    except (ValueError, LookupError, OSError, RuntimeError) as exc:
        print(f"scpp: {exc}", file=sys.stderr)
        return 1


def _serve(args: argparse.Namespace, settings: Settings) -> int:
    from scpp.api.server import Application

    changes = {"api_host": args.host, "api_port": args.port, "telemetry_port": args.telemetry_port}
    settings = dataclasses.replace(settings, **{k: v for k, v in changes.items() if v is not None})
    settings.validate()
    application = Application(settings, demo=args.demo_sensors)
    address = application.start()
    telemetry = application.services.telemetry.server
    print(f"API        {address}/api/health")
    print(f"Telemetry  {telemetry.host}:{telemetry.port} (TCP)")
    print(f"Database   {settings.database_path}")
    print("Press Ctrl+C to stop.", flush=True)
    try:
        while True:
            time.sleep(1)
    finally:
        application.stop()


def _simulate(args: argparse.Namespace, settings: Settings) -> int:
    from scpp.services.container import Services
    from scpp.services.runs import RunRequest, RunSource

    if (args.csv is None) != (args.data_origin is None):
        raise ValueError("--csv and --data-origin must be used together")
    geometry = {
        "collector_diameter_m": args.collector_diameter, "chimney_height_m": args.chimney_height,
        "chimney_diameter_m": args.chimney_diameter,
    }
    request = RunRequest.from_dict({
        "dataset_id": args.dataset, "model_id": args.model, "parameter_set": args.parameter_set,
        "geometry": geometry, "grid_distance_source": args.grid_distance_source, "processes": args.processes,
        "chunk_size": args.chunk_size,
    })
    source = RunSource(args.csv, args.csv.name, DataOrigin(args.data_origin)) if args.csv else None
    services = Services.build(settings)
    run_id = services.runs.execute(request, source)
    run, ranking = services.dashboard.run(run_id), services.dashboard.rankings(run_id)["rankings"]
    print(f"Run {run_id}  {run['model_id']} / {run['parameter_set']}  data: {run['data_origin']}")
    print(f"{run['rows_processed']} rows, {run['kpis']['eligible_sites']} of {run['kpis']['sites']} sites eligible")
    for row in ranking[:20]:
        print(f"{row['rank']:>4}  {row['site_id']:<28} {row['mean_power_kw']:>9.2f} kW mean"
              f"  score {row['suitability_score']:.2f}")
    return 0


def _sensor(args: argparse.Namespace, settings: Settings) -> int:
    from scpp.telemetry import SimulatedSensor

    if args.interval < 0 or (args.count is not None and args.count < 1):
        raise ValueError("--interval cannot be negative and --count must be at least 1")
    sensor = SimulatedSensor(
        args.station, host=args.host or settings.telemetry_host, port=args.port or settings.telemetry_port,
        site_id=args.site, sensor_id=args.sensor_id, interval=args.interval, max_readings=args.count,
    )
    sensor.start()
    try:
        while sensor.is_alive():
            sensor.join(0.5)
    finally:
        sensor.stop()
    print(f"Sent {sensor.sent} readings")
    return 0


def _fetch_grid(args: argparse.Namespace, settings: Settings) -> int:
    try:
        from scpp.gridfetch.build import build_grid

        build_grid(settings.data_dir, settings.database_path.parent / "grid-cache", step=args.step,
                   say=lambda text: print(text, flush=True))
    except ModuleNotFoundError as exc:
        raise RuntimeError(f"Missing package '{exc.name}'. Run: pip install -e \"backend[grid]\"") from None
    return 0


def _benchmark(args: argparse.Namespace, settings: Settings) -> int:
    from scpp.services.benchmark import run_benchmark

    if min(args.appendix_rows, args.manzanares_rows, args.chunk_size, *(args.workers or [1])) < 1:
        raise ValueError("Benchmark sizes and worker counts must be positive")
    report = run_benchmark({"appendix": args.appendix_rows, "manzanares": args.manzanares_rows},
                           args.workers, args.chunk_size)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
