"""Schemas and safety of plans and expressions, derived from metadata without reading rows."""

from collections.abc import Iterable

from ..dtype import Boolean, DType, Float64, Int64
from ..errors import SchemaError
from ..expr import (
    Expr,
    _Aggregate,
    _Alias,
    _Binary,
    _Cast,
    _ColumnRef,
    _Fill,
    _Literal,
    _Over,
    _Unary,
    child_expressions,
    col,
    is_column_name,
    output_name,
    without_aliases,
)
from ..kernels.aggregate import reduction_spec
from ..kernels.compare import comparable
from ..ops.join import JoinLayout, join_layout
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
)

type Schema = dict[str, DType | None]

FIXED_WIDTH = frozenset({Int64, Float64, Boolean})


def has_literal_operands(expr: Expr) -> bool:
    return all(isinstance(without_aliases(child), _Literal) for child in child_expressions(expr))


def total_dtype(expr: Expr, schema: Schema) -> DType | None:
    """Return the dtype of a folded row-local expression that cannot fail on any row, if proven.

    An operation left on literals alone is never proven, because folding it has failed.
    """
    match expr:
        case _Binary() | _Unary() if has_literal_operands(expr):
            return None
        case _ColumnRef(name):
            return schema.get(name)
        case _Literal(scalar):
            return scalar.dtype
        case _Alias(operand, _):
            return total_dtype(operand, schema)
        case _Unary("is_null" | "is_not_null", operand):
            return None if total_dtype(operand, schema) is None else Boolean
        case _Unary("not", operand):
            return Boolean if total_dtype(operand, schema) is Boolean else None
        case _Binary("and" | "or", left, right):
            both = total_dtype(left, schema) is total_dtype(right, schema) is Boolean
            return Boolean if both else None
        case _Binary("eq" | "ne" | "lt" | "le" | "gt" | "ge", left, right):
            a, b = total_dtype(left, schema), total_dtype(right, schema)
            return Boolean if a is not None and b is not None and comparable(a, b) else None
        case _:
            return None


def result_dtype(expr: Expr, schema: Schema) -> DType | None:
    """Return the dtype an expression has whenever its evaluation succeeds, if known."""
    match expr:
        case _ColumnRef(name):
            return schema.get(name)
        case _Literal(scalar):
            return scalar.dtype
        case _Alias(operand, _) | _Fill(operand, _) | _Unary("neg", operand):
            return result_dtype(operand, schema)
        case _Cast(_, dtype):
            return dtype
        case _Binary("add" | "sub" | "mul" | "div" as op, left, right):
            operands = {result_dtype(left, schema), result_dtype(right, schema)}
            if not operands <= {Int64, Float64}:
                return None
            return Int64 if op != "div" and operands == {Int64} else Float64
        case _Binary() | _Unary():
            return Boolean
        case _Aggregate(op, operand):
            source = result_dtype(operand, schema)
            try:
                return None if source is None else reduction_spec(op, source).output_dtype(source)
            except SchemaError:
                return None
        case _Over(_Aggregate() as operand):
            return result_dtype(operand, schema)
        case _:
            return None


def column_source(expr: Expr) -> str | None:
    """Return the column an expression copies unchanged, if it is a plain reference."""
    root = without_aliases(expr)
    return root.name if isinstance(root, _ColumnRef) else None


def is_total_output(expr: Expr, schema: Schema) -> bool:
    """Whether an output column is row-local and neither computing nor storing it can fail.

    A variable-width literal is excluded, because repeating it can exceed String storage.
    """
    source = column_source(expr)
    if source is not None:
        return source in schema
    return total_dtype(expr, schema) in FIXED_WIDTH


def named_outputs(items: Iterable[str | Expr]) -> dict[str, Expr] | None:
    """Map output names to expressions, or return None for invalid or repeated names."""
    outputs: dict[str, Expr] = {}
    for item in items:
        if isinstance(item, str):
            if not is_column_name(item):
                return None
            expr = col(item)
        else:
            expr = item
        name = output_name(expr)
        if name in outputs:
            return None
        outputs[name] = expr
    return outputs


class Schemas:
    """Output schemas of the plans met by one optimization, each derived once.

    A schema lists the ordered names and the known dtypes that a plan has if it succeeds. It
    does not imply that the plan succeeds. None stands for a schema that could not be derived.
    """

    def __init__(self) -> None:
        self._known: dict[Plan, Schema | None] = {}

    def of(self, plan: Plan) -> Schema | None:
        if plan not in self._known:
            self._known[plan] = self._derive(plan)
        return self._known[plan]

    def _derive(self, plan: Plan) -> Schema | None:
        match plan:
            case Source(frame):
                return dict(frame.schema)
            case Join():
                return self._join(plan)
            case VStack(left, _):
                return self.of(left)
        schema = self.of(plan.child)
        if schema is None or isinstance(plan, (Filter, Sort, Slice, Unique, DropNulls)):
            return schema
        match plan:
            case Select(_, exprs):
                return self._project(exprs, schema)
            case GroupAggregate(_, keys, exprs):
                return self._project((*keys, *exprs), schema)
            case WithColumns(_, exprs):
                added = self._project(exprs, schema)
                return None if added is None else schema | added
            case Drop(_, names):
                if not all(map(is_column_name, names)):
                    return None
                dropped = set(names)
                if len(dropped) != len(names) or not schema.keys() >= dropped:
                    return None
                return {name: dtype for name, dtype in schema.items() if name not in dropped}
            case Rename(_, pairs):
                if not all(is_column_name(old) and is_column_name(new) for old, new in pairs):
                    return None
                mapping = dict(pairs)
                renamed = {mapping.get(name, name): dtype for name, dtype in schema.items()}
                valid = schema.keys() >= mapping.keys() and len(renamed) == len(schema)
                return renamed if valid else None

    def _project(self, items: Iterable[str | Expr], schema: Schema) -> Schema | None:
        outputs = named_outputs(items)
        if outputs is None:
            return None
        return {name: result_dtype(expr, schema) for name, expr in outputs.items()}

    def join_layout(self, plan: Join) -> JoinLayout | None:
        """Return the validated key and payload names of a join, if its metadata is valid."""
        left, right = self.of(plan.left), self.of(plan.right)
        if left is None or right is None:
            return None
        try:
            layout = join_layout(
                left,
                right,
                on=plan.on,
                left_on=plan.left_on,
                right_on=plan.right_on,
                how=plan.how,
                suffix=plan.suffix,
            )
        except SchemaError, TypeError, ValueError:
            return None
        return None if any(left[name] is None for name in layout.left_keys) else layout

    def _join(self, plan: Join) -> Schema | None:
        layout = self.join_layout(plan)
        left, right = self.of(plan.left), self.of(plan.right)
        if layout is None or left is None or right is None:
            return None
        return left | {output: right[name] for output, name in layout.payload.items()}
