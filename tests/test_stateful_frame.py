import operator
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from math import isnan
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from helpers import assert_frame_consistent
from hypothesis import settings
from hypothesis import strategies as st
from hypothesis.stateful import RuleBasedStateMachine, initialize, invariant, precondition, rule
from strategies import (
    Row,
    expression_value,
    frame_inputs,
    frame_snapshot,
    logical_value,
    make_frame,
    values,
)
from test_join import MODES, nested_pairs
from test_reduction_contract import model as reduction_model
from test_reduction_contract import output_dtype

import miniframe as mf
from miniframe import CellValue, DType, Expr, col, lit
from miniframe.dtype import INT64_MAX, INT64_MIN
from miniframe.ops.join import JoinMode

type FrameInputs = tuple[int, dict[str, DType], dict[str, list[CellValue]]]
MAX_HEIGHT = 36
MAX_WIDTH = 8


def key(value: CellValue) -> tuple[int] | tuple[int, CellValue]:
    if value is None:
        return (0,)
    if type(value) is float and isnan(value):
        return (2,)
    return (1, value)


@dataclass(frozen=True, eq=False)
class RowExpression:
    expr: Expr
    dtype: DType
    read: Callable[[Row], CellValue]


def compare_column(name: str, value: CellValue, op: str) -> RowExpression:
    compare = {"eq": operator.eq, "lt": operator.lt, "ge": operator.ge}[op]

    def read(row: Row) -> CellValue:
        item = row[name]
        return None if item is None or value is None else compare(item, value)

    build = {"eq": Expr.__eq__, "lt": Expr.__lt__, "ge": Expr.__ge__}[op]
    return RowExpression(build(col(name), value), mf.Boolean, read)


def add_to_column(name: str, offset: int | float, dtype: DType) -> RowExpression:
    def read(row: Row) -> CellValue:
        value = row[name]
        if value is None:
            return None
        assert isinstance(value, (int, float))
        return value + offset

    return RowExpression(col(name) + offset, dtype, read)


def combine(left: RowExpression, right: RowExpression, conjunction: bool) -> RowExpression:
    decided = not conjunction

    def read(row: Row) -> CellValue:
        a, b = left.read(row), right.read(row)
        if a is decided or b is decided:
            return decided
        if a is None or b is None:
            return None
        return conjunction

    expr = left.expr & right.expr if conjunction else left.expr | right.expr
    return RowExpression(expr, mf.Boolean, read)


