"""A plain Python whole-context model of the neutral trees in contextual.py.

Each node is evaluated on a list of row dictionaries, the rows of its context: the whole
frame in select, one group in agg and over. Groups are formed with dictionaries of key
tuples, windows by slicing lists, and sums with exact integers and fractions, following the
written contract (design doc 4.5, 5.2, 8.4 and 8.5) rather than MiniFrame's kernels.
"""

import operator
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Context
from fractions import Fraction
from math import copysign, inf, isinf, isnan, nan
from typing import Any, cast

from contextual import ARITHMETIC, COMPARISONS, COMPUTED_KEY, ROLLING, Node

from miniframe import CellValue, DType, Float64, Int64

type Row = dict[str, CellValue]
type Number = int | float

INT64_LOW, INT64_HIGH = -(2**63), 2**63 - 1


class Int64Overflow(Exception):
    """The contract requires ComputeError("Int64 overflow") for this value."""


@dataclass
class Probe:
    """Diagnostic record of what the model evaluated, used only for reach statistics."""

    windows: Counter[str] = field(default_factory=Counter)
    contexts: Counter[str] = field(default_factory=Counter)


@dataclass(frozen=True)
class Value:
    cells: list[CellValue]
    scalar: bool

    def spread(self, height: int) -> list[CellValue]:
        return self.cells * height if self.scalar else self.cells


def checked(value: int) -> int:
    if not INT64_LOW <= value <= INT64_HIGH:
        raise Int64Overflow
    return value


def token(value: CellValue) -> object:
    """Group, distinct and tie identity: one NaN class, and -0.0 equal to 0.0."""
    return "NaN" if isinstance(value, float) and isnan(value) else value


def order(value: CellValue) -> tuple[int, object]:
    """Sort and extremum order: NaN above every number, False below True."""
    return (1, 0) if isinstance(value, float) and isnan(value) else (0, value)


def exact_float_sum(values: Sequence[float]) -> float:
    if any(isnan(v) for v in values):
        return nan
    signs = {copysign(1.0, v) for v in values if isinf(v)}
    if len(signs) == 2:
        return nan
    if signs:
        return inf * signs.pop()
    total = sum(map(Fraction, values), Fraction(0))
    return rounded(total)


def rounded(value: Fraction) -> float:
    try:
        return float(value)
    except OverflowError:
        return copysign(inf, value)


def total(values: Sequence[CellValue], dtype: DType) -> Number:
    valid = [v for v in values if v is not None]
    if dtype is Int64:
        return checked(sum(cast(list[int], valid)))
    return exact_float_sum(cast(list[float], valid))


def mean(values: Sequence[CellValue]) -> float | None:
    valid = cast(list[Number], [v for v in values if v is not None])
    if not valid:
        return None
    if any(isinstance(v, float) and not isfinite_value(v) for v in valid):
        return exact_float_sum(cast(list[float], valid)) / len(valid)
    return rounded(sum(map(Fraction, valid), Fraction(0)) / len(valid))


def isfinite_value(value: float) -> bool:
    return not (isnan(value) or isinf(value))


def variance(values: Sequence[CellValue], *, root: bool) -> float | None:
    valid = cast(list[Number], [v for v in values if v is not None])
    if len(valid) < 2:
        return None
    if any(isinstance(v, float) and not isfinite_value(v) for v in valid):
        return nan
    exact = [Fraction(v) for v in valid]
    centre = sum(exact, Fraction(0)) / len(exact)
    result = sum(((v - centre) ** 2 for v in exact), Fraction(0)) / (len(exact) - 1)
    if not root:
        return rounded(result)
    context = Context(prec=80)
    root_value = context.sqrt(
        context.divide(context.create_decimal(result.numerator), result.denominator)
    )
    return float(root_value)


def extreme(values: Sequence[CellValue], *, largest: bool) -> CellValue:
    """The first value that no later value strictly beats."""
    best: CellValue = None
    for value in values:
        if value is None:
            continue
        if best is None:
            best = value
            continue
        new, old = order(value), order(best)
        if (new > old) if largest else (new < old):
            best = value
    return best


