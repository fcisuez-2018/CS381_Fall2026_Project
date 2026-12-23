# interface for all data sources

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator

import pandas as pd


# every source gives data in chunks
class BaseDataSource(ABC):

    @abstractmethod
    def stream_chunks(self, chunk_size: int) -> Iterator[pd.DataFrame]:
        ...

    @staticmethod
    def validate_chunk_size(chunk_size: int) -> None:
        if isinstance(chunk_size, bool) or not isinstance(chunk_size, int) or chunk_size <= 0:
            raise ValueError("chunk_size must be a positive integer")
