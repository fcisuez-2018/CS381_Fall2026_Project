# starts and runs simulations

from __future__ import annotations

import functools
import logging
import os
import threading
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

from scpp.config import Settings
from scpp.domain.datasets import DEFAULT_DATASET_ID, get_dataset
from scpp.domain.models import ConflictError, DataOrigin, GridDistanceSource, RunStatus
from scpp.ingestion import CSVDataSource, PipelineReport, ProducerConsumerPipeline
from scpp.persistence import AuditRepository, SimulationRepository, SQLiteDatabase
from scpp.services.summaries import SummaryService
from scpp.simulation import DEFAULT_MODEL_ID, ChunkPool, Geometry, consumers_for, evaluate_chunk, get_model
from scpp.spatial import ScreeningConfig, ScreeningEngine, score_sites

_LOG = logging.getLogger(__name__)
MAX_CHUNK_SIZE = 200_000


# settings for one run
@dataclass(frozen=True, slots=True)
class RunRequest:

    dataset_id: str = DEFAULT_DATASET_ID
    model_id: str = DEFAULT_MODEL_ID
    parameter_set: str | None = None
    geometry: Geometry = field(default_factory=Geometry)
    grid_distance_source: GridDistanceSource | None = None  # None = dataset default
    processes: int | None = None
    chunk_size: int | None = None

    def __post_init__(self) -> None:
        model = get_model(self.model_id)
        if self.parameter_set is None:
            object.__setattr__(self, "parameter_set", model.parameter_sets[0])
        model.make_config(self.parameter_set, self.geometry)
        dataset = get_dataset(self.dataset_id)
        lacking = [name for name in model.weather_inputs if name in dataset.absent_columns]
        if lacking:
            raise ValueError(
                f"'{dataset.title}' has no {', '.join(lacking)}, which the model '{self.model_id}' needs. "
                "Choose a Manzanares model for this dataset."
            )
        if self.grid_distance_source is None:
            object.__setattr__(self, "grid_distance_source", GridDistanceSource(dataset.grid_distance_source))
        elif self.grid_distance_source.value != dataset.grid_distance_source == "computed":
            raise ValueError(f"'{dataset.title}' has no power line distance of its own. Use 'computed'.")
        cores = os.cpu_count() or 1
        for name, upper in (("processes", cores), ("chunk_size", MAX_CHUNK_SIZE)):
            value = getattr(self, name)
            if value is None:
                continue
            if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= upper:
                raise ValueError(f"{name} must be a whole number between 1 and {upper}")

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> RunRequest:
        unknown = sorted(set(payload) - set(cls.__slots__))
        if unknown:
            raise ValueError(f"Unknown run settings: {', '.join(unknown)}")
        values = {name: value for name, value in payload.items() if value is not None}
        for name in ("dataset_id", "model_id", "parameter_set", "grid_distance_source"):
            if name in values and not isinstance(values[name], str):
                raise ValueError(f"{name} must be text")
        if "grid_distance_source" in values:
            try:
                values["grid_distance_source"] = GridDistanceSource(values["grid_distance_source"])
            except ValueError:
                raise ValueError("grid_distance_source must be 'dataset' or 'computed'") from None
        values["geometry"] = Geometry.from_dict(values.get("geometry"))
        return cls(**values)

    def to_dict(self) -> dict[str, Any]:
        return {
            "dataset_id": self.dataset_id, "model_id": self.model_id, "parameter_set": self.parameter_set,
            "geometry": self.geometry.overrides(), "grid_distance_source": self.grid_distance_source.value,
            "processes": self.processes, "chunk_size": self.chunk_size,
        }


@dataclass(frozen=True, slots=True)
class RunSource:
    path: Path
    description: str
    data_origin: DataOrigin
    default_chunk_size: int = 50_000
    absent_columns: tuple[str, ...] = ()


