"""Whole-operation costs with independent functional checks outside the counted interval."""

import sys
from contextlib import ExitStack
from functools import partial
from pathlib import Path
from random import Random
from types import CodeType

import pytest
from helpers import frame_snapshot
from instruction_monitor import _claim_tool, measure_instructions
from strategies import scalar_bits
from test_window import reference

import miniframe as mf
from miniframe import CellValue, DType
from miniframe.column import Column
from miniframe.ops.groupby import Partition
from miniframe.ops.join import hash_join_pairs
from miniframe.ops.window import RollingOp

SIZES = (1_000, 2_000)


def monitoring_tools() -> tuple[tuple[str | None, int], ...]:
    monitoring = sys.monitoring
    return tuple((monitoring.get_tool(i), monitoring.get_events(i)) for i in range(6))


def test_instruction_monitor_counts_nested_package_calls() -> None:
    short = Column(range(32), mf.Int64)
    long = Column(range(64), mf.Int64)
    before = monitoring_tools()
    small, first = measure_instructions(short.to_list)
    large, second = measure_instructions(long.to_list)

    def through_caller() -> list[CellValue]:
        outside = [i * i for i in range(512)]
        return long.to_list() if outside else []

    assert small == list(range(32))
    assert large == list(range(64))
    # to_list executes its comprehension and calls Column.get for every row.
    assert 32 < first < second
    assert measure_instructions(through_caller) == (large, second)
    assert measure_instructions(short.to_list) == (small, first)
    assert monitoring_tools() == before


@pytest.mark.parametrize("exception", [LookupError, AssertionError])
def test_instruction_monitor_frees_slot_when_operation_raises(
    exception: type[Exception],
) -> None:
    error = exception("measured operation failed")

    def fail() -> None:
        Column(range(8), mf.Int64)
        raise error

    before = monitoring_tools()
    with pytest.raises(exception) as caught:
        measure_instructions(fail)
    assert caught.value is error
    assert monitoring_tools() == before
    assert measure_instructions(lambda: Column(range(8), mf.Int64))[1] > 0
    assert monitoring_tools() == before


def test_instruction_monitor_leaves_other_tool_active() -> None:
    monitoring = sys.monitoring
    peer = _claim_tool("miniframe-monitor-peer")
    calls = 0

    def called(code: CodeType, offset: int) -> None:
        nonlocal calls
        calls += 1

    try:
        event = monitoring.events.PY_START
        monitoring.register_callback(peer, event, called)
        monitoring.set_events(peer, event)
        before = monitoring_tools()
        column = Column(range(8), mf.Int64)
        prior = calls
        assert measure_instructions(column.to_list)[0] == list(range(8))
        assert calls > prior
        assert monitoring_tools() == before
        prior = calls
        column.to_list()
        assert calls > prior
    finally:
        monitoring.free_tool_id(peer)


def test_instruction_monitor_reports_tool_exhaustion() -> None:
    monitoring = sys.monitoring
    before = monitoring_tools()
    with ExitStack() as stack:
        for slot, (name, _) in enumerate(before):
            if name is None:
                monitoring.use_tool_id(slot, "miniframe-monitor-occupied")
                stack.callback(monitoring.free_tool_id, slot)
        occupied = monitoring_tools()
        with pytest.raises(
            RuntimeError, match="^no free sys.monitoring tool ID for instruction measurement$"
        ):
            measure_instructions(lambda: pytest.fail("operation started without a monitoring slot"))
        assert monitoring_tools() == occupied
    assert monitoring_tools() == before


def assert_growth(name: str, counts: list[int], bound: float = 2.6) -> None:
    small, large = counts
    assert 0 < small < large, counts
    ratio = large / small
    print(f"{name}: instruction growth={ratio:.3f} bound={bound}")
    assert ratio < bound, f"{name}: instructions {small} -> {large}, growth {ratio:.3f} >= {bound}"


