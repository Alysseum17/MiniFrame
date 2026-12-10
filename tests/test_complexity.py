from collections.abc import Sequence
from dataclasses import dataclass
from math import inf, nan
from random import Random
from types import NotImplementedType
from typing import Literal

import pytest
from strategies import logical_value, scalar_bits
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
    original = groupby.distinct_key
    work = Comparisons()

    def counted(value: CellValue) -> CountedKey:
        return CountedKey(original(value), work)

    monkeypatch.setattr(groupby, "distinct_key", counted)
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

    def counted(state: aggregate._IntegerTotal[int], value: int | None) -> None:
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
    precedes = sort._precedes
    calls = 0

    def counted(keys: list[sort._SortKey], first: int, second: int) -> bool:
        nonlocal calls
        calls += 1
        return precedes(keys, first, second)

    monkeypatch.setattr(sort, "_precedes", counted)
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

    def counted_int_update(state: aggregate._IntegerTotal[int], value: int | None) -> None:
        nonlocal additions
        additions += value is not None
        int_update(state, value)

    def counted_int_remove(state: aggregate._IntegerTotal[int], value: int | None) -> None:
        nonlocal removals
        removals += value is not None
        int_remove(state, value)

    def counted_float_update(
        state: aggregate._FloatTotal[float], value: float | None, direction: int = 1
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


@pytest.fixture
def distinct_key_comparisons(monkeypatch: pytest.MonkeyPatch) -> Comparisons:
    normalize = aggregate.distinct_key
    work = Comparisons()

    def counted(value: CellValue) -> CountedKey:
        return CountedKey(normalize(value), work)

    monkeypatch.setattr(aggregate, "distinct_key", counted)
    return work


def assert_distinct_comparison_growth(
    path: str, measurements: list[tuple[int, int]], *, key_width: int = 1
) -> None:
    (_, small), (_, large) = measurements
    if small:
        print(f"{path}: equality growth={large / small:.3f}")
    assert all(0 < calls <= 4 * rows * key_width for rows, calls in measurements), (
        f"{path}: normalized-key equality comparisons exceed the per-row bound: {measurements}"
    )
    assert large <= 3 * small, f"{path}: normalized-key equality growth exceeds 3x: {measurements}"


@pytest.mark.parametrize("path", ["indices", "frame", "subset", "series"])
def test_unique_normalized_key_growth(path: str, distinct_key_comparisons: Comparisons) -> None:
    work = distinct_key_comparisons
    measurements = []
    for n in (1_000, 2_000):
        values = list(reversed(range(n // 2)))
        data = {"key": values * 2}
        if path == "subset":
            data["row"] = list(range(n))
        frame = mf.DataFrame(data)
        expected = [(key, row) for row, key in enumerate(values)]
        work.calls = 0
        if path == "indices":
            actual = aggregate.distinct_indices((frame["key"].physical_column,), n)
            assert actual == list(range(n // 2))
        elif path == "series":
            assert frame["key"].unique().to_list() == values
        elif path == "subset":
            unique = frame.unique(["key"])
            assert unique.shape == (n // 2, 2)
            assert unique.schema == {"key": mf.Int64, "row": mf.Int64}
            assert unique.rows() == expected
        else:
            unique = frame.unique()
            assert unique.shape == (n // 2, 1)
            assert unique.schema == {"key": mf.Int64}
            assert unique.rows() == [(key,) for key in values]
        print(f"unique {path}: rows={n} distinct={n // 2} comparisons={work.calls}")
        measurements.append((n, work.calls))
    assert_distinct_comparison_growth(f"unique {path}", measurements)


def normalized_float_values(n: int) -> list[CellValue]:
    values = [float(i) for i in range(1, n // 2 - 2)]
    # Both zero signs and separate NaNs normalize to ties while the first row survives.
    return [None, float("nan"), -0.0, *values, None, float("nan"), 0.0, *values]


def test_composite_unique_normalization_growth(distinct_key_comparisons: Comparisons) -> None:
    work = distinct_key_comparisons
    measurements = []
    for n in (1_000, 2_000):
        half = n // 2
        numbers = normalized_float_values(n)
        text = ["β" if i % 2 == 0 else None for i in range(half)] * 2
        categories = ["δ"] * n
        # The second zero has a different category, while the repeated NaN remains a duplicate.
        categories[half + 2] = "é"
        schema = {"f": mf.Float64, "s": mf.String, "c": mf.Categorical, "row": mf.Int64}
        df = mf.DataFrame(
            {"f": numbers, "s": text, "c": categories, "row": range(n)}, schema=schema
        )
        keep = [*range(half), half + 2]
        expected = [(scalar_bits(numbers[i]), text[i], categories[i], i) for i in keep]
        work.calls = 0
        result = df.unique(["f", "s", "c"])
        assert result.shape == (len(keep), 4)
        assert list(result.schema.items()) == list(schema.items())
        assert [(scalar_bits(a), b, c, row) for a, b, c, row in result.rows()] == expected
        print(f"composite unique: rows={n} distinct={len(keep)} comparisons={work.calls}")
        measurements.append((n, work.calls))
    assert_distinct_comparison_growth("composite unique", measurements, key_width=3)


@pytest.mark.parametrize("path", ["series", "projection", "grouped"])
def test_distinct_count_normalized_key_growth(
    path: str, distinct_key_comparisons: Comparisons
) -> None:
    work = distinct_key_comparisons
    measurements = []
    for n in (1_000, 2_000):
        numbers = normalized_float_values(n)
        df = mf.DataFrame({"group": [0] * n, "v": numbers})
        expected = n // 2
        expr = mf.col("v").n_unique().alias("distinct")
        work.calls = 0
        if path == "series":
            assert df["v"].n_unique() == expected
        elif path == "projection":
            result = df.select(expr)
            assert result.schema == {"distinct": mf.Int64}
            assert result.rows() == [(expected,)] * n
        else:
            result = df.group_by("group").agg(expr)
            assert result.schema == {"group": mf.Int64, "distinct": mf.Int64}
            assert result.rows() == [(0, expected)]
        print(f"n_unique {path}: rows={n} distinct={expected} comparisons={work.calls}")
        measurements.append((n, work.calls))
    assert_distinct_comparison_growth(f"n_unique {path}", measurements)
