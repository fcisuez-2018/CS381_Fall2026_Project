# runs the physics in a process pool

from __future__ import annotations

import multiprocessing as mp
import multiprocessing.pool
import os
import threading
from collections.abc import Iterable
from typing import Any

import pandas as pd

from scpp.simulation.registry import get_model

_POLL_SECONDS = 0.2


# a worker died, maybe out of memory
class WorkerCrashedError(RuntimeError):
    pass


# runs inside a worker
def evaluate_chunk(frame: pd.DataFrame, model_id: str, config: Any) -> pd.DataFrame:
    return get_model(model_id).evaluate(frame, config)


# 2 extra threads so workers stay busy during writes
def consumers_for(processes: int) -> int:
    return processes + 2


# shared process pool, each call waits for its own chunk
class ChunkPool:

    def __init__(self, model_id: str, config: Any, *, processes: int | None = None) -> None:
        selected = (os.cpu_count() or 1) if processes is None else processes
        if isinstance(selected, bool) or not isinstance(selected, int) or selected < 1:
            raise ValueError("processes must be a positive integer")
        self.model_id, self.config, self.processes = model_id, config, selected
        self.max_in_flight = 0
        self._in_flight = 0
        self._lock = threading.Lock()
        self._pool: mp.pool.Pool | None = None
        self._workers: list[Any] = []

    def __enter__(self) -> ChunkPool:
        if self._pool is not None:
            raise RuntimeError("The pool is already started")
        self._pool = mp.get_context("spawn").Pool(processes=self.processes)
        # pool replaces a dead worker and loses its task, so we would wait forever.
        # keep the first processes to notice it
        self._workers = list(self._pool._pool)
        return self

    def __exit__(self, exc_type, exc, traceback) -> None:
        pool, self._pool = self._pool, None
        if pool is not None:
            _shut_down(pool)

    def __call__(self, frame: pd.DataFrame) -> pd.DataFrame:
        pool = self._pool
        if pool is None:
            raise RuntimeError("Use ChunkPool inside a with block")
        if not isinstance(frame, pd.DataFrame):
            raise TypeError("frame must be a pandas DataFrame")
        with self._lock:
            self._in_flight += 1
            self.max_in_flight = max(self.max_in_flight, self._in_flight)
        try:
            task = pool.apply_async(evaluate_chunk, (frame, self.model_id, self.config))
            while True:
                try:
                    return task.get(timeout=_POLL_SECONDS)
                except mp.TimeoutError:
                    if any(worker.exitcode is not None for worker in self._workers) and not task.ready():
                        raise WorkerCrashedError("A simulation worker process stopped unexpectedly") from None
        finally:
            with self._lock:
                self._in_flight -= 1


# pool.close and terminate can hang if a worker was killed, so do it by hand
def _shut_down(pool: mp.pool.Pool) -> None:
    # private attributes, same in python 3.11 to 3.14
    pool._terminate.cancel()  # the exit hook would call terminate() again
    pool._state = mp.pool.TERMINATE
    pool._worker_handler._state = mp.pool.TERMINATE  # stop replacing workers
    pool._change_notifier.put(None)
    pool._worker_handler.join()
    for worker in pool._pool:
        worker.kill()
    for worker in pool._pool:
        worker.join()
    pool._result_handler._state = pool._task_handler._state = mp.pool.TERMINATE
    # the workers are dead, so release their lock
    if pool._outqueue._wlock is not None:  # no lock on windows
        pool._outqueue._wlock.acquire(timeout=1)
        pool._outqueue._wlock.release()
    pool._inqueue._reader.close()  # frees the task thread if it is blocked on a full pipe
    pool._task_handler.join()
    pool._outqueue._writer.close()  # end of file for the result thread
    pool._result_handler.join()


# no pool, for comparing results
def evaluate_sequential(frames: Iterable[pd.DataFrame], model_id: str, config: Any) -> list[pd.DataFrame]:
    return [evaluate_chunk(frame, model_id, config) for frame in frames]
