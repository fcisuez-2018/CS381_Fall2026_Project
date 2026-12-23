# csv reader tests

import pandas as pd
import pytest

from scpp.ingestion import CSVDataSource


def test_csv_source_yields_requested_chunk_sizes(sample_csv):
    chunks = list(CSVDataSource(sample_csv).stream_chunks(2))
    assert [len(chunk) for chunk in chunks] == [2, 1]
    assert sum(map(len, chunks)) == 3


@pytest.mark.parametrize("size", [0, -1, 1.5, True])
def test_invalid_chunk_size_is_rejected(size, sample_csv):
    with pytest.raises(ValueError, match="chunk_size"):
        list(CSVDataSource(sample_csv).stream_chunks(size))


def test_missing_source_is_reported(tmp_path):
    with pytest.raises(FileNotFoundError):
        list(CSVDataSource(tmp_path / "missing.csv").stream_chunks(10))


def test_invalid_chunk_is_rejected(tmp_path, sample_csv):
    frame = pd.read_csv(sample_csv)
    frame.loc[0, "RH"] = 150
    path = tmp_path / "bad.csv"
    frame.to_csv(path, index=False)
    with pytest.raises(ValueError, match="Invalid CSV chunk 1"):
        list(CSVDataSource(path).stream_chunks(2))


def test_row_count_ignores_header_and_missing_final_newline(tmp_path):
    path = tmp_path / "rows.csv"
    for text, expected in (("a\n1\n2\n", 2), ("a\n1\n2", 2), ("a\n", 0), ("", 0)):
        path.write_text(text)
        assert CSVDataSource(path).count_rows() == expected


# some satellite exports only have a timestamp
def test_timestamp_only_export_is_rejected(tmp_path):
    path = tmp_path / "modis.csv"
    path.write_text("system:index,asset_id,timestamp\nx,MODIS/061/MCD19A2_GRANULES,2026-06-01T01:35:00Z\n")
    source = CSVDataSource(path, validate=False, required_bands=["Optical_Depth_047", "Optical_Depth_055"])
    with pytest.raises(ValueError, match="requested bands have no values"):
        list(source.stream_chunks(10))
