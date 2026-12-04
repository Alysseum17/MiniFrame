from collections.abc import Sequence
from dataclasses import dataclass
from math import inf, nan
from random import Random
from types import NotImplementedType
from typing import Literal

import pytest
from strategies import logical_value
from test_window import reference

import miniframe as mf
from miniframe import CellValue, DType
from miniframe.column import Column
from miniframe.kernels import aggregate
from miniframe.ops import groupby, join, sort, window


@dataclass(slots=True)
class Comparisons:
    calls: int = 0


@dataclass(frozen=True, slots=True, eq=False)
class CountedKey:
    key: object
    work: Comparisons

    def __hash__(self) -> int:
        return hash(self.key)

    def __eq__(self, other: object) -> bool | NotImplementedType:
        self.work.calls += 1
        if not isinstance(other, CountedKey):
            return NotImplemented
        return self.key == other.key


def test_hash_join_key_comparison_growth(monkeypatch: pytest.MonkeyPatch) -> None:
    original = join._hash_key
    work = Comparisons()

    def counted(keys: Sequence[Column], row: int) -> CountedKey | None:
        key = original(keys, row)
        return None if key is None else CountedKey(key, work)

    monkeypatch.setattr(join, "_hash_key", counted)
    measurements = []
    for n in (1000, 2000):
        distinct = n // 2
        left = [i % distinct for i in range(n - 2)] + [None, -2]
        right = [*range(distinct), 0, distinct - 1, None, distinct]
        expected: list[tuple[int | None, int | None]] = []
        for i in range(n - 2):
            key = i % distinct
            expected.append((i, key))
            if key == 0:
                expected.append((i, distinct))
            elif key == distinct - 1:
                expected.append((i, distinct + 1))
        expected += [(n - 2, None), (n - 1, None), (None, distinct + 2), (None, distinct + 3)]

        left_keys = [Column.from_list(left, mf.Int64)]
        right_keys = [Column.from_list(right, mf.Int64)]
        work.calls = 0
        actual = join.hash_join_pairs(left_keys, right_keys, how="full")
        assert actual == expected
        print(f"hash join left={n} right={len(right)} pairs={len(actual)} comparisons={work.calls}")
        measurements.append((n + len(right), work.calls))

    assert all(0 < calls <= 4 * rows for rows, calls in measurements), measurements
    assert measurements[1][1] <= 3 * measurements[0][1], measurements