class FrameMachine(RuleBasedStateMachine):
    @initialize(data=st.data(), mode=st.integers(0, 7))
    def start(self, data: st.DataObject, mode: int) -> None:
        self.load(data.draw(frame_inputs(min_height=int(mode != 0), min_width=int(mode != 1))))

    def load(self, inputs: FrameInputs) -> None:
        height, self.schema, data = inputs
        self.frame = make_frame(height, self.schema, data)
        self.rows = [{name: data[name][i] for name in self.schema} for i in range(height)]
        self.previous: tuple[mf.DataFrame, tuple] | None = None
        self.directory = TemporaryDirectory()
        self.counter = 0

    def name(self) -> str:
        self.counter += 1
        return f"new{self.counter}"

    def choose(self, data: st.DataObject) -> str:
        return data.draw(st.sampled_from(list(self.schema)))

    def keys(self, data: st.DataObject, maximum: int = 3) -> list[str]:
        count = data.draw(st.integers(1, min(maximum, len(self.schema))))
        return list(data.draw(st.permutations(list(self.schema))))[:count]

    def clause(self, data: st.DataObject) -> RowExpression:
        name = self.choose(data)
        source = col(name)
        options = ["null", "valid", "compare"]
        flags = [n for n, dtype in self.schema.items() if dtype is mf.Boolean]
        if flags:
            options.append("flag")
        choice = data.draw(st.sampled_from(options))
        if choice == "flag":
            name = data.draw(st.sampled_from(flags))
            return RowExpression(col(name), mf.Boolean, operator.itemgetter(name))
        if choice == "null":
            return RowExpression(source.is_null(), mf.Boolean, lambda row: row[name] is None)
        if choice == "valid":
            return RowExpression(
                source.is_not_null(), mf.Boolean, lambda row: row[name] is not None
            )
        scalar = st.none() | expression_value(self.schema[name])
        if self.rows:
            scalar |= st.sampled_from([row[name] for row in self.rows])
        return compare_column(
            name, data.draw(scalar), data.draw(st.sampled_from(("eq", "lt", "ge")))
        )

    @precondition(lambda self: bool(self.schema))
    @rule(data=st.data(), mode=st.integers(0, 7))
    def filter(self, data: st.DataObject, mode: int) -> None:
        predicate = self.clause(data)
        if mode == 0:
            predicate = RowExpression(lit(False), mf.Boolean, lambda _: False)
        elif mode >= 3:
            predicate = combine(predicate, self.clause(data), conjunction=mode == 3)
        self.filter_rows(predicate)

    def filter_rows(self, predicate: RowExpression) -> None:
        self.frame = self.frame.filter(predicate.expr)
        self.rows = [row for row in self.rows if predicate.read(row) is True]

    @rule(data=st.data(), empty=st.integers(0, 7))
    def select(self, data: st.DataObject, empty: int) -> None:
        names = self.keys(data, len(self.schema)) if self.schema and empty else []
        self.project(names)

    def project(self, names: list[str]) -> None:
        self.frame = self.frame.select(*names)
        self.schema = {n: self.schema[n] for n in names}
        self.rows = [{n: r[n] for n in names} for r in self.rows]

    def expression(self, data: st.DataObject) -> RowExpression:
        if not self.schema or data.draw(st.integers(0, 5)) == 0:
            dtype = data.draw(st.sampled_from(tuple(DType)))
            value = data.draw(st.none() | expression_value(dtype))
            return RowExpression(lit(value).cast(dtype), dtype, lambda _: value)
        name = self.choose(data)
        dtype = self.schema[name]
        options = ["column", "predicate", "fill"]
        if dtype.is_numeric:
            options.append("arithmetic")
        choice = data.draw(st.sampled_from(options))
        if choice == "predicate":
            return self.clause(data)
        if choice == "fill":
            value = data.draw(st.none() | expression_value(dtype))
            return RowExpression(
                col(name).fill_null(value),
                dtype,
                lambda row: value if row[name] is None else row[name],
            )
        if choice == "arithmetic":
            step = data.draw(st.integers(-4, 4))
            if dtype is mf.Float64 or data.draw(st.booleans()):
                return add_to_column(name, float(step), mf.Float64)
            valid = [row[name] for row in self.rows]
            if any(type(v) is int and not INT64_MIN <= v + step <= INT64_MAX for v in valid):
                step = 0
            return add_to_column(name, step, mf.Int64)
        return RowExpression(col(name), dtype, operator.itemgetter(name))

    @rule(data=st.data(), count=st.integers(1, 2))
    def with_columns(self, data: st.DataObject, count: int) -> None:
        available = list(self.schema)
        capacity = MAX_WIDTH - len(available)
        replacements: dict[str, RowExpression] = {}
        for _ in range(count):
            if capacity and (not available or data.draw(st.booleans())):
                name = self.name()
                capacity -= 1
            else:
                name = data.draw(st.sampled_from(available))
                available.remove(name)
            replacements[name] = self.expression(data)
        self.assign(replacements)

    def assign(self, replacements: dict[str, RowExpression]) -> None:
        self.frame = self.frame.with_columns(
            *(item.expr.alias(name) for name, item in replacements.items())
        )
        self.rows = [
            row | {name: item.read(row) for name, item in replacements.items()} for row in self.rows
        ]
        self.schema |= {name: item.dtype for name, item in replacements.items()}

    @precondition(lambda self: bool(self.schema))
    @rule(data=st.data())
    def sort(self, data: st.DataObject) -> None:
        names = self.keys(data)
        flags = st.booleans() | st.lists(st.booleans(), min_size=len(names), max_size=len(names))
        self.sort_by(names, data.draw(flags), data.draw(flags))

    def sort_by(
        self, names: list[str], descending: bool | list[bool], nulls_last: bool | list[bool]
    ) -> None:
        self.frame = self.frame.sort(names, descending=descending, nulls_last=nulls_last)
        directions = [descending] * len(names) if isinstance(descending, bool) else descending
        placements = [nulls_last] * len(names) if isinstance(nulls_last, bool) else nulls_last
        for name, reverse, last in reversed(list(zip(names, directions, placements, strict=True))):
            missing = [row for row in self.rows if row[name] is None]

            def known_key(row: Row, name: str = name) -> tuple[int] | tuple[int, CellValue]:
                return key(row[name])

            present = sorted(
                (row for row in self.rows if row[name] is not None), key=known_key, reverse=reverse
            )
            self.rows = present + missing if last else missing + present

    @precondition(lambda self: len(self.schema) > 1)
    @rule(data=st.data())
    def drop(self, data: st.DataObject) -> None:
        n = self.choose(data)
        self.frame = self.frame.drop(n)
        self.schema = {k: t for k, t in self.schema.items() if k != n}
        self.rows = [{k: r[k] for k in self.schema} for r in self.rows]

    @precondition(lambda self: bool(self.schema))
    @rule(data=st.data())
    def rename(self, data: st.DataObject) -> None:
        old, new = self.choose(data), self.name()
        self.frame = self.frame.rename({old: new})
        self.schema = {new if n == old else n: t for n, t in self.schema.items()}
        self.rows = [{new if n == old else n: v for n, v in r.items()} for r in self.rows]

    def subset(self, data: st.DataObject) -> list[str] | None:
        mode = data.draw(st.integers(0, 5))
        if mode == 0:
            return None
        return self.keys(data) if self.schema and mode > 1 else []

    @rule(data=st.data())
    def unique(self, data: st.DataObject) -> None:
        subset = self.subset(data)
        self.frame = self.frame.unique(subset)
        names = list(self.schema) if subset is None else subset
        first: dict[tuple[object, ...], Row] = {}
        for row in self.rows:
            first.setdefault(tuple(key(row[n]) for n in names), row)
        self.rows = list(first.values())

    @rule(data=st.data())
    def drop_nulls(self, data: st.DataObject) -> None:
        subset = self.subset(data)
        self.frame = self.frame.drop_nulls(subset)
        names = list(self.schema) if subset is None else subset
        self.rows = [row for row in self.rows if all(row[n] is not None for n in names)]

    @rule(count=st.integers(1, 12), from_end=st.booleans())
    def slice_rows(self, count: int, from_end: bool) -> None:
        self.frame = self.frame.tail(count) if from_end else self.frame.head(count)
        self.rows = self.rows[-count:] if from_end else self.rows[:count]

    @precondition(lambda self: len(self.rows) <= MAX_HEIGHT - 4)
    @rule(data=st.data(), count=st.integers(1, 4))
    def vstack(self, data: st.DataObject, count: int) -> None:
        addition = {n: data.draw(values(t, count)) for n, t in self.schema.items()}
        side = make_frame(count, self.schema, addition)
        before = frame_snapshot(side)
        self.frame = self.frame.vstack(side)
        self.rows += [{n: addition[n][i] for n in self.schema} for i in range(count)]
        assert frame_snapshot(side) == before

    @precondition(lambda self: bool(self.schema))
    @rule(data=st.data(), count=st.integers(1, 2))
    def group(self, data: st.DataObject, count: int) -> None:
        names = self.keys(data)
        aggregations = {}
        for _ in range(count):
            source = self.choose(data)
            ops = ["len", "count", "n_unique", "first", "last", "min", "max"]
            if self.schema[source].is_numeric:
                ops += ["sum", "mean"]
            aggregations[self.name()] = source, data.draw(st.sampled_from(ops))

        groups: dict[tuple[object, ...], list[Row]] = {}
        for row in self.rows:
            groups.setdefault(tuple(key(row[name]) for name in names), []).append(row)
        exprs = [getattr(col(n), op)().alias(out) for out, (n, op) in aggregations.items()]
        query = self.frame.group_by(*names)
        try:
            expected = [
                {name: rows[0][name] for name in names}
                | {
                    out: reduction_model([row[n] for row in rows], self.schema[n], op)
                    for out, (n, op) in aggregations.items()
                }
                for rows in groups.values()
            ]
        except mf.ComputeError:
            with pytest.raises(mf.ComputeError, match="^Int64 overflow$"):
                query.agg(*exprs)
            return
        self.frame = query.agg(*exprs)
        self.rows = expected
        self.schema = {name: self.schema[name] for name in names} | {
            out: output_dtype(self.schema[n], op) for out, (n, op) in aggregations.items()
        }

    @precondition(lambda self: 0 < len(self.schema) < MAX_WIDTH and len(self.rows) <= 10)
    @rule(data=st.data(), how=st.sampled_from(MODES))
    def join(self, data: st.DataObject, how: JoinMode) -> None:
        names = self.keys(data)
        count = data.draw(st.integers(1, 3))
        keys = {n: data.draw(values(self.schema[n], count)) for n in names}
        candidates = [row for row in self.rows if all(row[n] is not None for n in names)]
        if candidates and data.draw(st.booleans()) is True:
            shared = data.draw(st.sampled_from(candidates))
            copies = data.draw(st.integers(1, count))
            for n in names:
                keys[n][-copies:] = [shared[n]] * copies
        self.join_with(names, keys, self.name(), how)

    def join_with(
        self, names: list[str], keys: dict[str, list[CellValue]], rid: str, how: JoinMode
    ) -> None:
        lhs = [tuple(row[name] for name in names) for row in self.rows]
        rhs = list(zip(*(keys[name] for name in names), strict=True))
        side = mf.DataFrame(
            keys | {rid: list(range(len(rhs)))},
            schema={name: self.schema[name] for name in names} | {rid: mf.Int64},
        )
        before = frame_snapshot(side)
        self.frame = self.frame.join(side, on=names, how=how)
        rows = []
        for i, j in nested_pairs(lhs, rhs, how):
            if i is None:
                assert j is not None
                base = dict.fromkeys(self.schema) | dict(zip(names, rhs[j], strict=True))
            else:
                base = self.rows[i]
            rows.append(base | {rid: j})
        self.rows = rows
        self.schema |= {rid: mf.Int64}
        assert frame_snapshot(side) == before

    @rule(corrupt=st.booleans())
    def roundtrip(self, corrupt: bool) -> None:
        path = Path(self.directory.name) / "state.mf"
        before = frame_snapshot(self.frame)
        mf.write_mf(self.frame, path)
        if corrupt:
            canonical = path.read_bytes()
            for damaged in (canonical[:-1], canonical + b"extra"):
                path.write_bytes(damaged)
                with pytest.raises(mf.CorruptedFileError):
                    mf.read_mf(path)
            mf.write_mf(self.frame, path)
            assert path.read_bytes() == canonical
        restored = mf.read_mf(path)
        assert frame_snapshot(restored) == frame_snapshot(self.frame) == before
        self.frame = restored

    @precondition(lambda self: bool(self.schema) or not self.rows)
    @rule(
        marker=st.sampled_from(["", "NA", "nan", "0"]), ending=st.sampled_from(["\n", "\r", "\r\n"])
    )
    def roundtrip_through_csv(self, marker: str, ending: str) -> None:
        path = Path(self.directory.name) / "state.csv"
        before = frame_snapshot(self.frame)
        mf.write_csv(self.frame, path, null_value=marker, line_ending=ending)
        restored = mf.read_csv(path, schema=self.schema, null_values=(marker,))
        assert frame_snapshot(self.frame) == before
        self.frame = restored

    @invariant()
    def agrees_with_rows(self) -> None:
        if self.previous is not None:
            old, before = self.previous
            assert frame_snapshot(old) == before
        assert self.frame.shape == (len(self.rows), len(self.schema))
        assert self.frame.height <= MAX_HEIGHT
        assert self.frame.width <= MAX_WIDTH
        assert list(self.frame.schema.items()) == list(self.schema.items())
        assert_frame_consistent(self.frame)
        for name in self.schema:
            assert list(map(logical_value, self.frame[name].to_list())) == [
                logical_value(row[name]) for row in self.rows
            ]
        self.previous = (self.frame, frame_snapshot(self.frame))

    def teardown(self) -> None:
        self.directory.cleanup()


