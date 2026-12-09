"""Neutral contextual expression trees, their generator, and two independent translations.

A Node describes one operation with the logical dtype and shape that the public contract
(design doc 4.5, 5.2 and 8.5) assigns to it. The tables below restate that contract on the
test side, so the generator never asks production code which trees are valid. The same
description is translated separately to MiniFrame and to Polars, and evaluated by the plain
Python model in contextual_reference.py.
"""

from dataclasses import dataclass
from typing import Literal

import polars as pl
from hypothesis import strategies as st

import miniframe as mf
from miniframe import Boolean, Categorical, CellValue, DType, Expr, Float64, Int64, String, col, lit
from miniframe.ops.window import RankMethod

type Domain = Literal["shared", "exceptional"]
type Context = Literal["select", "with_columns", "agg"]

ARITHMETIC = ("add", "sub", "mul", "div")
COMPARISONS = ("eq", "ne", "lt", "le", "gt", "ge")
AGGREGATES = (
    "sum",
    "mean",
    "min",
    "max",
    "count",
    "len",
    "n_unique",
    "std",
    "var",
    "first",
    "last",
)
CUMULATIVE = ("cum_sum", "cum_min", "cum_max")
ROLLING = ("rolling_sum", "rolling_mean", "rolling_min", "rolling_max")
WINDOWS = (*CUMULATIVE, *ROLLING, "rank", "shift")
WIDTHS = (2, 3, 1, 4, 5)
LEVELS = (3, 4, 5, 2)
EDGE_HEIGHTS = (0, 1, 2, 12)
RANK_METHODS: tuple[RankMethod, ...] = ("average", "min", "max", "dense", "ordinal")
COMPUTED_KEY = "a.is_null"
OVER_KEYS: tuple[tuple[str, ...], ...] = (("k",), ("j",), ("k", "j"), ("j", "k"), (COMPUTED_KEY,))
GROUP_KEYS: tuple[tuple[str, ...], ...] = (("k",), ("j",), ("k", "j"), ("j", "k"))

SCHEMA: dict[str, DType] = {
    "k": String,
    "j": Int64,
    "a": Int64,
    "b": Int64,
    "f": Float64,
    "p": Boolean,
    "s": String,
    "c": Categorical,
}
OPERANDS: dict[DType, tuple[str, ...]] = {
    Int64: ("a", "b", "j"),
    Float64: ("f",),
    Boolean: ("p",),
    String: ("s", "k"),
    Categorical: ("c",),
}
POLARS_TYPES: dict[DType, pl.DataType] = {
    Int64: pl.Int64(),
    Float64: pl.Float64(),
    Boolean: pl.Boolean(),
    String: pl.String(),
    Categorical: pl.Categorical(),
}

I64, F64, B, S, C = Int64, Float64, Boolean, String, Categorical
NUMERIC = (I64, F64)
ORDERED = (I64, F64, B, S)
EVERY = (I64, F64, B, S, C)
ROOT_TYPES = (I64, F64, B, I64, F64, B, S, C)


@dataclass(frozen=True)
class Signature:
    op: str
    output: DType
    inputs: tuple[DType, ...]
    exceptional_only: bool = False
    shared_only: bool = False


def _signatures() -> tuple[Signature, ...]:
    mixed = ((I64, I64, I64), (F64, F64, F64), (F64, I64, F64), (F64, F64, I64))
    ordered_pairs = ((I64, I64), (I64, F64), (F64, I64), (F64, F64), (B, B), (S, S))
    equal_pairs = (*ordered_pairs, (S, C), (C, S))
    return (
        *(Signature(op, out, (x, y)) for op in ("add", "sub", "mul") for out, x, y in mixed),
        *(
            Signature("div", F64, pair, exceptional_only=True)
            for pair in ((I64, I64), (I64, F64), (F64, I64), (F64, F64))
        ),
        *(Signature("neg", dtype, (dtype,)) for dtype in NUMERIC),
        *(Signature(op, B, pair) for op in ("eq", "ne") for pair in equal_pairs),
        *(Signature(op, B, pair) for op in ("lt", "le", "gt", "ge") for pair in ordered_pairs),
        *(Signature(op, B, (B, B)) for op in ("and", "or")),
        Signature("not", B, (B,)),
        *(Signature(op, B, (dtype,)) for op in ("is_null", "is_not_null") for dtype in EVERY),
        *(Signature("fill", dtype, (dtype,)) for dtype in ORDERED),
        Signature("cast", I64, (B,)),
        Signature("cast", I64, (I64,)),
        Signature("cast", F64, (I64,), shared_only=True),
        Signature("cast", F64, (F64,)),
        Signature("cast", S, (C,)),
        *(Signature("sum", dtype, (dtype,)) for dtype in NUMERIC),
        *(Signature(op, F64, (dtype,)) for op in ("mean", "std", "var") for dtype in NUMERIC),
        *(Signature(op, dtype, (dtype,)) for op in ("min", "max") for dtype in ORDERED),
        *(Signature(op, dtype, (dtype,)) for op in ("first", "last") for dtype in EVERY),
        *(Signature(op, I64, (dtype,)) for op in ("count", "len", "n_unique") for dtype in EVERY),
        *(Signature("cum_sum", dtype, (dtype,)) for dtype in NUMERIC),
        *(Signature(op, dtype, (dtype,)) for op in ("cum_min", "cum_max") for dtype in ORDERED),
        *(Signature("rolling_sum", dtype, (dtype,)) for dtype in NUMERIC),
        *(Signature("rolling_mean", F64, (dtype,)) for dtype in NUMERIC),
        *(
            Signature(op, dtype, (dtype,))
            for op in ("rolling_min", "rolling_max")
            for dtype in NUMERIC
        ),
        *(Signature("rank", out, (dtype,)) for out in (F64, I64) for dtype in ORDERED),
        *(Signature("shift", dtype, (dtype,)) for dtype in EVERY),
    )


