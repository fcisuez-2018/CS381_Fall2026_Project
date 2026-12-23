# times the physics with and without the process pool

from __future__ import annotations

import os
import tempfile
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from scpp.ingestion import CSVDataSource, ProducerConsumerPipeline
from scpp.simulation import MODELS, ChunkPool, Geometry, consumers_for, evaluate_chunk


# makes a big fake file, block by block
def write_synthetic_csv(path: Path, rows: int, *, sites: int = 100, seed: int = 7, block: int = 100_000) -> None:
    rng = np.random.default_rng(seed)
    for start in range(0, rows, block):
        index = np.arange(start, min(start + block, rows))
        size = len(index)
        frame = pd.DataFrame({
            "record_id": index,
            "timestamp": (pd.Timestamp("2026-01-01", tz="UTC") + pd.to_timedelta(index // sites, unit="h"))
            .strftime("%Y-%m-%dT%H:%M:%SZ"),
            "latitude": 29.0 + (index % sites) * 0.02,
            "longitude": 32.6,
            "site_id": np.char.add("load-", (index % sites).astype(str)),
            "G_irrad": rng.uniform(100, 1000, size).round(1),
            "T_air_c": rng.uniform(5, 42, size).round(1),
            "AOD": rng.uniform(0.05, 0.6, size).round(3),
            "u10": rng.uniform(-6, 6, size).round(2),
            "v10": rng.uniform(-6, 6, size).round(2),
            "z0": 0.03, "theta_deg": 10.0,
            "RH": rng.uniform(15, 80, size).round(1),
            "slope_deg": 1.0, "land_cover_class": 60, "is_protected": False, "distance_to_hv_line_km": 5.0,
            "source_catalog": "SYNTHETIC_GENERATOR", "source_bands": "generated",
        })
        frame.to_csv(path, index=False, mode="w" if start == 0 else "a", header=start == 0)


# pool start time is included
def run_benchmark(rows: dict[str, int], workers: list[int] | None = None, chunk_size: int = 5_000) -> dict[str, Any]:
    counts = sorted(set(workers or [1, os.cpu_count() or 1]))
    results = []
    with tempfile.TemporaryDirectory() as folder:
        for model_id, size in rows.items():
            path = Path(folder) / f"{model_id}.csv"
            write_synthetic_csv(path, size)
            model = MODELS[model_id]
            config = model.make_config(model.parameter_sets[0], Geometry())

            started = time.perf_counter()
            expected = [
                evaluate_chunk(frame, model_id, config)["net_scpp_output_kw"].to_numpy()
                for frame in CSVDataSource(path).stream_chunks(chunk_size)
            ]
            sequential = time.perf_counter() - started
            results.append(_entry(model_id, size, "sequential, no pool", 0, sequential, sequential, True))
            for count in counts:
                actual: dict[int, np.ndarray] = {}

                def keep(frame: pd.DataFrame, store: dict[int, np.ndarray] = actual) -> None:
                    store[int(frame["record_id"].iloc[0])] = frame["net_scpp_output_kw"].to_numpy()

                started = time.perf_counter()
                with ChunkPool(model_id, config, processes=count) as pool:
                    ProducerConsumerPipeline(
                        CSVDataSource(path), pool, consumer_count=consumers_for(count), output_handler=keep,
                        stop_on_error=True,
                    ).run(chunk_size=chunk_size)
                elapsed = time.perf_counter() - started
                matches = len(actual) == len(expected) and all(
                    np.array_equal(actual[key], want) for key, want in zip(sorted(actual), expected, strict=True)
                )
                results.append(_entry(model_id, size, "pool", count, elapsed, sequential, matches))
    return {"cpu_count": os.cpu_count(), "chunk_size": chunk_size, "results": results}


def _entry(model_id, rows, mode, workers, seconds, sequential, matches) -> dict[str, Any]:
    return {
        "model_id": model_id, "rows": rows, "mode": mode, "workers": workers, "seconds": round(seconds, 3),
        "rows_per_second": round(rows / seconds), "speedup_vs_sequential": round(sequential / seconds, 2),
        "matches_sequential": bool(matches),
    }