@pytest.mark.parametrize("operation", ["pairs", "frame"])
def test_hash_join_instruction_growth(operation: str) -> None:
    counts = []
    for n in SIZES:
        keys = list(range(n // 2 - 2))
        distinct = len(keys)
        left = [*keys, *keys, None, -1, None, -2]
        right = [*keys, *keys, None, distinct, None, distinct + 1]
        expected: list[tuple[int | None, int | None]] = [
            (row, match) for row, key in enumerate(keys * 2) for match in (key, key + distinct)
        ]
        expected.extend((row, None) for row in range(n - 4, n))
        expected.extend((None, row) for row in range(n - 4, n))
        if operation == "pairs":
            left_key, right_key = Column(left, mf.Int64), Column(right, mf.Int64)
            pairs, count = measure_instructions(
                partial(hash_join_pairs, [left_key], [right_key], how="full")
            )
            assert pairs == expected
        else:
            schema = {"key": mf.Int64, "left_row": mf.Int64, "right_row": mf.Int64}
            lf = mf.DataFrame(
                {"key": left, "left_row": range(n)},
                schema={k: schema[k] for k in ("key", "left_row")},
            )
            rf = mf.DataFrame(
                {"key": right, "right_row": range(n)},
                schema={k: schema[k] for k in ("key", "right_row")},
            )
            rows: list[tuple[int | None, int | None, int | None]] = [
                (left[i], i, j) for i, j in expected if i is not None
            ]
            rows.extend((right[j], None, j) for i, j in expected if i is None and j is not None)
            before = frame_snapshot(lf), frame_snapshot(rf)
            result, count = measure_instructions(partial(lf.join, rf, on="key", how="full"))
            assert list(result.schema.items()) == list(schema.items())
            assert result.shape == (len(expected), len(schema))
            assert result.rows() == rows
            assert (frame_snapshot(lf), frame_snapshot(rf)) == before
        print(
            f"hash join {operation}: left={n} right={n} pairs={len(expected)} instructions={count}"
        )
        counts.append(count)
    assert_growth(f"hash join {operation}", counts)


@pytest.mark.parametrize("operation", ["partition", "aggregation"])
def test_group_instruction_growth(operation: str) -> None:
    counts = []
    for n in SIZES:
        distinct = n // 10
        ids = list(reversed(range(distinct)))
        region = [None if key % 7 == 0 else key % 7 for key in ids]
        key = [value // 7 for value in ids]
        groups = tuple(tuple(range(group, n, distinct)) for group in range(distinct))
        if operation == "partition":
            keys = [Column(region * 10, mf.Int64), Column(key * 10, mf.Int64)]
            partition, count = measure_instructions(partial(Partition.from_keys, keys, n))
            assert partition.groups == groups
            assert partition.group_ids == tuple(range(distinct)) * 10
            assert partition.first_rows == tuple(range(distinct))
        else:
            values = [None if i % 11 == 0 else i % 61 - 30 for i in range(n)]
            df = mf.DataFrame({"region": region * 10, "key": key * 10, "v": values})
            expected = [
                (a, b, sum(value + 1 for i in rows if (value := values[i]) is not None))
                for a, b, rows in zip(region, key, groups, strict=True)
            ]
            before = frame_snapshot(df)
            total = (mf.col("v") + 1).sum().alias("total")

            def aggregate(frame: mf.DataFrame = df, expr: mf.Expr = total) -> mf.DataFrame:
                return frame.group_by("region", "key").agg(expr)

            actual, count = measure_instructions(aggregate)
            assert list(actual.schema.items()) == [
                ("region", mf.Int64),
                ("key", mf.Int64),
                ("total", mf.Int64),
            ]
            assert actual.shape == (distinct, 3)
            assert actual.rows() == expected
            assert frame_snapshot(df) == before
        print(f"{operation}: rows={n} groups={distinct} instructions={count}")
        counts.append(count)
    assert_growth(operation, counts)


@pytest.mark.parametrize("context", ["agg", "over"])
def test_contextual_group_instruction_growth(context: str) -> None:
    """Contextual operands gather only the rows of their own group, in agg and in over."""
    counts = []
    for n in SIZES:
        distinct = n // 2
        keys = [i % distinct for i in range(n)]
        values = [None if i % 7 == 0 else i % 13 - 6 for i in range(n)]
        prefixes: list[int | None] = []
        totals: dict[int, int] = {}
        for key, value in zip(keys, values, strict=True):
            if value is None:
                prefixes.append(None)
            else:
                totals[key] = totals.get(key, 0) + value
                prefixes.append(totals[key])
        df = mf.DataFrame({"k": keys, "v": values})
        before = frame_snapshot(df)
        if context == "agg":
            peaks: dict[int, int | None] = dict.fromkeys(range(distinct))
            for key, prefix in zip(keys, prefixes, strict=True):
                peak = peaks[key]
                if prefix is not None and (peak is None or prefix > peak):
                    peaks[key] = prefix
            expr = mf.col("v").cum_sum().max().alias("m")
            actual, count = measure_instructions(partial(df.group_by("k").agg, expr))
            assert actual.rows() == list(peaks.items())
        else:
            expr = mf.col("v").cum_sum().over("k").alias("c")
            actual, count = measure_instructions(partial(df.select, expr))
            assert actual["c"].to_list() == prefixes
        assert frame_snapshot(df) == before
        print(f"contextual {context}: rows={n} groups={distinct} instructions={count}")
        counts.append(count)
    assert_growth(f"contextual {context}", counts)


@pytest.mark.parametrize(
    ("op", "dtype"),
    [
        pytest.param("sum", mf.Int64, id="sum-int"),
        pytest.param("mean", mf.Float64, id="mean-float"),
        pytest.param("min", mf.Float64, id="min-float"),
        pytest.param("max", mf.Int64, id="max-int"),
    ],
)
def test_rolling_instruction_growth(op: RollingOp, dtype: DType) -> None:
    counts = []
    for n in SIZES:
        width = n // 4
        minimum = width // 2
        values: list[CellValue] = [None if i % 11 == 0 else i % 17 - 8 for i in range(n)]
        if dtype is mf.Float64:
            values = [v / 4 if isinstance(v, int) else v for v in values]
        expected = [reference(values[max(0, i - width + 1) : i + 1], op, minimum) for i in range(n)]
        df = mf.DataFrame({"v": values}, schema={"v": dtype})
        expr: mf.Expr = getattr(mf.col("v"), f"rolling_{op}")(width, minimum)
        before = frame_snapshot(df)
        result, count = measure_instructions(partial(df.select, expr))
        assert result.schema == {"v": mf.Float64 if op == "mean" else dtype}
        assert result.shape == (n, 1)
        assert list(map(scalar_bits, result["v"].to_list())) == list(map(scalar_bits, expected))
        assert frame_snapshot(df) == before
        print(f"rolling {op}: rows={n} width={width} min_periods={minimum} instructions={count}")
        counts.append(count)
    assert_growth(f"rolling {op}", counts)


def test_sort_instruction_growth() -> None:
    counts = []
    for n in SIZES:
        values = [None if i % 13 == 0 else i // 4 for i in range(n)]
        Random(17).shuffle(values)
        df = mf.DataFrame({"v": values, "row": range(n)})
        order = sorted(range(n), key=lambda i: (values[i] is not None, values[i] or 0))
        expected = [(values[i], i) for i in order]
        before = frame_snapshot(df)
        result, count = measure_instructions(partial(df.sort, "v"))
        assert list(result.schema.items()) == list(df.schema.items())
        assert result.shape == df.shape
        assert result.rows() == expected
        assert frame_snapshot(df) == before
        print(f"sort: rows={n} instructions={count}")
        counts.append(count)
    # Doubling n log2(n) here costs about 2.20x. Allow for merges of unequal runs.
    assert_growth("sort", counts, bound=2.7)


def test_unique_instruction_growth() -> None:
    counts = []
    for n in SIZES:
        keys = list(reversed(range(n // 2)))
        df = mf.DataFrame({"v": keys * 2})
        before = frame_snapshot(df)
        result, count = measure_instructions(df.unique)
        assert result.shape == (len(keys), 1)
        assert result.schema == {"v": mf.Int64}
        assert result["v"].to_list() == keys
        assert frame_snapshot(df) == before
        print(f"unique: rows={n} distinct={len(keys)} instructions={count}")
        counts.append(count)
    assert_growth("unique Python work", counts)


def test_read_csv_instruction_growth(tmp_path: Path) -> None:
    counts = []
    for n in SIZES:
        path = tmp_path / f"{n}.csv"
        path.write_text("k,v\n" + '000,"x,y"\n001,\n' * (n // 2), encoding="utf-8")
        schema = {"k": mf.Int64, "v": mf.String}
        expected = [(0, "x,y"), (1, None)] * (n // 2)
        result, count = measure_instructions(partial(mf.read_csv, path, schema=schema))
        assert result.shape == (n, 2)
        assert list(result.schema.items()) == list(schema.items())
        assert result.rows() == expected
        print(f"read_csv: rows={n} bytes={path.stat().st_size} instructions={count}")
        counts.append(count)
    assert_growth("read_csv Python work", counts)