SIGNATURES = _signatures()


def family(op: str) -> str:
    if op in AGGREGATES:
        return "aggregate"
    if op in WINDOWS:
        return "window"
    if op in ("col", "lit", "over"):
        return op
    return "row"


@dataclass(frozen=True, eq=False)
class Node:
    """One operation of a generated tree with its contract dtype and shape."""

    op: str
    dtype: DType
    scalar: bool
    children: tuple[Node, ...] = ()
    value: CellValue = None
    name: str = ""
    size: int = 0
    minimum: int | None = None
    method: RankMethod = "average"
    descending: bool = False
    keys: tuple[str, ...] = ()


def walk(node: Node) -> list[Node]:
    return [node, *(item for child in node.children for item in walk(child))]


def depth(node: Node) -> int:
    return 1 + max(map(depth, node.children), default=0)


def has_var_or_std(node: Node) -> bool:
    return any(item.op in ("std", "var") for item in walk(node))


def make(signature: Signature, children: tuple[Node, ...], value: CellValue = None) -> Node:
    """Build a row-local node, which is scalar only when every operand is scalar."""
    scalar = all(child.scalar for child in children)
    return Node(signature.op, signature.output, scalar, children, value=value)


LITERALS: dict[DType, st.SearchStrategy[CellValue]] = {
    Int64: st.integers(-4, 4),
    Float64: st.integers(-8, 8).map(lambda v: v / 2),
    Boolean: st.booleans(),
    String: st.sampled_from(["", "a", "b", "я"]),
}
EXCEPTIONAL_LITERALS: dict[DType, st.SearchStrategy[CellValue]] = {
    **LITERALS,
    Int64: st.integers(-4, 4) | st.sampled_from([2**62, -(2**62)]),
    Float64: LITERALS[Float64] | st.sampled_from([float("nan"), float("inf"), float("-inf"), -0.0]),
}
CELLS: dict[DType, st.SearchStrategy[CellValue]] = {
    **LITERALS,
    Categorical: st.sampled_from(["a", "b", "猫"]),
}
EXCEPTIONAL_CELLS: dict[DType, st.SearchStrategy[CellValue]] = {
    **EXCEPTIONAL_LITERALS,
    Categorical: CELLS[Categorical],
}


@st.composite
def leaves(draw: st.DrawFn, dtype: DType, domain: Domain) -> Node:
    if dtype is Categorical or draw(st.integers(0, 4)) > 0:
        return Node("col", dtype, False, name=draw(st.sampled_from(OPERANDS[dtype])))
    values = EXCEPTIONAL_LITERALS if domain == "exceptional" else LITERALS
    return Node("lit", dtype, True, value=draw(st.none() | values[dtype]))


def _allowed(signature: Signature, domain: Domain) -> bool:
    if signature.exceptional_only:
        return domain == "exceptional"
    return not (signature.shared_only and domain == "exceptional")


@st.composite
def contextual_operation(
    draw: st.DrawFn, signature: Signature, levels: int, *, over: bool, domain: Domain
) -> Node:
    """Build one aggregate or window node whose operand is a fresh subtree."""
    op = signature.op
    child = draw(trees(signature.inputs[0], levels - 1, over=over, domain=domain))
    size, minimum, method, descending = 0, None, RANK_METHODS[0], False
    if op in ROLLING:
        size = draw(st.sampled_from(WIDTHS))
        minimum = draw(st.none() | st.integers(0, size))
    elif op == "shift":
        size = draw(st.integers(-4, 4))
    elif op == "rank":
        descending = draw(st.booleans())
        if signature.output is Int64:
            method = draw(st.sampled_from(RANK_METHODS[1:]))
    return Node(
        op,
        signature.output,
        family(op) == "aggregate",
        (child,),
        size=size,
        minimum=minimum,
        method=method,
        descending=descending,
    )


