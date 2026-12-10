import operator
from collections.abc import Callable
from dataclasses import dataclass
from math import copysign, inf, isnan, nan, ulp
from struct import pack
from sys import float_info

import polars as pl
from hypothesis import strategies as st

import miniframe as mf
from miniframe import Boolean, CellValue, DType, Expr, Float64, Int64, col, lit
from miniframe.column import Column
from miniframe.dtype import INT64_MAX, INT64_MIN

TEXT = st.text(max_size=16) | st.sampled_from(["", "é", "猫", 'q,u"o\nte'])
SCALARS: dict[DType, st.SearchStrategy[CellValue]] = {
    mf.Int64: st.integers(-(2**63), 2**63 - 1) | st.sampled_from([-(2**63), 2**63 - 1]),
    mf.Float64: st.floats(width=64)
    | st.sampled_from([-0.0, 0.0, float("inf"), float("-inf"), float("nan")]),
    mf.Boolean: st.booleans(),
    mf.String: TEXT,
    mf.Categorical: st.sampled_from(["", "a", "猫"]) | TEXT,
}

INT_EDGES = (INT64_MIN, INT64_MAX, -(2**53) - 1, 2**53, 2**53 + 1, 2**62, -(2**62))
FLOAT_EDGES = (
    -0.0,
    0.0,
    nan,
    -inf,
    inf,
    -float_info.max,
    float_info.max,
    -float_info.min,
    float_info.min,
    -ulp(0.0),
    ulp(0.0),
    -1.5,
    2.5,
)
INT_SAMPLES = st.integers(-20, 20) | st.sampled_from(INT_EDGES)
FLOAT_SAMPLES = st.sampled_from(FLOAT_EDGES) | st.floats(width=64)


def boundary_size(maximum: int, *, minimum: int = 0) -> st.SearchStrategy[int]:
    edges = [n for n in (0, 1, 7, 8, 9, 15, 16, 17) if minimum <= n < maximum]
    return st.integers(minimum, maximum) | st.sampled_from([*edges, maximum])


@st.composite
def sized_lists[T](draw: st.DrawFn, items: st.SearchStrategy[T], maximum: int) -> list[T]:
    size = draw(boundary_size(maximum))
    return draw(st.lists(items, min_size=size, max_size=size))


type Row = dict[str, CellValue]


@dataclass(frozen=True, eq=False)
class TreeCase:
    expr: Expr
    polars: pl.Expr
    row_value: Callable[[Row], CellValue]
    columnar: bool


@st.composite
def tree_cases(draw: st.DrawFn, dtype: DType, numeric: DType, depth: int) -> TreeCase:
    """Generate total row-local trees in the shared MiniFrame and Polars domain."""
    pl_type = {Boolean: pl.Boolean, Int64: pl.Int64, Float64: pl.Float64}[dtype]
    if depth == 0 or draw(st.booleans()):
        if draw(st.booleans()):
            name = "flag" if dtype is Boolean else draw(st.sampled_from(["a", "b"]))
            return TreeCase(col(name), pl.col(name), operator.itemgetter(name), True)
        values = st.booleans() if dtype is Boolean else st.integers(-4, 4)
        literal: int | float | None = draw(st.none() | values)
        if dtype is Float64 and literal is not None:
            literal = float(literal) / 2
        return TreeCase(
            lit(literal).cast(dtype), pl.lit(literal, pl_type), lambda _: literal, False
        )

    if dtype is Boolean:
        operation = draw(st.sampled_from([operator.and_, operator.or_, operator.gt, operator.eq]))
        child_type = numeric if operation in (operator.gt, operator.eq) else Boolean
    else:
        operation = draw(st.sampled_from([operator.add, operator.sub, operator.mul]))
        child_type = numeric
    left = draw(tree_cases(child_type, numeric, depth - 1))
    right = draw(tree_cases(child_type, numeric, depth - 1))

    def row_value(row: Row) -> CellValue:
        a, b = left.row_value(row), right.row_value(row)
        if operation is operator.and_ and (a is False or b is False):
            return False
        if operation is operator.or_ and (a is True or b is True):
            return True
        return None if a is None or b is None else operation(a, b)

    return TreeCase(
        operation(left.expr, right.expr),
        operation(left.polars, right.polars),
        row_value,
        left.columnar or right.columnar,
    )


