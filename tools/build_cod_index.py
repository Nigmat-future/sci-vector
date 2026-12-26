"""Rebuild the browser COD row index from a local CC0 snapshot (pyarrow)."""

from __future__ import annotations

import gzip
import struct
import sys
from pathlib import Path

OUTPUT = Path(__file__).resolve().parents[1] / "docs" / "play" / "cod-ids.svz"


def encode(numbers: list[int]) -> bytes:
    if not numbers or len(set(numbers)) != len(numbers):
        raise ValueError("Expected unique COD numbers.")
    # Most adjacent rows are consecutive, but the file is not sorted.
    buf = bytearray()
    previous = 0
    for number in numbers:
        if not 1000000 <= number <= 9999999:
            raise ValueError("Invalid COD identifier.")
        buf.extend(struct.pack("<i", number - previous))
        previous = number
    return gzip.compress(bytes(buf), compresslevel=6, mtime=0)


if __name__ == "__main__":
    import pyarrow.parquet as pq

    table = pq.read_table(sys.argv[1], columns=["file"], use_threads=False)
    OUTPUT.write_bytes(encode(table.column("file").to_pylist()))