# one run at a time
class RunService:

    def __init__(self, settings: Settings, database: SQLiteDatabase) -> None:
        self.settings = settings
        self.database = database
        self.runs = SimulationRepository(database)
        self.summaries = SummaryService(database, settings.data_dir)
        self.audit = AuditRepository(database)
        self._slot = threading.Lock()
        self._thread: threading.Thread | None = None
        self.active_run_id: str | None = None

    def start(self, request: RunRequest) -> str:
        run = self._open(request, None)
        self._thread = threading.Thread(target=self._execute_quietly, args=run, name="scpp-run", daemon=True)
        self._thread.start()
        return run[0]

    # run and wait
    def execute(self, request: RunRequest, source: RunSource | None = None) -> str:
        run = self._open(request, source)
        self._execute(*run)
        return run[0]

    def wait(self, timeout: float | None = None) -> bool:
        if self._thread is None:
            return True
        self._thread.join(timeout)
        return not self._thread.is_alive()

    def source_for(self, dataset_id: str) -> RunSource:
        dataset = get_dataset(dataset_id)
        if not dataset.runnable:
            raise ValueError(f"Dataset '{dataset_id}' has no complete weather data and cannot be simulated")
        return RunSource(
            self.settings.data_dir / dataset.relative_path, dataset.title, dataset.data_origin,
            dataset.default_chunk_size, dataset.absent_columns,
        )

    def _open(self, request: RunRequest, source: RunSource | None) -> tuple[str, RunRequest, RunSource]:
        dataset_id = None if source else request.dataset_id
        source = source or self.source_for(request.dataset_id)
        if not self._slot.acquire(blocking=False):
            raise ConflictError(f"Run {self.active_run_id} is still in progress")
        try:
            run_id = str(uuid.uuid4())
            config = request.to_dict() | {
                "dataset_id": dataset_id,  # None for a custom file
                "processes": request.processes or self.settings.worker_processes,
                "chunk_size": request.chunk_size or source.default_chunk_size,
            }
            rows_total = CSVDataSource(source.path).count_rows() if source.path.is_file() else None
            self.runs.create_run(
                run_id, source_description=source.description, data_origin=source.data_origin.value,
                model_id=request.model_id, parameter_set=request.parameter_set, config=config,
                rows_total=rows_total,
            )
            self.audit.record("simulation.started", entity_type="simulation_run", entity_id=run_id, details=config)
            self.active_run_id = run_id
            return run_id, request, source
        except BaseException:
            self._slot.release()
            raise

    def _execute_quietly(self, *run: Any) -> None:
        try:
            self._execute(*run)
        except Exception:  # already stored on the run and in the audit log
            _LOG.exception("Simulation run failed", extra={"event": "run_failed", "run_id": run[0]})

    def _execute(self, run_id: str, request: RunRequest, source: RunSource) -> None:
        rows_read = 0
        try:
            screening = ScreeningConfig(grid_distance_source=request.grid_distance_source)
            report = self._stream(run_id, request, source, ScreeningEngine(screening))
            rows_read = report.rows_read
            if report.errors:
                raise RuntimeError("; ".join(report.errors[:3]))
            rankings = self._rank(run_id, screening)
            self.runs.save_rankings(run_id, rankings)
            self.summaries.build(run_id)
            self.runs.finish_run(run_id, rows_read=rows_read)
            self.audit.record(
                "simulation.completed", entity_type="simulation_run", entity_id=run_id,
                details={"rows_read": rows_read, "ranked_sites": len(rankings),
                         "elapsed_s": round(report.elapsed_seconds, 3)},
            )
        except BaseException as exc:
            self._record_failure(run_id, exc, rows_read)
            raise
        finally:
            self.active_run_id = None
            self._slot.release()

    def _stream(
        self, run_id: str, request: RunRequest, source: RunSource, screening: ScreeningEngine,
    ) -> PipelineReport:
        model_config = get_model(request.model_id).make_config(request.parameter_set, request.geometry)
        processes = request.processes or self.settings.worker_processes

        def store(calculated: pd.DataFrame) -> None:
            self.runs.save_observations(run_id, screening.evaluate(calculated))

        def run_with(processor) -> PipelineReport:
            return ProducerConsumerPipeline(
                CSVDataSource(source.path, absent_columns=source.absent_columns), processor,
                queue_size=self.settings.queue_maxsize,
                consumer_count=consumers_for(processes), output_handler=store, stop_on_error=True,
            ).run(chunk_size=request.chunk_size or source.default_chunk_size)

        if processes == 1:  # same pipeline without the cost of starting a pool
            return run_with(functools.partial(evaluate_chunk, model_id=request.model_id, config=model_config))
        with ChunkPool(request.model_id, model_config, processes=processes) as pool:
            return run_with(pool)

    # rank suitable sites by mean power
    def _rank(self, run_id: str, screening: ScreeningConfig) -> list[dict[str, Any]]:
        column = f"grid_distance_{screening.grid_distance_source.value}_km"
        with self.database.connect() as db:
            rows = db.execute(
                f"""SELECT site_id, AVG(net_scpp_output_kw) AS mean_power_kw,
                       COUNT(net_scpp_output_kw) AS eligible_observations,
                       AVG(slope_deg) AS slope_deg, AVG({column}) AS grid_distance_km
                    FROM site_results WHERE run_id=? AND eligibility_status='eligible'
                    GROUP BY site_id HAVING eligible_observations > 0
                    ORDER BY mean_power_kw DESC, site_id""",
                (run_id,),
            ).fetchall()
            totals = dict(db.execute(
                "SELECT site_id, COUNT(*) FROM site_results WHERE run_id=? GROUP BY site_id", (run_id,)
            ).fetchall())
        sites = [
            {**dict(row), "rank": rank, "total_observations": totals[row["site_id"]]}
            for rank, row in enumerate(rows, start=1)
        ]
        return score_sites(sites, screening)

    def _record_failure(self, run_id: str, exc: BaseException, rows_read: int) -> None:
        message = str(exc) or type(exc).__name__
        try:
            self.runs.finish_run(run_id, status=RunStatus.FAILED.value, error=message, rows_read=rows_read)
            self.audit.record(
                "simulation.failed", entity_type="simulation_run", entity_id=run_id, severity="ERROR",
                details={"error": message, "rows_read": rows_read},
            )
        except Exception:  # the database itself may be the problem
            _LOG.exception("Could not store the run failure", extra={"event": "run_failure_lost", "run_id": run_id})
