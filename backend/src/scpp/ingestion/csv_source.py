# reads a csv in chunks

from __future__ import annotations

from collections.abc import Iterator, Sequence
from pathlib import Path

import pandas as pd

from scpp.domain.validation import missing_bands, validate_environmental_frame
from scpp.ingestion.base import BaseDataSource


# reads a csv chunk by chunk and checks each one
class CSVDataSource(BaseDataSource):

    def __init__(
        self,
        path: str | Path,
        *,
        encoding: str = "utf-8-sig",
        delimiter: str = ",",
        validate: bool = True,
        require_eligibility_masks: bool = False,
        required_bands: Sequence[str] = (),
        absent_columns: Sequence[str] = (),
    ) -> None:
        self.path = Path(path)
        self.encoding = encoding
        self.delimiter = delimiter
        self.validate = validate
        self.require_eligibility_masks = require_eligibility_masks
        self.required_bands = tuple(required_bands)
        self.absent_columns = tuple(absent_columns)

    def stream_chunks(self, chunk_size: int) -> Iterator[pd.DataFrame]:
        self.validate_chunk_size(chunk_size)
        if not self.path.is_file():
            raise FileNotFoundError(f"CSV source does not exist: {self.path.name}")
        try:
            reader = pd.read_csv(self.path, chunksize=chunk_size, encoding=self.encoding, sep=self.delimiter)
            with reader:
                for number, frame in enumerate(reader, start=1):
                    errors = self._errors(frame)
                    if errors:
                        raise ValueError(f"Invalid CSV chunk {number}: {'; '.join(errors)}")
                    yield frame
        except pd.errors.EmptyDataError as exc:
            raise ValueError(f"CSV source is empty: {self.path.name}") from exc
        except pd.errors.ParserError as exc:
            raise ValueError(f"Could not parse CSV source {self.path.name}: {exc}") from exc

    def _errors(self, frame: pd.DataFrame) -> list[str]:
        errors = []
        absent = missing_bands(frame, self.required_bands)
        if absent:
            errors.append(f"requested bands have no values: {', '.join(absent)}")
        if self.validate:
            errors += validate_environmental_frame(
                frame, require_eligibility_masks=self.require_eligibility_masks, absent=self.absent_columns,
            )
        return errors

    # counts rows without parsing
    def count_rows(self) -> int:
        lines, last = 0, b"\n"
        with self.path.open("rb") as handle:
            while block := handle.read(1 << 20):
                lines += block.count(b"\n")
                last = block[-1:]
        return max(0, lines + (last != b"\n") - 1)
