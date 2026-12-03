"""Plan rewrites that preserve results and errors: constant folding and filter combination."""

from dataclasses import replace
from typing import Any, NamedTuple

from ..dtype import Boolean, DType
from ..errors import ComputeError, SchemaError
from ..eval import evaluate_expr
from ..expr import (
    Expr,
    Scalar,
    _Alias,
    _Binary,
    _Cast,
    _children,
    _ColumnRef,
    _Fill,
    _Literal,
    _Unary,
    _without_aliases,
    with_children,
)
from ..kernels.compare import comparable
from .plan import (
    DropNulls,
    Filter,
    GroupAggregate,
    Join,
    Plan,
    Select,
    Slice,
    Sort,
    Source,
    Unique,
    VStack,
    WithColumns,
)

type _Schema = dict[str, DType]


class _Rewritten(NamedTuple):
    """A rewritten plan, its schema if known, and whether it is a filter safe to merge."""

    plan: Plan
    schema: _Schema | None = None
    safe_filter: bool = False


def _fold_node(expr: Expr) -> Expr:
    if not isinstance(expr, (_Binary, _Unary, _Fill, _Cast)):
        return expr
    if not all(isinstance(_without_aliases(child), _Literal) for child in _children(expr)):
        return expr
    try:
        result = evaluate_expr(expr, {}, height=1)
    except ComputeError, SchemaError:
        return expr
    return _Literal(result) if isinstance(result, Scalar) else expr


def fold_constants(expr: Expr) -> Expr:
    """Replace scalar-only subexpressions by typed literals, leaving failing ones in place.

    Operands are folded first, so each constant node is evaluated once, on literal operands.
    """
    children = tuple(map(fold_constants, _children(expr)))
    return _fold_node(with_children(expr, children))


def _fold_operands[T: (Expr, str | Expr)](items: tuple[T, ...]) -> tuple[T, ...]:
    folded = tuple(item if isinstance(item, str) else fold_constants(item) for item in items)
    return items if all(new is old for new, old in zip(folded, items, strict=True)) else folded


def _total_dtype(expr: Expr, schema: _Schema) -> DType | None:
    """Return the dtype of a row-local expression that cannot fail on any row, if proven."""
    match expr:
        case _ColumnRef(name):
            return schema.get(name)
        case _Literal(scalar):
            return scalar.dtype
        case _Alias(operand, _):
            return _total_dtype(operand, schema)
        case _Unary("is_null" | "is_not_null", operand):
            return None if _total_dtype(operand, schema) is None else Boolean
        case _Unary("not", operand):
            return Boolean if _total_dtype(operand, schema) is Boolean else None
        case _Binary("and" | "or", left, right):
            both = _total_dtype(left, schema) is _total_dtype(right, schema) is Boolean
            return Boolean if both else None
        case _Binary("eq" | "ne" | "lt" | "le" | "gt" | "ge", left, right):
            a, b = _total_dtype(left, schema), _total_dtype(right, schema)
            return Boolean if a is not None and b is not None and comparable(a, b) else None
        case _:
            return None


def _rebuild(plan: Plan, **changes: Any) -> Plan:
    changed = {name: value for name, value in changes.items() if getattr(plan, name) is not value}
    return replace(plan, **changed) if changed else plan


def _rewrite_filter(plan: Filter, child: _Rewritten) -> _Rewritten:
    predicate = fold_constants(plan.predicate)
    schema = child.schema
    safe = schema is not None and _total_dtype(predicate, schema) is Boolean
    if safe and child.safe_filter and isinstance(child.plan, Filter):
        merged = _fold_node(_Binary("and", child.plan.predicate, predicate))
        return _Rewritten(Filter(child.plan.child, merged), schema, True)
    return _Rewritten(_rebuild(plan, child=child.plan, predicate=predicate), schema, safe)


def _rewrite(plan: Plan) -> _Rewritten:
    match plan:
        case Source(frame):
            return _Rewritten(plan, frame.schema)
        case Join() | VStack():
            left, right = _rewrite(plan.left), _rewrite(plan.right)
            schema = left.schema if isinstance(plan, VStack) else None
            return _Rewritten(_rebuild(plan, left=left.plan, right=right.plan), schema)
    child = _rewrite(plan.child)
    match plan:
        case Filter():
            return _rewrite_filter(plan, child)
        case Select(_, exprs) | WithColumns(_, exprs):
            return _Rewritten(_rebuild(plan, child=child.plan, exprs=_fold_operands(exprs)))
        case GroupAggregate(_, keys, reductions):
            folded = {"keys": _fold_operands(keys), "exprs": _fold_operands(reductions)}
            return _Rewritten(_rebuild(plan, child=child.plan, **folded))
        case Sort(_, by):
            by = _fold_operands(by)
            return _Rewritten(_rebuild(plan, child=child.plan, by=by), child.schema)
        case Slice() | Unique() | DropNulls():
            return _Rewritten(_rebuild(plan, child=child.plan), child.schema)
        case _:
            return _Rewritten(_rebuild(plan, child=child.plan))


def optimize_plan(plan: Plan) -> Plan:
    """Rewrite a plan bottom-up in one pass, without executing operations or reading rows.

    Each use of a plan node is visited once, as are the expressions it holds, apart from one
    evaluation per constant node and one safety analysis per filter predicate. Unchanged plans
    and expressions are shared with the input, which is never modified.
    """
    return _rewrite(plan).plan
