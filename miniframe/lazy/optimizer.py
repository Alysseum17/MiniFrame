"""Plan rewrites that preserve results and errors.

One bottom-up pass folds constants, merges filters and moves them towards the sources. One
top-down pass then finds the columns each operation needs and drops the others early.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import replace
from typing import Any

from ..dtype import Boolean
from ..errors import ComputeError, SchemaError
from ..eval import evaluate_expr
from ..expr import (
    Expr,
    Scalar,
    _Binary,
    _Cast,
    _ColumnRef,
    _Fill,
    _Literal,
    _Unary,
    child_expressions,
    is_column_name,
    output_name,
    referenced_columns,
    with_children,
)
from ..expr_schema import grouped_operand_types
from .plan import (
    Drop,
    DropNulls,
    Filter,
    GroupAggregate,
    Join,
    Operands,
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
from .schema import (
    FIXED_WIDTH,
    Schema,
    Schemas,
    column_source,
    has_literal_operands,
    is_total_output,
    named_outputs,
    total_dtype,
)

type _Names = set[str]


def _fold_node(expr: Expr) -> Expr:
    if not isinstance(expr, (_Binary, _Unary, _Fill, _Cast)):
        return expr
    if not has_literal_operands(expr):
        return expr
    try:
        result = evaluate_expr(expr, {}, height=1)
    except ComputeError, SchemaError:
        return expr
    if not isinstance(result, Scalar):
        return expr
    known_null = result.value is None and grouped_operand_types((expr,), {})[0].known_null
    return _Literal(result, value_known=known_null)


def fold_constants(expr: Expr) -> Expr:
    """Replace scalar-only subexpressions by typed literals, leaving failing ones in place.

    Operands are folded first, so each constant node is evaluated once, on literal operands.
    """
    children = tuple(map(fold_constants, child_expressions(expr)))
    return _fold_node(with_children(expr, children))


def _fold_operands[T: (Expr, str | Expr)](items: tuple[T, ...]) -> tuple[T, ...]:
    folded = tuple(item if isinstance(item, str) else fold_constants(item) for item in items)
    return items if all(new is old for new, old in zip(folded, items, strict=True)) else folded


def _rebuild[P: Plan](plan: P, **changes: Any) -> P:
    changed = {name: value for name, value in changes.items() if getattr(plan, name) is not value}
    return replace(plan, **changed) if changed else plan


def _with_inputs(plan: Plan, inputs: Sequence[Plan]) -> Plan:
    match plan:
        case Source():
            return plan
        case Join() | VStack():
            return _rebuild(plan, left=inputs[0], right=inputs[1])
        case _:
            return _rebuild(plan, child=inputs[0])


def _fold_plan(plan: Plan) -> Plan:
    match plan:
        case Select(_, exprs) | WithColumns(_, exprs):
            return _rebuild(plan, exprs=_fold_operands(exprs))
        case GroupAggregate(_, keys, reductions):
            return _rebuild(plan, keys=_fold_operands(keys), exprs=_fold_operands(reductions))
        case Sort(_, by):
            return _rebuild(plan, by=_fold_operands(by))
        case _:
            return plan


def _rename_references(expr: Expr, sources: Mapping[str, str]) -> Expr:
    if isinstance(expr, _ColumnRef):
        source = sources[expr.name]
        return expr if source == expr.name else _ColumnRef(source)
    return with_children(
        expr, tuple(_rename_references(x, sources) for x in child_expressions(expr))
    )


def _dependencies(items: Iterable[str | Expr]) -> _Names | None:
    """Find referenced columns, or require the whole input if a name is invalid."""
    names: _Names = set()
    for item in items:
        if isinstance(item, str):
            if not is_column_name(item):
                return None
            names.add(item)
        else:
            names.update(referenced_columns(item))
    return names


def _without_unused(items: Operands, required: _Names, schema: Schema | None) -> Operands:
    outputs = named_outputs(items)
    if schema is None or outputs is None:
        return items
    kept = tuple(
        item
        for item, (name, expr) in zip(items, outputs.items(), strict=True)
        if name in required or not is_total_output(expr, schema)
    )
    return items if len(kept) == len(items) else kept


class _Optimizer:
    """The state of one optimization: derived schemas and filters proven unable to fail."""

    def __init__(self) -> None:
        self._schemas = Schemas()
        self._safe: set[Plan] = set()

    def push_predicates(self, plan: Plan) -> Plan:
        """Fold constants, merge filters that cannot fail and move them below other operations."""
        inputs = [self.push_predicates(child) for child in children(plan)]
        if isinstance(plan, Filter):
            result = self._rewrite_filter(plan, inputs[0])
        else:
            result = _fold_plan(_with_inputs(plan, inputs))
        self._schemas.of(result)
        return result

    def _rewrite_filter(self, plan: Filter, child: Plan) -> Plan:
        predicate = fold_constants(plan.predicate)
        schema = self._schemas.of(child)
        if schema is None or total_dtype(predicate, schema) is not Boolean:
            return _rebuild(plan, child=child, predicate=predicate)
        path: list[tuple[Plan, int]] = []
        target, pushed, depth = child, predicate, 0
        node = child
        while (step := self._step_below(node, predicate)) is not None:
            side, predicate = step
            path.append((node, side))
            crossed, node = node, children(node)[side]
            if not isinstance(crossed, Filter):
                target, pushed, depth = node, predicate, len(path)
        if isinstance(target, Filter) and target in self._safe:
            merged = _fold_node(_Binary("and", target.predicate, pushed))
            result: Plan = Filter(target.child, merged)
        else:
            result = _rebuild(plan, child=target, predicate=pushed)
        self._safe.add(result)
        for node, side in reversed(path[:depth]):
            inputs = list(children(node))
            inputs[side] = result
            self._schemas.of(result)
            result = _with_inputs(node, inputs)
            if node in self._safe:
                self._safe.add(result)
        return result

    def _step_below(self, plan: Plan, predicate: Expr) -> tuple[int, Expr] | None:
        """Return the input a safe predicate can move to and its form there, if any."""
        match plan:
            case Filter() if plan in self._safe:
                return 0, predicate
            case Select() | WithColumns():
                candidates = self._projection_sources(plan)
            case Join(how="inner" | "left"):
                candidates = self._join_sources(plan)
            case _:
                return None
        names = referenced_columns(predicate)
        for side, sources in enumerate(candidates):
            if names <= sources.keys():
                return side, _rename_references(predicate, sources)
        return None

    def _projection_sources(self, plan: Select | WithColumns) -> list[dict[str, str]]:
        """Map the outputs that copy an input column, if the whole projection cannot fail."""
        schema, outputs = self._schemas.of(plan.child), named_outputs(plan.exprs)
        if schema is None or outputs is None:
            return []
        if not all(is_total_output(expr, schema) for expr in outputs.values()):
            return []
        if isinstance(plan, WithColumns):
            return [{name: name for name in schema if name not in outputs}]
        sources = {name: column_source(expr) for name, expr in outputs.items()}
        return [{name: source for name, source in sources.items() if source is not None}]

    def _join_sources(self, plan: Join) -> list[dict[str, str]]:
        """Map the outputs each movable side provides, if storing the join cannot fail."""
        layout, schema = self._schemas.join_layout(plan), self._schemas.of(plan)
        if layout is None or schema is None or not FIXED_WIDTH.issuperset(schema.values()):
            return []
        left = {name: name for name in schema if name not in layout.payload}
        return [left, layout.payload] if plan.how == "inner" else [left]

    def push_projections(self, plan: Plan, required: _Names | None = None) -> Plan:
        """Drop columns that no later operation needs, where that cannot hide an error.

        The result has the required outputs of the plan and possibly others, in any order. If
        required is None it has exactly the outputs of the plan.
        """
        node, needs = self._requirements(plan, required)
        inputs = [
            self.push_projections(child, need)
            for child, need in zip(children(node), needs, strict=True)
        ]
        if isinstance(node, (Filter, Sort, Slice, Unique, DropNulls, Join)):
            inputs = [self._narrow(child, need) for child, need in zip(inputs, needs, strict=True)]
        result = _with_inputs(node, inputs)
        if self._is_redundant(result, plan, required):
            return inputs[0]
        self._schemas.of(result)
        return result

    def _requirements(
        self, plan: Plan, required: _Names | None
    ) -> tuple[Plan, Sequence[_Names | None]]:
        """Remove unused outputs that cannot fail and list the columns needed of each input."""
        match plan:
            case Source():
                return plan, ()
            case Join():
                return plan, self._join_requirements(plan, required)
            case VStack():
                return plan, (None, None)
            case GroupAggregate(_, keys, reductions):
                return plan, (_dependencies((*keys, *reductions)),)
            case Select(child, exprs):
                if required is not None:
                    exprs = _without_unused(exprs, required, self._schemas.of(child))
                return _rebuild(plan, exprs=exprs), (_dependencies(exprs),)
        if required is None:
            return plan, (None,)
        match plan:
            case WithColumns(child, exprs):
                exprs = _without_unused(exprs, required, self._schemas.of(child))
                dependencies = _dependencies(exprs)
                if dependencies is None:
                    return plan, (None,)
                added = {item if isinstance(item, str) else output_name(item) for item in exprs}
                return _rebuild(plan, exprs=exprs), ((required - added) | dependencies,)
            case Filter(_, predicate):
                return plan, (required | referenced_columns(predicate),)
            case Sort(_, by):
                dependencies = _dependencies(by)
                return plan, (None if dependencies is None else required | dependencies,)
            case Unique(_, subset) | DropNulls(_, subset):
                needs = (
                    required.union(subset)
                    if subset is not None and all(map(is_column_name, subset))
                    else None
                )
                return plan, (needs,)
            case Drop(_, names):
                return plan, (required.union(names) if all(map(is_column_name, names)) else None,)
            case Rename():
                return plan, (self._rename_requirements(plan, required),)
            case Slice():
                return plan, (required,)

    def _rename_requirements(self, plan: Rename, required: _Names) -> _Names | None:
        schema = self._schemas.of(plan.child)
        if schema is None or self._schemas.of(plan) is None:
            return None
        mapping = dict(plan.pairs)
        return {name for name in schema if mapping.get(name, name) in required} | mapping.keys()

    def _join_requirements(
        self, plan: Join, required: _Names | None
    ) -> tuple[_Names | None, _Names | None]:
        """Keep keys, outputs whose storage could fail, and left names that cause a suffix."""
        layout = self._schemas.join_layout(plan)
        left, right = self._schemas.of(plan.left), self._schemas.of(plan.right)
        if required is None or layout is None or left is None or right is None:
            return None, None
        if plan.how not in ("inner", "left"):
            return None, None
        payload = {
            name
            for output, name in layout.payload.items()
            if output in required or right[name] not in FIXED_WIDTH
        }
        kept = required.union(layout.left_keys, payload)
        return (
            {name for name, dtype in left.items() if name in kept or dtype not in FIXED_WIDTH},
            payload.union(layout.right_keys),
        )

    def _narrow(self, plan: Plan, required: _Names | None) -> Plan:
        schema = self._schemas.of(plan)
        if required is None or schema is None:
            return plan
        names = tuple(name for name in schema if name in required)
        if len(names) == len(schema):
            return plan
        result = Select(plan, names)
        self._schemas.of(result)
        return result

    def _is_redundant(self, result: Plan, original: Plan, required: _Names | None) -> bool:
        """Whether a projection can be replaced by its input, ignoring order if not required."""
        if isinstance(result, WithColumns):
            return not result.exprs
        if not isinstance(result, Select):
            return False
        schema, outputs = self._schemas.of(result.child), named_outputs(result.exprs)
        if schema is None or outputs is None:
            return False
        if any(column_source(expr) != name for name, expr in outputs.items()):
            return False
        if required is None:
            return list(outputs) == list(schema)
        available = self._schemas.of(original) or {}
        return outputs.keys() <= schema.keys() <= available.keys()


def optimize_plan(plan: Plan) -> Plan:
    """Rewrite a plan in two passes, without executing operations or reading rows.

    Each pass visits every use of a plan node once. A moved predicate also checks every node it
    crosses, at a cost linear in the predicate, the projection and the schema width. Unchanged
    plans and expressions are shared with the input, which is never modified.
    """
    optimizer = _Optimizer()
    return optimizer.push_projections(optimizer.push_predicates(plan))