TestFrameMachine = FrameMachine.TestCase
TestFrameMachine.settings = settings(stateful_step_count=12, deadline=None)


@contextmanager
def frame_machine(
    data: dict[str, list[CellValue]], schema: dict[str, DType]
) -> Iterator[FrameMachine]:
    machine = FrameMachine()
    machine.load((len(next(iter(data.values()), [])), schema, data))
    try:
        machine.agrees_with_rows()
        yield machine
        machine.agrees_with_rows()
    finally:
        machine.teardown()


def test_stateful_sort_composite_flags_and_stable_ties() -> None:
    with frame_machine(
        {"a": [0, 0, 0, 0, 0, None], "b": [None, 2, 2, 1, None, 0], "id": list(range(6))},
        {"a": mf.Int64, "b": mf.Int64, "id": mf.Int64},
    ) as machine:
        machine.sort_by(["a", "b"], [False, True], [True, False])
        assert machine.frame["id"].to_list() == [0, 4, 1, 2, 3, 5]


@pytest.mark.parametrize(
    ("how", "expected"),
    [
        ("inner", [(0, 0), (0, 1)]),
        ("left", [(0, 0), (0, 1), (1, None), (2, None)]),
        ("right", [(0, 0), (0, 1), (None, 2), (None, 3)]),
        ("full", [(0, 0), (0, 1), (1, None), (2, None), (None, 2), (None, 3)]),
    ],
)
def test_stateful_join_modes(how: JoinMode, expected: list[tuple[int | None, int | None]]) -> None:
    with frame_machine(
        {"a": [-0.0, None, float("nan")], "b": [1, 1, 1], "id": [0, 1, 2]},
        {"a": mf.Float64, "b": mf.Int64, "id": mf.Int64},
    ) as machine:
        machine.join_with(
            ["a", "b"], {"a": [0.0, -0.0, None, float("nan")], "b": [1, 1, 1, 2]}, "rhs", how
        )
        assert machine.frame.select("id", "rhs").rows() == expected