def operation_group(op: str) -> str:
    """Draw window kinds evenly, so that rolling is not outnumbered by dtype variants of rank."""
    for prefix in ("cum_", "rolling_"):
        if op.startswith(prefix):
            return prefix
    return op


@st.composite
def balanced_signatures(draw: st.DrawFn, pool: list[Signature]) -> Signature:
    group = draw(st.sampled_from(sorted({operation_group(s.op) for s in pool})))
    return draw(st.sampled_from([s for s in pool if operation_group(s.op) == group]))


@st.composite
def trees(draw: st.DrawFn, dtype: DType, levels: int, *, over: bool, domain: Domain) -> Node:
    """Generate a valid typed tree of at most the given number of levels.

    over=False excludes partitioned nodes, as inside an over operand or a grouped aggregate.
    """
    if levels <= 1:
        return draw(leaves(dtype, domain))
    candidates = [s for s in SIGNATURES if s.output is dtype and _allowed(s, domain)]
    families = ["window", "window", "window", "row", "row", "row", "aggregate", "aggregate", "leaf"]
    if dtype is Boolean:
        families += ["row", "row", "row"]
    contextual = [s for s in candidates if family(s.op) != "row"]
    if over and contextual:
        families += ["over", "over", "over"]
    choice = draw(st.sampled_from(families))
    if choice == "leaf":
        return draw(leaves(dtype, domain))
    pool = [s for s in candidates if family(s.op) == choice] if choice != "over" else contextual
    signature = draw(balanced_signatures(pool or candidates))
    if choice == "over":
        inner = draw(contextual_operation(signature, max(levels - 1, 2), over=False, domain=domain))
        return Node("over", dtype, False, (inner,), keys=draw(st.sampled_from(OVER_KEYS)))
    if family(signature.op) != "row":
        return draw(contextual_operation(signature, levels, over=over, domain=domain))
    children = tuple(
        draw(trees(child, levels - 1, over=over, domain=domain)) for child in signature.inputs
    )
    if signature.op == "fill":
        values = EXCEPTIONAL_LITERALS if domain == "exceptional" else LITERALS
        return make(signature, children, value=draw(st.none() | values[dtype]))
    return make(signature, children)


@st.composite
def aggregate_roots(draw: st.DrawFn, levels: int, domain: Domain) -> Node:
    """Generate a tree with an aggregate at its root, valid inside group_by().agg()."""
    signature = draw(
        balanced_signatures(
            [s for s in SIGNATURES if family(s.op) == "aggregate" and _allowed(s, domain)]
        )
    )
    return draw(contextual_operation(signature, levels, over=False, domain=domain))


type Data = dict[str, list[CellValue]]


@dataclass(frozen=True, eq=False)
class Case:
    domain: Domain
    context: Context
    tree: Node
    keys: tuple[str, ...]
    data: Data

    @property
    def height(self) -> int:
        return len(self.data["k"])


@st.composite
def column_values(
    draw: st.DrawFn, cells: st.SearchStrategy[CellValue], height: int
) -> list[CellValue]:
    mode = draw(st.sampled_from(["mixed", "mixed", "valid", "valid", "null", "constant"]))
    if mode == "null":
        return [None] * height
    if mode == "constant":
        return [draw(cells)] * height
    item = cells if mode == "valid" else st.none() | cells
    return draw(st.lists(item, min_size=height, max_size=height))


@st.composite
def frame_data(draw: st.DrawFn, domain: Domain) -> Data:
    """Small typed columns with interleaved, repeated and nullable keys."""
    height = draw(st.one_of(st.integers(3, 12), st.integers(3, 12), st.sampled_from(EDGE_HEIGHTS)))
    pool = draw(
        st.lists(
            st.tuples(st.sampled_from(["x", "y", None, "z"]), st.sampled_from([0, None, 1])),
            min_size=2,
            max_size=5,
            unique=True,
        )
    )
    keys = draw(st.lists(st.sampled_from(pool), min_size=height, max_size=height))
    cells = EXCEPTIONAL_CELLS if domain == "exceptional" else CELLS
    data: Data = {"k": [k for k, _ in keys], "j": [j for _, j in keys]}
    for name, dtype in SCHEMA.items():
        if name not in data:
            data[name] = draw(column_values(cells[dtype], height))
    return data


@st.composite
def contextual_cases(draw: st.DrawFn, context: Context, domain: Domain) -> Case:
    data = draw(frame_data(domain))
    levels = draw(st.sampled_from(LEVELS))
    if context == "agg":
        tree = draw(aggregate_roots(levels, domain))
        keys = draw(st.sampled_from(GROUP_KEYS))
    else:
        dtype = draw(st.sampled_from(ROOT_TYPES))
        tree = draw(trees(dtype, levels, over=True, domain=domain))
        keys = ()
        context = draw(st.sampled_from(["select", "with_columns"]))
    return Case(domain, context, tree, keys, data)


