"""Opt-in timing gate for native buffer growth when columns are built from Python values."""

import json
from time import perf_counter

import pytest

import miniframe as mf
from miniframe import CellValue, DType, column

CASES = {
    "boolean": (mf.Boolean, (2_000_000, 8_000_000)),
    "string": (mf.String, (40_000, 160_000)),
}


def values(case: str, n: int) -> list[CellValue]:
    if case == "boolean":
        return [None if i % 5 == 0 else i % 3 == 0 for i in range(n)]
    return [None if i % 5 == 0 else "abcdefgh"[: i % 9] for i in range(n)]


@pytest.mark.parametrize("case", list(CASES))
def test_column_construction_runtime_growth(case: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(column, "DEBUG_INVARIANTS", False)
    dtype: DType = CASES[case][0]
    sizes = CASES[case][1]
    inputs = {n: values(case, n) for n in sizes}
    samples: dict[int, list[float]] = {n: [] for n in sizes}
    for order in (sizes, sizes[::-1], sizes):
        for n in order:
            start = perf_counter()
            series = mf.Series("x", inputs[n], dtype)
            samples[n].append(perf_counter() - start)
            assert series.dtype is dtype
            assert series.to_list() == inputs[n]
            del series
            print(
                f"{case} rows={n} sample={len(samples[n])} seconds={samples[n][-1]:.6f}", flush=True
            )
    small, large = sizes
    ratio = min(samples[large]) / min(samples[small])
    print(json.dumps({"case": case, "seconds": samples, "best_of_three_ratio": ratio}), flush=True)
    assert ratio < 8, f"{case} construction growth {ratio:.3f} >= 8 for fourfold input: {samples}"
