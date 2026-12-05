import json
import sys
import tracemalloc
from collections.abc import Callable, Iterator
from pathlib import Path
from random import Random
from time import perf_counter

import pytest
from helpers import integer

import miniframe as mf
from miniframe import column as storage
from miniframe.column import Column
from miniframe.dtype import CellValue
from miniframe.ops.join import hash_join_pairs, sort_merge_join_pairs

MILLION = 1_000_000


@pytest.fixture(autouse=True)
def production_mode(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(storage, "DEBUG_INVARIANTS", False)
    yield


def timed[T](operation: Callable[[], T]) -> tuple[T, float]:
    start = perf_counter()
    result = operation()
    return result, perf_counter() - start


def peak_bytes(operation: Callable[[], object]) -> int:
    tracemalloc.start()
    try:
        operation()
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


def report(scenario: str, **fields: object) -> None:
    print("BENCH " + json.dumps({"scenario": scenario, **fields}), flush=True)


def nullable_ints(rng: Random, n: int, high: int, null_share: float) -> list[int | None]:
    return [None if rng.random() < null_share else rng.randrange(high) for _ in range(n)]


@pytest.mark.parametrize("null_share", [0.0, 0.3], ids=["no-nulls", "30%-nulls"])
@pytest.mark.parametrize("key_count", [1, 3])
@pytest.mark.parametrize("n", [1_000, 10_000, 100_000, 500_000, MILLION])
def test_sort(n: int, key_count: int, null_share: float) -> None:
    rng = Random(n + key_count)
    highs = [n, 1_000, 100][:key_count][::-1] if key_count > 1 else [n]
    keys = {f"k{i}": nullable_ints(rng, n, high, null_share) for i, high in enumerate(highs)}
    df = mf.DataFrame({**keys, "id": range(n)})
    result, seconds = timed(lambda: df.sort(list(keys)))
    columns = list(keys.values())
    expected = sorted(range(n), key=lambda i: tuple((c[i] is not None, c[i] or 0) for c in columns))
    assert result["id"].to_list() == expected
    report("sort", n=n, keys=key_count, null_share=null_share, seconds=seconds)


def expected_pairs(right: Column) -> list[tuple[int, int]]:
    position = {integer(right.get(j)): j for j in range(len(right))}
    return [(i, position[i]) for i in range(len(right)) if i in position]


def join_keys(n: int, selectivity: float) -> tuple[Column, Column]:
    rng = Random(n)
    matched = int(n * selectivity)
    right = list(range(matched)) + list(range(n, 2 * n - matched))
    rng.shuffle(right)
    return Column(range(n), mf.Int64), Column(right, mf.Int64)


@pytest.mark.parametrize("selectivity", [0.01, 0.5, 1.0])
@pytest.mark.parametrize("algorithm", ["hash", "sort-merge"])
@pytest.mark.parametrize("n", [100_000, MILLION])
def test_join_selectivity(n: int, algorithm: str, selectivity: float) -> None:
    left, right = join_keys(n, selectivity)
    pairs = hash_join_pairs if algorithm == "hash" else sort_merge_join_pairs
    peak = peak_bytes(lambda: pairs([left], [right], how="inner"))
    result, seconds = timed(lambda: pairs([left], [right], how="inner"))
    assert len(result) == int(n * selectivity)
    assert result == expected_pairs(right)
    report(
        "join",
        n=n,
        algorithm=algorithm,
        selectivity=selectivity,
        pairs=len(result),
        seconds=seconds,
        peak_bytes=peak,
    )


@pytest.mark.parametrize("algorithm", ["hash", "sort-merge"])
@pytest.mark.parametrize("n", [500, 1_000])
def test_join_all_keys_equal(n: int, algorithm: str) -> None:
    keys = Column([0] * n, mf.Int64)
    pairs = hash_join_pairs if algorithm == "hash" else sort_merge_join_pairs
    peak = peak_bytes(lambda: pairs([keys], [keys], how="inner"))
    result, seconds = timed(lambda: pairs([keys], [keys], how="inner"))
    assert result == [(i, j) for i in range(n) for j in range(n)]
    report(
        "join-skew", n=n, algorithm=algorithm, pairs=len(result), seconds=seconds, peak_bytes=peak
    )


def test_join_end_to_end() -> None:
    left, right = join_keys(MILLION, 0.5)
    lf = mf.DataFrame({"k": left.to_list(), "a": range(MILLION)})
    rf = mf.DataFrame({"k": right.to_list(), "b": range(MILLION)})
    peak = peak_bytes(lambda: lf.join(rf, on="k"))
    result, seconds = timed(lambda: lf.join(rf, on="k"))
    assert result.schema == {"k": mf.Int64, "a": mf.Int64, "b": mf.Int64}
    assert result.rows() == [(i, i, j) for i, j in expected_pairs(right)]
    report("join-frame", n=MILLION, selectivity=0.5, seconds=seconds, peak_bytes=peak)


AGGREGATES = {
    "one": [mf.col("v").sum()],
    "five": [
        mf.col("v").sum(),
        mf.col("v").mean().alias("mean"),
        mf.col("v").min().alias("min"),
        mf.col("v").max().alias("max"),
        mf.col("v").count().alias("count"),
    ],
}


@pytest.mark.parametrize("aggregates", list(AGGREGATES))
@pytest.mark.parametrize("groups", [10, 1_000, 100_000])
def test_group_by(groups: int, aggregates: str) -> None:
    rng = Random(groups)
    keys = [rng.randrange(groups) for _ in range(MILLION)]
    values = [rng.randrange(-1_000, 1_001) for _ in range(MILLION)]
    df = mf.DataFrame({"g": keys, "v": values})
    exprs = AGGREGATES[aggregates]
    peak = peak_bytes(lambda: df.group_by("g").agg(*exprs))
    result, seconds = timed(lambda: df.group_by("g").agg(*exprs))
    members: dict[int, list[int]] = {}
    for key, value in zip(keys, values, strict=True):
        members.setdefault(key, []).append(value)
    expected: list[tuple[CellValue, ...]] = [
        (key, sum(group))
        if aggregates == "one"
        else (key, sum(group), sum(group) / len(group), min(group), max(group), len(group))
        for key, group in members.items()
    ]
    assert result.rows() == expected
    report(
        "group-by",
        n=MILLION,
        groups=groups,
        aggregates=len(exprs),
        seconds=seconds,
        peak_bytes=peak,
    )


@pytest.mark.parametrize("operation", ["min", "sum"])
@pytest.mark.parametrize("window", [10, 1_000])
def test_rolling_against_naive_scan(window: int, operation: str) -> None:
    rng = Random(window)
    values = [rng.randrange(-1_000, 1_001) for _ in range(MILLION)]
    df = mf.DataFrame({"v": values})
    expr = getattr(mf.col("v"), f"rolling_{operation}")(window, 1)
    result, seconds = timed(lambda: df.select(expr)["v"].to_list())
    reduce = min if operation == "min" else sum
    naive, naive_seconds = timed(
        lambda: [reduce(values[max(0, i - window + 1) : i + 1]) for i in range(MILLION)]
    )
    assert result == naive
    report(
        "rolling",
        n=MILLION,
        window=window,
        operation=operation,
        seconds=seconds,
        naive_seconds=naive_seconds,
    )


@pytest.mark.parametrize("selectivity", [0.01, 0.5, 0.99])
def test_filter(selectivity: float) -> None:
    rng = Random(7)
    u = [rng.random() for _ in range(MILLION)]
    df = mf.DataFrame({"u": u, "id": range(MILLION)})
    result, seconds = timed(lambda: df.filter(mf.col("u") < selectivity))
    assert result["id"].to_list() == [i for i, x in enumerate(u) if x < selectivity]
    report("filter", n=MILLION, selectivity=selectivity, rows=result.height, seconds=seconds)


def test_arithmetic() -> None:
    rng = Random(11)
    a = [rng.randrange(-(10**9), 10**9) for _ in range(MILLION)]
    b = [None if i % 10 == 0 else rng.random() for i in range(MILLION)]
    df = mf.DataFrame({"a": a, "b": b})
    result, seconds = timed(lambda: df.select((mf.col("a") * 2 + mf.col("b")).alias("x")))
    expected = [None if y is None else x * 2 + y for x, y in zip(a, b, strict=True)]
    assert result["x"].to_list() == expected
    report("arithmetic", n=MILLION, seconds=seconds)


def file_frame() -> mf.DataFrame:
    rng = Random(3)
    return mf.DataFrame(
        {
            "i": [None if i % 7 == 0 else rng.randrange(-(10**12), 10**12) for i in range(MILLION)],
            "f": [rng.uniform(-1e6, 1e6) for _ in range(MILLION)],
            "s": [f"row-{rng.randrange(10**6)}" for _ in range(MILLION)],
        }
    )


@pytest.mark.parametrize("fmt", ["mf1", "csv"])
def test_file_round_trip(tmp_path: Path, fmt: str) -> None:
    df = file_frame()
    path = tmp_path / f"frame.{fmt}"
    write: Callable[[], None]
    read: Callable[[], mf.DataFrame]
    if fmt == "mf1":
        write, read = lambda: mf.write_mf(df, path), lambda: mf.read_mf(path)
    else:
        write, read = lambda: mf.write_csv(df, path), lambda: mf.read_csv(path)
    write_peak = peak_bytes(write)
    _, write_seconds = timed(write)
    read_peak = peak_bytes(read)
    restored, read_seconds = timed(read)
    assert restored.equals(df)
    report(
        "file",
        n=MILLION,
        format=fmt,
        bytes=path.stat().st_size,
        write_seconds=write_seconds,
        write_peak_bytes=write_peak,
        read_seconds=read_seconds,
        read_peak_bytes=read_peak,
    )


def list_bytes(values: list[CellValue]) -> int:
    distinct = {id(value): value for value in values}
    return sys.getsizeof(values) + sum(sys.getsizeof(value) for value in distinct.values())


@pytest.mark.parametrize("dtype", ["Int64", "String"])
def test_column_memory(dtype: str) -> None:
    rng = Random(5)
    values: list[CellValue]
    if dtype == "Int64":
        values = [rng.randrange(10**6, 10**12) for _ in range(MILLION)]
        column = Column(values, mf.Int64)
        buffers = sys.getsizeof(column.int64_storage())
    else:
        values = [f"value-{rng.randrange(10**9)}" for _ in range(MILLION)]
        column = Column(values, mf.String)
        text = column.string_storage()
        buffers = sys.getsizeof(text.offsets) + sys.getsizeof(text.data)
    buffers += len(column.validity.to_bytes())
    assert column.to_list() == values
    python = list_bytes(values)
    report(
        "column-memory",
        n=MILLION,
        dtype=dtype,
        column_bytes_per_value=buffers / MILLION,
        list_bytes_per_value=python / MILLION,
        ratio=python / buffers,
    )
