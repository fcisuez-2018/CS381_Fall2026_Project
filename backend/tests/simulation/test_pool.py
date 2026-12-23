# process pool tests

from __future__ import annotations

import contextlib
import os
import threading
import time

import pandas as pd
import pytest

from scpp.ingestion import CSVDataSource, ProducerConsumerPipeline
from scpp.simulation import (
    ChunkPool,
    Geometry,
    WorkerCrashedError,
    consumers_for,
    evaluate_chunk,
    evaluate_sequential,
    get_model,
)


def config_for(model_id):
    model = get_model(model_id)
    return model.make_config(model.parameter_sets[0], Geometry())


@pytest.fixture(scope="module")
def weather(data_dir) -> pd.DataFrame:
    return pd.read_csv(data_dir / "weather" / "nasa_power_suez_sinai_2025.csv", nrows=1_200)


@pytest.mark.parametrize("model_id", ["appendix", "manzanares"])
def test_pooled_pipeline_matches_sequential_and_fills_every_worker(model_id, weather, tmp_path):
    path = tmp_path / "weather.csv"
    weather.to_csv(path, index=False)
    config = config_for(model_id)
    with ChunkPool(model_id, config, processes=2) as pool:
        report = ProducerConsumerPipeline(
            CSVDataSource(path), pool, consumer_count=consumers_for(2), collect_outputs=True
        ).run(chunk_size=100)
    assert report.succeeded and report.chunks_processed == 12
    assert 2 <= pool.max_in_flight <= consumers_for(2)
    expected = evaluate_sequential(CSVDataSource(path).stream_chunks(100), model_id, config)
    pd.testing.assert_frame_equal(pd.concat(report.outputs), pd.concat(expected), check_exact=True)


def test_pool_requires_start(weather):
    with pytest.raises(RuntimeError, match="with block"):
        ChunkPool("appendix", config_for("appendix"), processes=1)(weather)


@pytest.mark.parametrize("processes", [0, -1, True])
def test_invalid_process_count(processes):
    with pytest.raises(ValueError, match="processes"):
        ChunkPool("appendix", None, processes=processes)


def test_worker_exception_reaches_the_caller(weather):
    with ChunkPool("appendix", config_for("appendix"), processes=1) as pool:
        with pytest.raises(ValueError, match="Missing physics columns"):
            pool(weather.drop(columns="AOD"))


# kills the worker that opens it
class KillsWorker:

    def __reduce__(self):
        return os._exit, (1,)


def test_dead_worker_raises_instead_of_hanging(weather):
    with ChunkPool("appendix", KillsWorker(), processes=1) as pool:
        with pytest.raises(WorkerCrashedError):
            pool(weather)


def test_input_frame_is_not_modified(weather):
    before = weather.copy()
    evaluate_chunk(weather, "manzanares", config_for("manzanares"))
    pd.testing.assert_frame_equal(weather, before)


@pytest.mark.parametrize("busy", [False, True])
def test_shutdown_never_hangs_after_a_worker_is_killed(weather, busy):
    before = set(threading.enumerate())
    big = pd.concat([weather] * 10, ignore_index=True)

    def use_pool():
        with ChunkPool("manzanares", config_for("manzanares"), processes=2) as pool:
            pool(weather)
            callers = [threading.Thread(target=swallow, args=(pool, big)) for _ in range(4 if busy else 0)]
            for caller in callers:
                caller.start()
            time.sleep(0.05)
            for worker in pool._workers:
                worker.kill()
            for caller in callers:
                caller.join()

    def swallow(pool, frame):
        with contextlib.suppress(WorkerCrashedError):
            pool(frame)

    user = threading.Thread(target=use_pool, daemon=True)
    user.start()
    user.join(15)
    assert not user.is_alive()
    assert set(threading.enumerate()) <= before