def miniframe_frame(data: Data) -> mf.DataFrame:
    return mf.DataFrame(data, schema=SCHEMA)


def polars_frame(data: Data) -> pl.DataFrame:
    return pl.DataFrame(data, schema={name: POLARS_TYPES[t] for name, t in SCHEMA.items()})


def _miniframe_key(name: str) -> str | Expr:
    return col("a").is_null() if name == COMPUTED_KEY else name


def to_miniframe(node: Node) -> Expr:
    """Translate a neutral node through the public Expr API only."""
    children = [to_miniframe(child) for child in node.children]
    op = node.op
    if op == "col":
        return col(node.name)
    if op == "lit":
        return lit(node.value).cast(node.dtype)
    if op in ARITHMETIC or op in COMPARISONS or op in ("and", "or"):
        left, right = children
        return {
            "add": lambda: left + right,
            "sub": lambda: left - right,
            "mul": lambda: left * right,
            "div": lambda: left / right,
            "eq": lambda: left == right,
            "ne": lambda: left != right,
            "lt": lambda: left < right,
            "le": lambda: left <= right,
            "gt": lambda: left > right,
            "ge": lambda: left >= right,
            "and": lambda: left & right,
            "or": lambda: left | right,
        }[op]()
    [operand] = children
    if op == "neg":
        return -operand
    if op == "not":
        return ~operand
    if op == "is_null":
        return operand.is_null()
    if op == "is_not_null":
        return operand.is_not_null()
    if op == "fill":
        return operand.fill_null(node.value)
    if op == "cast":
        return operand.cast(node.dtype)
    if op in AGGREGATES or op in CUMULATIVE:
        return getattr(operand, op)()
    if op in ROLLING:
        return getattr(operand, op)(node.size, node.minimum)
    if op == "rank":
        return operand.rank(node.method, node.descending)
    if op == "shift":
        return operand.shift(node.size)
    assert op == "over"
    return operand.over(*map(_miniframe_key, node.keys))


POLARS_INT64_RESULTS = ("count", "len", "n_unique", "rank")


def _context_wide(expr: pl.Expr, scalar: bool) -> pl.Expr:
    """Repeat a scalar operand over its context, as design doc 4.5 broadcasts it."""
    return pl.repeat(expr, pl.len()) if scalar else expr


def to_polars(node: Node) -> pl.Expr:
    """Translate a shared-domain node to Polars with explicit, documented adaptations.

    Deviation 09 and 17: a scalar operand of an aggregate or window spans its context in
    MiniFrame, so it is repeated with pl.len(). Counts and ranks are UInt32 in Polars and
    Int64 in MiniFrame (Float64 for the average rank), so they are cast explicitly.
    """
    op = node.op
    if op == "col":
        return pl.col(node.name)
    if op == "lit":
        return pl.lit(node.value, POLARS_TYPES[node.dtype])
    children = [to_polars(child) for child in node.children]
    if op in COMPARISONS or op in ("add", "sub", "mul", "and", "or"):
        left, right = children
        return {
            "add": lambda: left + right,
            "sub": lambda: left - right,
            "mul": lambda: left * right,
            "eq": lambda: left == right,
            "ne": lambda: left != right,
            "lt": lambda: left < right,
            "le": lambda: left <= right,
            "gt": lambda: left > right,
            "ge": lambda: left >= right,
            "and": lambda: left & right,
            "or": lambda: left | right,
        }[op]()
    [operand] = children
    child = node.children[0]
    if op == "neg":
        return -operand
    if op == "not":
        return ~operand
    if op == "is_null":
        return operand.is_null()
    if op == "is_not_null":
        return operand.is_not_null()
    if op == "fill":
        return operand if node.value is None else operand.fill_null(node.value)
    if op == "cast":
        return operand.cast(POLARS_TYPES[node.dtype])
    if op == "over":
        keys = [pl.col("a").is_null() if key == COMPUTED_KEY else pl.col(key) for key in node.keys]
        return operand.over(keys)
    wide = _context_wide(operand, child.scalar)
    if op in AGGREGATES or op in CUMULATIVE:
        result = getattr(wide, op)()
    elif op in ROLLING:
        result = getattr(wide, op)(node.size, min_samples=node.minimum)
    elif op == "rank":
        result = wide.rank(node.method, descending=node.descending)
    else:
        assert op == "shift", op
        result = wide.shift(node.size)
    if op in POLARS_INT64_RESULTS and node.dtype is Int64:
        result = result.cast(pl.Int64)
    return result
