"""Opt-in timing gate for CSV reading, including native list and string operations."""

import json
import sys
from pathlib import Path
from time import perf_counter

import pytest

import miniframe as mf
from miniframe import column

SIZES = (40_000, 160_000)
CSV_ROWS = '1,"x"\n2,\n3,""\n4,y\n'
EXPECTED_ROWS = [(1, "x"), (2, None), (3, ""), (4, "y")]
SCHEMA = {"value": mf.Int64, "label": mf.String}


def test_read_csv_runtime_growth(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(column, "DEBUG_INVARIANTS", False)
    files = {n: tmp_path / f"{n}.csv" for n in SIZES}
    expected = {n: EXPECTED_ROWS * (n // len(EXPECTED_ROWS)) for n in SIZES}
    samples: dict[int, list[float]] = {n: [] for n in SIZES}
    for n, path in files.items():
        path.write_bytes(b"value,label\n" + CSV_ROWS.encode("ascii") * (n // len(EXPECTED_ROWS)))

    # Warm the filesystem cache before each sample and alternate which size runs first.
    for order in (SIZES, SIZES[::-1], SIZES):
        for n in order:
            path = files[n]
            path.read_bytes()
            start = perf_counter()
            result = mf.read_csv(path, schema=SCHEMA)
            samples[n].append(perf_counter() - start)
            assert result.shape == (n, 2)
            assert list(result.schema.items()) == list(SCHEMA.items())
            assert result.rows() == expected[n]
            del result
            print(
                f"read_csv rows={n} sample={len(samples[n])} seconds={samples[n][-1]:.6f}",
                flush=True,
            )

    small, large = SIZES
    ratio = min(samples[large]) / min(samples[small])
    print(
        json.dumps(
            {
                "bytes": {n: path.stat().st_size for n, path in files.items()},
                "seconds": samples,
                "best_of_three_ratio": ratio,
                "trace_active": sys.gettrace() is not None,
                "monitoring_tools": [sys.monitoring.get_tool(i) for i in range(6)],
            }
        ),
        flush=True,
    )
    assert ratio < 8, f"CSV read growth {ratio:.3f} >= 8 for fourfold input: {samples}"