def reduce(op: str, values: list[CellValue], dtype: DType) -> CellValue:
    """Reduce the cells of one context; dtype is the operand's logical dtype."""
    if op == "sum":
        return total(values, dtype)
    if op == "mean":
        return mean(values)
    if op in ("var", "std"):
        return variance(values, root=op == "std")
    if op in ("min", "max"):
        return extreme(values, largest=op == "max")
    if op == "count":
        return sum(v is not None for v in values)
    if op == "len":
        return len(values)
    if op == "n_unique":
        return len({token(v) for v in values})
    if op == "first":
        return values[0] if values else None
    assert op == "last", op
    return values[-1] if values else None


def cumulative(op: str, values: list[CellValue], dtype: DType) -> list[CellValue]:
    result: list[CellValue] = []
    seen: list[CellValue] = []
    for value in values:
        if value is None:
            result.append(None)
            continue
        seen.append(value)
        result.append(reduce(op.removeprefix("cum_"), seen, dtype))
    return result


def rolling(
    op: str, values: list[CellValue], dtype: DType, size: int, minimum: int | None, probe: Probe
) -> list[CellValue]:
    threshold = size if minimum is None else minimum
    result: list[CellValue] = []
    for end in range(1, len(values) + 1):
        window = values[max(0, end - size) : end]
        probe.windows["slid" if end > size else "growing"] += 1
        observed = sum(v is not None for v in window)
        reduction = op.removeprefix("rolling_")
        result.append(None if observed < threshold else reduce(reduction, window, dtype))
    if len(values) > size:
        probe.windows["contexts that slide"] += 1
    elif values:
        probe.windows["contexts within one window"] += 1
    return result


def rank(values: list[CellValue], method: str, descending: bool) -> list[CellValue]:
    valid = [(i, v) for i, v in enumerate(values) if v is not None]
    ordered = sorted(valid, key=lambda item: order(item[1]), reverse=descending)
    ranks: list[CellValue] = [None] * len(values)
    start = dense = 0
    while start < len(ordered):
        end = start
        while end < len(ordered) and token(ordered[end][1]) == token(ordered[start][1]):
            end += 1
        dense += 1
        tied: int | float = {
            "average": (start + 1 + end) / 2,
            "min": start + 1,
            "max": end,
            "dense": dense,
            "ordinal": 0,
        }[method]
        for position in range(start, end):
            ranks[ordered[position][0]] = position + 1 if method == "ordinal" else tied
        start = end
    return ranks


def shift(values: list[CellValue], n: int) -> list[CellValue]:
    return [values[i - n] if 0 <= i - n < len(values) else None for i in range(len(values))]


def divide(left: Number, right: Number) -> float:
    numerator, divisor = float(left), float(right)
    if divisor != 0.0:
        return numerator / divisor
    if numerator == 0.0 or isnan(numerator):
        return nan
    return copysign(inf, numerator) * copysign(1.0, divisor)


ORDERING: dict[str, Callable[[Any, Any], bool]] = {
    "eq": operator.eq,
    "ne": operator.ne,
    "lt": operator.lt,
    "le": operator.le,
    "gt": operator.gt,
    "ge": operator.ge,
}


def binary(op: str, dtype: DType, a: CellValue, b: CellValue) -> CellValue:
    if op == "and":
        if a is False or b is False:
            return False
        return None if a is None or b is None else True
    if op == "or":
        if a is True or b is True:
            return True
        return None if a is None or b is None else False
    if a is None or b is None:
        return None
    if op in COMPARISONS:
        return ORDERING[op](a, b)
    x, y = cast(Number, a), cast(Number, b)
    if op == "div":
        return divide(x, y)
    result = {"add": operator.add, "sub": operator.sub, "mul": operator.mul}[op](x, y)
    return checked(result) if dtype is Int64 else float(result)


