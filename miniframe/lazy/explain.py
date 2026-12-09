"""Deterministic text for logical plans and expressions, without evaluation."""

from collections.abc import Iterable
from math import isfinite

from ..dtype import CellValue, scalar_dtype
from ..expr import (
    Expr,
    _Aggregate,
    _Alias,
    _Binary,
    _BinaryOp,
    _Cast,
    _ColumnRef,
    _Cumulative,
    _Fill,
    _Literal,
    _Over,
    _Rank,
    _Rolling,
    _Shift,
    _Unary,
)
from .plan import (
    Drop,
    DropNulls,
    Filter,
    GroupAggregate,
    Join,
    Plan,
    Rename,
    Select,
    Slice,
    Sort,
    Source,
    Unique,
    VStack,
    WithColumns,
    children,
)

_SYMBOLS: dict[_BinaryOp, str] = {
    "add": "+",
    "sub": "-",
    "mul": "*",
    "div": "/",
    "eq": "==",
    "ne": "!=",
    "lt": "<",
    "le": "<=",
    "gt": ">",
    "ge": ">=",
    "and": "&",
    "or": "|",
}


def _format_value(value: CellValue) -> str:
    """Write a scalar, spelling NaN and infinities as float('nan'), float('inf') or float('-inf')."""
    if type(value) is float and not isfinite(value):
        return f"float('{value!r}')"
    return repr(value)


def format_expr(expr: Expr) -> str:
    """Write an expression in the syntax of the public API.

    The text is a deterministic diagnostic description of the expression, not a serialization.
    """
    match expr:
        case _ColumnRef(name):
            return f"col({name!r})"
        case _Literal(scalar):
            text = f"lit({_format_value(scalar.value)})"
            if scalar.dtype is None or scalar.dtype is scalar_dtype(scalar.value):
                return text
            return f"{text}.cast({scalar.dtype.value})"
        case _Binary(op, left, right):
            return f"({format_expr(left)} {_SYMBOLS[op]} {format_expr(right)})"
        case _Unary("neg", operand):
            return f"(-{format_expr(operand)})"
        case _Unary("not", operand):
            return f"(~{format_expr(operand)})"
        case _Unary(op, operand):
            return f"{format_expr(operand)}.{op}()"
        case _Fill(operand, replacement):
            return f"{format_expr(operand)}.fill_null({_format_value(replacement.value)})"
        case _Cast(operand, dtype):
            return f"{format_expr(operand)}.cast({dtype.value})"
        case _Alias(operand, name):
            return f"{format_expr(operand)}.alias({name!r})"
        case _Aggregate(op, operand):
            return f"{format_expr(operand)}.{op}()"
        case _Cumulative(op, operand):
            return f"{format_expr(operand)}.cum_{op}()"
        case _Rolling(op, operand, window_size, min_periods):
            return f"{format_expr(operand)}.rolling_{op}({window_size}, {min_periods})"
        case _Rank(operand, method, descending):
            return f"{format_expr(operand)}.rank({method!r}, {descending})"
        case _Shift(operand, n):
            return f"{format_expr(operand)}.shift({n})"
        case _Over(operand, keys):
            return f"{format_expr(operand)}.over({', '.join(map(format_expr, keys))})"
        case _:
            raise TypeError("expected an expression built with col() or lit()")


def _format_item(item: object) -> str:
    kind = type(item)
    if item is None or kind is str or kind is int or kind is bool:
        return repr(item)
    return f"<{kind.__name__}>"


def _format_items(items: Iterable[object]) -> str:
    return f"[{', '.join(map(_format_item, items))}]"


def _format_operands(items: Iterable[str | Expr]) -> str:
    formatted = (
        _format_item(item) if isinstance(item, str) else format_expr(item) for item in items
    )
    return f"[{', '.join(formatted)}]"


def _format_options(**options: object) -> str:
    return ", ".join(
        f"{name}={_format_items(value) if isinstance(value, tuple) else _format_item(value)}"
        for name, value in options.items()
    )


def _format_subset(subset: tuple[str, ...] | None) -> str:
    return "[*]" if subset is None else _format_items(subset)


def _format_join(plan: Join) -> str:
    keys = {"on": plan.on, "left_on": plan.left_on, "right_on": plan.right_on}
    given = {name: names for name, names in keys.items() if names is not None}
    return f"JOIN [{_format_options(how=plan.how, **given, suffix=plan.suffix)}]"


def _format_node(plan: Plan) -> str:
    match plan:
        case Source(frame):
            columns = ", ".join(f"{name!r}: {dtype.value}" for name, dtype in frame.schema.items())
            return f"SOURCE [{columns}] rows={frame.height}"
        case Select(_, exprs):
            return f"SELECT {_format_operands(exprs)}"
        case WithColumns(_, exprs):
            return f"WITH_COLUMNS {_format_operands(exprs)}"
        case Filter(_, predicate):
            return f"FILTER [{format_expr(predicate)}]"
        case Sort(_, by, descending, nulls_last):
            options = _format_options(descending=descending, nulls_last=nulls_last)
            return f"SORT {_format_operands(by)} {options}"
        case GroupAggregate(_, keys, exprs):
            return f"GROUP_BY {_format_operands(keys)} AGG {_format_operands(exprs)}"
        case Join():
            return _format_join(plan)
        case Drop(_, names):
            return f"DROP {_format_items(names)}"
        case Rename(_, pairs):
            renamed = (f"{_format_item(old)} -> {_format_item(new)}" for old, new in pairs)
            return f"RENAME [{', '.join(renamed)}]"
        case Slice(_, n, tail):
            return f"{'TAIL' if tail else 'HEAD'} [{n}]"
        case Unique(_, subset):
            return f"UNIQUE {_format_subset(subset)}"
        case DropNulls(_, subset):
            return f"DROP_NULLS {_format_subset(subset)}"
        case VStack():
            return "VSTACK"


def explain(plan: Plan) -> str:
    """List operations before their inputs, indenting each input and naming binary sides."""
    lines = []
    pending = [(plan, 0, "")]
    while pending:
        node, depth, side = pending.pop()
        lines.append(f"{'  ' * depth}{side}{_format_node(node)}")
        inputs = children(node)
        sides = ("LEFT: ", "RIGHT: ") if len(inputs) == 2 else ("",) * len(inputs)
        entries = [(child, depth + 1, label) for child, label in zip(inputs, sides, strict=True)]
        pending.extend(reversed(entries))
    return "\n".join(lines)
