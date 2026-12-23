# pipeline tests

import threading
import time

import pandas as pd

from scpp.ingestion import BaseDataSource, CSVDataSource, ProducerConsumerPipeline


def test_pipeline_processes_all_rows_and_preserves_order(sample_csv):
    def processor(frame: pd.DataFrame) -> pd.DataFrame:
        result = frame.copy()
        result["processed"] = True
        return result

    report = ProducerConsumerPipeline(
        CSVDataSource(sample_csv), processor, queue_size=1, consumer_count=3, collect_outputs=True
    ).run(chunk_size=1)
    assert report.succeeded
    assert report.chunks_processed == 3
    assert report.rows_read == 3
    assert report.rows_emitted == 3
    assert [len(frame) for frame in report.outputs] == [1, 1, 1]
    assert [frame["record_id"].iloc[0] for frame in report.outputs] == ["obs-0001", "obs-0002", "obs-0003"]
    assert all(frame["processed"].all() for frame in report.outputs)


def test_pipeline_propagates_source_errors(tmp_path):
    source = CSVDataSource(tmp_path / "does-not-exist.csv")
    report = ProducerConsumerPipeline(source, lambda frame: frame).run(chunk_size=10)
    assert not report.succeeded
    assert "FileNotFoundError" in report.errors[0]


def test_pipeline_reports_processor_errors(sample_csv):
    def broken_processor(frame: pd.DataFrame) -> pd.DataFrame:
        raise RuntimeError("deliberate test failure")

    report = ProducerConsumerPipeline(
        CSVDataSource(sample_csv), broken_processor, queue_size=2, consumer_count=2
    ).run(chunk_size=1)
    assert not report.succeeded
    assert len(report.errors) == 3
    assert report.chunks_processed == 0


class CountingSource(BaseDataSource):
    def __init__(self, chunks: int) -> None:
        self.chunks, self.produced = chunks, 0

    def stream_chunks(self, chunk_size):
        for index in range(self.chunks):
            self.produced += 1
            yield pd.DataFrame({"value": [index] * chunk_size})


def test_stop_on_error_ends_the_run_early():
    source = CountingSource(1_000)

    def broken(frame):
        raise RuntimeError("boom")

    report = ProducerConsumerPipeline(source, broken, queue_size=2, consumer_count=2, stop_on_error=True).run(
        chunk_size=1
    )
    assert report.errors
    assert source.produced < 50


def test_queue_bounds_the_chunks_held_in_memory():
    source, lock = CountingSource(60), threading.Lock()
    finished, worst = 0, 0

    def slow(frame):
        nonlocal finished, worst
        time.sleep(0.002)
        with lock:
            worst = max(worst, source.produced - finished)
            finished += 1
        return frame

    report = ProducerConsumerPipeline(source, slow, queue_size=3, consumer_count=2).run(chunk_size=1)
    assert report.chunks_processed == 60
    assert worst <= 3 + 2 + 1


def test_header_only_file_finishes_cleanly(tmp_path, sample_csv):
    path = tmp_path / "empty.csv"
    path.write_text(sample_csv.read_text().splitlines()[0] + "\n")
    report = ProducerConsumerPipeline(CSVDataSource(path), lambda frame: frame).run(chunk_size=100)
    assert report.succeeded
    assert report.rows_read == 0