def test_stateful_expression_replacement_and_predicate() -> None:
    with frame_machine(
        {"x": [1, 2, None], "flag": [True, None, False]}, {"x": mf.Int64, "flag": mf.Boolean}
    ) as machine:
        flag = RowExpression(col("flag"), mf.Boolean, operator.itemgetter("flag"))
        machine.assign(
            {
                "x": RowExpression(
                    col("flag").is_null(), mf.Boolean, lambda row: row["flag"] is None
                ),
                "copy": add_to_column("x", 1, mf.Int64),
            }
        )
        machine.agrees_with_rows()
        machine.filter_rows(combine(flag, compare_column("copy", 3, "ge"), conjunction=False))
        assert machine.frame.rows() == [(False, True, 2), (True, None, 3)]
        machine.agrees_with_rows()
        machine.filter_rows(RowExpression(lit(False), mf.Boolean, lambda _: False))
        assert machine.frame.shape == (0, 3)


def test_stateful_csv_then_mf1_preserves_logical_rows() -> None:
    with frame_machine(
        {"f": [-0.0, -float("nan"), None, 0.0], "c": ["NA", "quoted,\n", None, ""]},
        {"f": mf.Float64, "c": mf.Categorical},
    ) as machine:
        machine.roundtrip_through_csv("NA", "\r")
        machine.agrees_with_rows()
        machine.roundtrip(corrupt=True)
        machine.agrees_with_rows()
        machine.sort_by(["f"], False, True)
        assert machine.frame["c"].to_list() == ["NA", "", "quoted,\n", None]


def test_stateful_empty_projection_preserves_height_and_recovers() -> None:
    with frame_machine({"x": [1, 2]}, {"x": mf.Int64}) as machine:
        machine.project([])
        machine.agrees_with_rows()
        assert machine.frame.shape == (2, 0)
        machine.assign(
            {"flag": RowExpression(lit(None).cast(mf.Boolean), mf.Boolean, lambda _: None)}
        )
        assert machine.frame.rows() == [(None,), (None,)]