def test_group_partition_key_comparison_growth(monkeypatch: pytest.MonkeyPatch) -> None:
    original = groupby._distinct_key
    work = Comparisons()

    def counted(value: CellValue) -> CountedKey:
        return CountedKey(original(value), work)

    monkeypatch.setattr(groupby, "_distinct_key", counted)
    measurements = []
    for n in (1000, 2000):
        distinct = n // 2
        values = list(reversed(range(distinct))) * 2
        keys = [
            Column.from_list((None if value % 7 == 0 else value % 7 for value in values), mf.Int64),
            Column.from_list((value // 7 for value in values), mf.Int64),
        ]
        work.calls = 0
        partition = groupby.Partition.from_keys(keys, n)
        assert partition.group_ids == tuple(range(distinct)) * 2
        assert partition.groups == tuple((i, i + distinct) for i in range(distinct))
        assert partition.first_rows == tuple(range(distinct))
        print(f"partition rows={n} groups={distinct} component comparisons={work.calls}")
        measurements.append((n, work.calls))

    assert all(0 < calls <= 4 * rows for rows, calls in measurements), measurements
    assert measurements[1][1] <= 3 * measurements[0][1], measurements


def test_group_sum_update_growth(monkeypatch: pytest.MonkeyPatch) -> None:
    original = aggregate._IntegerTotal.update
    updates = 0

    def counted(state: aggregate._IntegerTotal, value: CellValue) -> None:
        nonlocal updates
        updates += 1
        original(state, value)

    monkeypatch.setattr(aggregate._IntegerTotal, "update", counted)
    for n in (1000, 2000):
        distinct = n // 2
        keys = list(reversed(range(distinct)))
        frame = mf.DataFrame({"k": keys * 2, "v": range(n)})
        updates = 0
        result = frame.group_by("k").agg((mf.col("v") - 1).sum().alias("total"))
        assert result.schema == {"k": mf.Int64, "total": mf.Int64}
        assert result.rows() == [(key, distinct + 2 * i - 2) for i, key in enumerate(keys)]
        print(f"group sum rows={n} groups={distinct} updates={updates}")
        assert updates == n


def test_sort_comparison_growth(monkeypatch: pytest.MonkeyPatch) -> None:
    compare = sort._compare_rows
    calls = 0

    def counted(keys: list[sort._SortKey], left: int, right: int) -> int:
        nonlocal calls
        calls += 1
        return compare(keys, left, right)

    monkeypatch.setattr(sort, "_compare_rows", counted)
    for size in (2048, 4096):
        values = list(range(size))
        Random(17).shuffle(values)
        calls = 0
        assert sort.argsort([Column(values, mf.Int64)]) == sorted(
            range(size), key=values.__getitem__
        )
        assert 0 < calls <= size * (size - 1).bit_length()
        print(f"sort rows={size} comparisons={calls}")


def extrema_input(pattern: str, size: int) -> list[CellValue]:
    if pattern == "increasing":
        values = [float(i) for i in range(size)]
    elif pattern == "decreasing":
        values = [float(size - i) for i in range(size)]
    elif pattern == "repeated":
        values = [-0.0 if i % 3 == 0 else 0.0 for i in range(size)]
    else:
        assert pattern == "alternating"
        values = [1.0 if i % 2 else -1.0 for i in range(size)]
    return [None if i % 11 == 0 else value for i, value in enumerate(values)]


@pytest.mark.parametrize("pattern", ["increasing", "decreasing", "repeated", "alternating"])
@pytest.mark.parametrize("op", ["min", "max"])
def test_rolling_extrema_comparison_growth(
    monkeypatch: pytest.MonkeyPatch, pattern: str, op: Literal["min", "max"]
) -> None:
    original = aggregate.Extreme.dominates
    comparisons = 0

    def counted(
        state: aggregate.Extreme, value: int | float | str, previous: int | float | str
    ) -> bool:
        nonlocal comparisons
        comparisons += 1
        return original(state, value, previous)

    monkeypatch.setattr(aggregate.Extreme, "dominates", counted)
    measurements = []
    for n in (384, 768):
        width = n // 4
        minimum = width // 2
        values = extrema_input(pattern, n)
        expected = [reference(values[max(0, i - width + 1) : i + 1], op, minimum) for i in range(n)]
        column = Column.from_list(values, mf.Float64)
        comparisons = 0
        result = window.rolling(column, op, width, minimum)
        assert len(result) == n
        assert result.dtype is mf.Float64
        assert list(map(logical_value, result.to_list())) == list(map(logical_value, expected))
        print(f"rolling {op} {pattern} rows={n} width={width} comparisons={comparisons}")
        measurements.append((n, comparisons))

    assert all(0 < calls <= 2 * rows for rows, calls in measurements), measurements
    assert measurements[1][1] <= 3 * measurements[0][1], measurements


@pytest.mark.parametrize("dtype", [mf.Int64, mf.Float64], ids=["int64", "float64"])
@pytest.mark.parametrize("op", ["sum", "mean"])
def test_rolling_total_update_growth(
    monkeypatch: pytest.MonkeyPatch, dtype: DType, op: Literal["sum", "mean"]
) -> None:
    additions = removals = 0
    int_update, int_remove = aggregate._IntegerTotal.update, aggregate._IntegerTotal.remove
    float_update = aggregate._FloatTotal.update

    def counted_int_update(state: aggregate._IntegerTotal, value: CellValue) -> None:
        nonlocal additions
        additions += value is not None
        int_update(state, value)

    def counted_int_remove(state: aggregate._IntegerTotal, value: CellValue) -> None:
        nonlocal removals
        removals += value is not None
        int_remove(state, value)

    def counted_float_update(
        state: aggregate._FloatTotal, value: CellValue, direction: int = 1
    ) -> None:
        nonlocal additions, removals
        if value is not None:
            additions += direction == 1
            removals += direction == -1
        float_update(state, value, direction)

    if dtype is mf.Int64:
        monkeypatch.setattr(aggregate._IntegerTotal, "update", counted_int_update)
        monkeypatch.setattr(aggregate._IntegerTotal, "remove", counted_int_remove)
    else:
        monkeypatch.setattr(aggregate._FloatTotal, "update", counted_float_update)

    for n in (384, 768):
        width = n // 4
        minimum = width // 2
        values: list[CellValue] = [None if i % 11 == 0 else i % 41 - 20 for i in range(n)]
        if dtype is mf.Float64:
            values = [value / 4 if isinstance(value, int) else value for value in values]
            values[width // 2] = inf
            values[width] = -inf
            values[5 * width // 2] = nan
        expected = [reference(values[max(0, i - width + 1) : i + 1], op, minimum) for i in range(n)]
        column = Column.from_list(values, dtype)
        additions = removals = 0
        result = window.rolling(column, op, width, minimum)
        assert len(result) == n
        assert result.dtype is (mf.Float64 if op == "mean" else dtype)
        assert list(map(logical_value, result.to_list())) == list(map(logical_value, expected))
        print(
            f"rolling {op} {dtype.value} rows={n} width={width} additions={additions} removals={removals}"
        )
        assert additions == sum(value is not None for value in values)
        assert removals == sum(value is not None for value in values[:-width]) > 0
