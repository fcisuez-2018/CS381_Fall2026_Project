# producer consumer pipeline with a bounded queue

from __future__ import annotations

import logging
import queue
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field

import pandas as pd

from scpp.ingestion.base import BaseDataSource

_LOG = logging.getLogger(__name__)
_STOP = object()


@dataclass(frozen=True, slots=True)
class PipelineChunk:
    sequence: int
    frame: pd.DataFrame


@dataclass(slots=True)
class PipelineReport:
    chunks_processed: int = 0
    rows_read: int = 0
    rows_emitted: int = 0
    elapsed_seconds: float = 0.0
    outputs: list[pd.DataFrame] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def succeeded(self) -> bool:
        return not self.errors


# reads the source and fills the queue
class IngestionProducer(threading.Thread):

    def __init__(self, source, work_queue, chunk_size, consumer_count,
                 report, report_lock, stop_event) -> None:
        super().__init__(name="scpp-producer", daemon=True)
        self.source = source
        self.work_queue = work_queue
        self.chunk_size = chunk_size
        self.consumer_count = consumer_count
        self.report = report
        self.report_lock = report_lock
        self.stop_event = stop_event

    def run(self) -> None:
        sequence = 0
        try:
            for frame in self.source.stream_chunks(self.chunk_size):
                if self.stop_event.is_set():
                    break
                item = PipelineChunk(sequence=sequence, frame=frame)
                # timeout so we notice if a worker fails
                while not self.stop_event.is_set():
                    try:
                        self.work_queue.put(item, timeout=0.1)
                        with self.report_lock:
                            self.report.rows_read += len(frame)
                        sequence += 1
                        break
                    except queue.Full:
                        continue
        except Exception as exc:  # propagate source failures to the report
            with self.report_lock:
                self.report.errors.append(f"Producer: {type(exc).__name__}: {exc}")
            self.stop_event.set()
        finally:
            # one stop marker per consumer
            for _ in range(self.consumer_count):
                while True:
                    try:
                        self.work_queue.put(_STOP, timeout=0.1)
                        break
                    except queue.Full:
                        continue


# one reader, many consumers, memory stays bounded
class ProducerConsumerPipeline:

    def __init__(
        self,
        source: BaseDataSource,
        processor: Callable[[pd.DataFrame], pd.DataFrame],
        *,
        queue_size: int = 20,
        consumer_count: int = 2,
        output_handler: Callable[[pd.DataFrame], None] | None = None,
        collect_outputs: bool = False,
        stop_on_error: bool = False,
    ) -> None:
        if isinstance(queue_size, bool) or not isinstance(queue_size, int) or queue_size <= 0:
            raise ValueError("queue_size must be a positive integer")
        if isinstance(consumer_count, bool) or not isinstance(consumer_count, int) or consumer_count <= 0:
            raise ValueError("consumer_count must be a positive integer")
        self.source = source
        self.processor = processor
        self.queue_size = queue_size
        self.consumer_count = consumer_count
        self.output_handler = output_handler
        self.collect_outputs = collect_outputs
        self.stop_on_error = stop_on_error

    def run(self, *, chunk_size: int) -> PipelineReport:
        BaseDataSource.validate_chunk_size(chunk_size)
        work_queue: queue.Queue[PipelineChunk | object] = queue.Queue(maxsize=self.queue_size)
        report = PipelineReport()
        report_lock = threading.Lock()
        stop_event = threading.Event()
        started = time.perf_counter()
        outputs: dict[int, pd.DataFrame] = {}

        def consumer(worker_number: int) -> None:
            while True:
                item = work_queue.get()
                try:
                    if item is _STOP:
                        return
                    assert isinstance(item, PipelineChunk)
                    if self.stop_on_error and stop_event.is_set():
                        continue  # keep draining so the producer can finish
                    try:
                        result = self.processor(item.frame.copy())
                        if not isinstance(result, pd.DataFrame):
                            raise TypeError("processor must return a pandas DataFrame")
                        if self.output_handler is not None:
                            self.output_handler(result)
                        with report_lock:
                            if self.collect_outputs:
                                outputs[item.sequence] = result
                            report.chunks_processed += 1
                            report.rows_emitted += len(result)
                    except Exception as exc:
                        with report_lock:
                            report.errors.append(
                                f"Consumer {worker_number}, chunk {item.sequence}: "
                                f"{type(exc).__name__}: {exc}"
                            )
                        if self.stop_on_error:
                            stop_event.set()
                        _LOG.exception(
                            "Chunk processing failed",
                            extra={"event": "chunk_processing_failed", "chunk": item.sequence},
                        )
                finally:
                    work_queue.task_done()

        producer_thread = IngestionProducer(
            self.source, work_queue, chunk_size, self.consumer_count, report, report_lock, stop_event,
        )
        consumers = [
            threading.Thread(target=consumer, args=(i,), name=f"scpp-consumer-{i}", daemon=True)
            for i in range(self.consumer_count)
        ]
        try:
            for thread in consumers:
                thread.start()
            producer_thread.start()
            producer_thread.join()
            for thread in consumers:
                thread.join()
        except BaseException:  # ctrl+c, stop reading
            stop_event.set()
            raise

        report.outputs = [outputs[index] for index in sorted(outputs)]
        report.elapsed_seconds = time.perf_counter() - started
        return report