@st.composite
def values(draw: st.DrawFn, dtype: DType, size: int) -> list[CellValue]:
    mode = draw(st.sampled_from(["mixed", "all null", "all valid", "constant", "sparse", "dense"]))
    if mode == "all null":
        return [None] * size
    if mode == "constant":
        return [draw(SCALARS[dtype])] * size
    scalar = SCALARS[dtype]
    if mode == "mixed":
        scalar = st.none() | scalar
    result = draw(st.lists(scalar, min_size=size, max_size=size))
    if mode in ("sparse", "dense") and size:
        index = draw(st.integers(0, size - 1))
        return [None if (i == index) == (mode == "sparse") else x for i, x in enumerate(result)]
    return result


@st.composite
def frame_inputs(
    draw: st.DrawFn, *, min_height: int = 0, min_width: int = 0
) -> tuple[int, dict[str, DType], dict[str, list[CellValue]]]:
    height = draw(st.integers(min_height, 17))
    types = draw(st.lists(st.sampled_from(list(DType)), min_size=min_width, max_size=7))
    schema = {f"{i}_{dtype.value}": dtype for i, dtype in enumerate(types)}
    return height, schema, {n: draw(values(t, height)) for n, t in schema.items()}


def make_frame(
    height: int, schema: dict[str, DType], data: dict[str, list[CellValue]]
) -> mf.DataFrame:
    if not schema:
        return mf.DataFrame({"x": range(height)}, schema={"x": Int64}).select()
    return mf.DataFrame(data, schema=schema)


def frames() -> st.SearchStrategy[mf.DataFrame]:
    return frame_inputs().map(lambda inputs: make_frame(*inputs))


@st.composite
def join_tables(
    draw: st.DrawFn,
) -> tuple[list[tuple[float | None, str]], list[tuple[float | None, str]]]:
    keys = st.sampled_from([None, *FLOAT_EDGES])

    def side(label: str) -> list[tuple[float | None, str]]:
        labels = st.sampled_from(["both", label, "猫"])
        return draw(sized_lists(st.tuples(keys, labels), 12))

    return side("left"), side("right")


def physical_snapshot(column: Column) -> tuple:
    buffers: tuple[bytes | tuple[str, ...], ...]
    if column.dtype is mf.Categorical:
        categories = column.categorical_storage()
        buffers = (categories.codes.tobytes(), categories.dictionary)
    elif column.dtype is mf.String:
        text = column.string_storage()
        buffers = (text.offsets.tobytes(), bytes(text.data))
    elif column.dtype is mf.Boolean:
        buffers = (column.boolean_storage().to_bytes(),)
    else:
        buffers = (column.numeric_storage().tobytes(),)
    return column.dtype, len(column), column.null_count, column.validity.to_bytes(), buffers


def scalar_bits(value: CellValue) -> object:
    return pack("<d", value) if type(value) is float else value


def expression_value(dtype: DType) -> st.SearchStrategy[CellValue]:
    special: list[CellValue]
    if dtype is Int64:
        special = [-(2**63), -(2**53) - 1, 2**53, 2**53 + 1, 2**63 - 1]
    elif dtype is Float64:
        special = [-0.0, 0.0, float(2**53), float("inf"), float("-inf"), float("nan")]
    elif dtype is mf.String:
        special = ["-0", "+12", "1.5", ".5e2", "nan", "1e400", "1e-400", "猫"]
    else:
        return SCALARS[dtype]
    return st.sampled_from(special) | SCALARS[dtype]


def expression_height() -> st.SearchStrategy[int]:
    return st.integers(0, 7).flatmap(lambda n: st.integers(1, 8) if n else st.just(0))


def logical_value(value: CellValue) -> object:
    return "NaN" if type(value) is float and isnan(value) else (type(value), scalar_bits(value))


def result_value(value: object) -> tuple[object, ...]:
    """Compare result values exactly, with one NaN class and signed zero."""
    if isinstance(value, float):
        if isnan(value):
            return ("NaN",)
        if value == 0.0:
            return value, copysign(1.0, value)
    return value, 1.0


def frame_snapshot(frame: mf.DataFrame) -> tuple:
    return (
        frame.shape,
        tuple(frame.schema.items()),
        [tuple(map(logical_value, row)) for row in frame.rows()] if frame.width else [],
        [physical_snapshot(frame[name].physical_column) for name in frame.columns],
    )