def unary(node: Node, value: CellValue) -> CellValue:
    op = node.op
    if op == "is_null":
        return value is None
    if op == "is_not_null":
        return value is not None
    if op == "fill":
        return node.value if value is None else value
    if value is None:
        return None
    if op == "not":
        return not value
    if op == "neg":
        return checked(-cast(int, value)) if node.dtype is Int64 else -cast(float, value)
    assert op == "cast", op
    if node.dtype is Int64:
        return int(cast(int, value))
    if node.dtype is Float64:
        return float(cast(float, value))
    return value


def rows_of(data: Mapping[str, Sequence[CellValue]]) -> list[Row]:
    columns = list(data.values())
    return [dict(zip(data, cells, strict=True)) for cells in zip(*columns, strict=True)]


def key_of(row: Row, name: str) -> object:
    return row["a"] is None if name == COMPUTED_KEY else token(row[name])


def groups(rows: Sequence[Row], keys: Sequence[str]) -> list[list[int]]:
    """Row positions of each key in order of first occurrence."""
    found: dict[tuple[object, ...], list[int]] = {}
    for i, row in enumerate(rows):
        found.setdefault(tuple(key_of(row, name) for name in keys), []).append(i)
    return list(found.values())


def evaluate(node: Node, rows: Sequence[Row], probe: Probe | None = None) -> Value:
    """Evaluate a node on the rows of its context, raising Int64Overflow as the contract does."""
    probe = probe or Probe()
    height = len(rows)
    op = node.op
    if op == "col":
        return Value([row[node.name] for row in rows], False)
    if op == "lit":
        return Value([node.value], True)
    if op == "over":
        [partitioned] = node.children
        probe.contexts["over"] += 1
        parts = groups(rows, node.keys)
        if not parts:
            evaluate(partitioned, [], probe)
            return Value([], False)
        cells: list[CellValue] = [None] * height
        for part in parts:
            local = evaluate(partitioned, [rows[i] for i in part], probe).spread(len(part))
            for i, value in zip(part, local, strict=True):
                cells[i] = value
        return Value(cells, False)

    children = [evaluate(child, rows, probe) for child in node.children]
    if op in ARITHMETIC or op in COMPARISONS or op in ("and", "or"):
        left, right = children
        if left.scalar and right.scalar:
            return Value([binary(op, node.dtype, left.cells[0], right.cells[0])], True)
        pairs = zip(left.spread(height), right.spread(height), strict=True)
        return Value([binary(op, node.dtype, a, b) for a, b in pairs], False)
    [operand] = children
    if op in ("neg", "not", "is_null", "is_not_null", "fill", "cast"):
        return Value([unary(node, value) for value in operand.cells], operand.scalar)

    child_dtype = node.children[0].dtype
    values = operand.spread(height)
    if op.startswith("cum_"):
        return Value(cumulative(op, values, child_dtype), False)
    if op in ROLLING:
        return Value(rolling(op, values, child_dtype, node.size, node.minimum, probe), False)
    if op == "rank":
        return Value(rank(values, node.method, node.descending), False)
    if op == "shift":
        return Value(shift(values, node.size), False)
    return Value([reduce(op, values, child_dtype)], True)


def select_values(tree: Node, rows: Sequence[Row], probe: Probe | None = None) -> list[CellValue]:
    """Expected cells of select or with_columns: the context is the whole frame."""
    return evaluate(tree, rows, probe).spread(len(rows))


def agg_values(
    tree: Node, rows: Sequence[Row], keys: Sequence[str], probe: Probe | None = None
) -> tuple[list[list[CellValue]], list[CellValue]]:
    """Expected key columns and reduced cells of group_by(keys).agg(tree)."""
    parts = groups(rows, keys)
    if not parts:
        evaluate(tree, [], probe)
    reduced = []
    for part in parts:
        value = evaluate(tree, [rows[i] for i in part], probe)
        assert value.scalar
        reduced.append(value.cells[0])
    representatives = [[rows[part[0]][name] for part in parts] for name in keys]
    return representatives, reduced
