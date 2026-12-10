from collections.abc import Iterable, Mapping, Sequence
from typing import TYPE_CHECKING, Self

from .column import Column
from .dtype import Boolean, CellValue, DType
from .errors import ColumnNotFoundError, SchemaError, ShapeError
from .eval import broadcast_scalar, evaluate_expr, evaluate_grouped
from .expr import Aggregate, Expr, Scalar, check_name, col, output_name, root_aggregation
from .kernels.aggregate import distinct_indices
from .ops.groupby import Partition
from .ops.join import JoinMode, KeyNames, join_columns
from .ops.sort import argsort
from .series import PREVIEW_ROWS, Series, build_column

if TYPE_CHECKING:
    from .lazy import LazyFrame


def check_sequence(value: object) -> None:
    if not isinstance(value, Sequence) or isinstance(value, (str, bytes, bytearray)):
        raise TypeError("expected a sequence")


def check_slice_length(n: int) -> None:
    if type(n) is not int:
        raise TypeError("n must be an int")
    if n < 0:
        raise ValueError("n must be nonnegative")


def check_grouping_keys(keys: tuple[str | Expr, ...]) -> None:
    if not keys:
        raise ValueError("at least one grouping key is required")
    if any(not isinstance(key, (str, Expr)) for key in keys):
        raise TypeError("grouping keys must be strings or expressions")


class DataFrame:
    """Ordered immutable columns with an independent row count.

    Schema entries override inference for named inputs. With no inputs the schema
    creates typed empty columns in schema order.

    Each input follows the Series rules: an ordered iterable of cells, never a set, text, bytes
    or a scalar. Column names must be built-in str values.

    A frame is not a sequence of rows or columns: iteration, membership and len() raise
    TypeError. Use rows(), columns, height, width, shape or frame[name] instead.
    """

    __slots__ = ("_columns", "_height")
    __iter__ = None

    def __init__(
        self,
        data: Mapping[str, Iterable[object]] | None = None,
        *,
        schema: Mapping[str, DType] | None = None,
    ) -> None:
        if data is None:
            data = {}
        if schema is None:
            schema = {}
        if not isinstance(data, Mapping):
            raise TypeError("data must be a mapping")
        if not isinstance(schema, Mapping):
            raise SchemaError("schema must be a mapping")
        for name, dtype in schema.items():
            check_name(name)
            if not isinstance(dtype, DType):
                raise SchemaError(f"invalid dtype for {name!r}")
            if data and name not in data:
                raise SchemaError(f"schema column missing from data: {name!r}")
        if not data:
            data = dict.fromkeys(schema, ())
        columns = {}
        for name, values in data.items():
            check_name(name)
            columns[name] = build_column(values, schema.get(name))
        self._set_columns(columns)

    def _set_columns(self, columns: dict[str, Column]) -> None:
        height = len(next(iter(columns.values()))) if columns else 0
        if any(len(column) != height for column in columns.values()):
            raise ShapeError("columns must have equal lengths")
        self._columns = columns
        self._height = height

    @classmethod
    def _from_columns(cls, columns: dict[str, Column], height: int) -> Self:
        """Take ownership of an ordered mapping of columns already known to match height."""
        result = cls.__new__(cls)
        result._columns = columns
        result._height = height
        return result

    @classmethod
    def from_series(cls, series: Sequence[Series]) -> Self:
        """Build a frame from a sequence of equally long Series, named by their names."""
        check_sequence(series)
        columns = {}
        for item in series:
            if not isinstance(item, Series):
                raise TypeError("expected a Series")
            name = check_name(item.name)
            if name in columns:
                raise SchemaError(f"duplicate column name: {name!r}")
            columns[name] = item.physical_column
        result = cls.__new__(cls)
        result._set_columns(columns)
        return result

    @property
    def height(self) -> int:
        return self._height

    @property
    def width(self) -> int:
        return len(self._columns)

    @property
    def shape(self) -> tuple[int, int]:
        return self.height, self.width

    @property
    def columns(self) -> list[str]:
        return list(self._columns)

    @property
    def schema(self) -> dict[str, DType]:
        return {name: column.dtype for name, column in self._columns.items()}

    def __repr__(self) -> str:
        """Debugging aid showing shape, schema and at most ten leading rows."""
        schema = ", ".join(
            f"{name!r}: {column.dtype.value}" for name, column in self._columns.items()
        )
        lines = [f"DataFrame(shape=({self._height}, {self.width}), schema={{{schema}}})"]
        shown = min(self._height, PREVIEW_ROWS)
        for i in range(shown):
            lines.append(f"  {tuple(column.get(i) for column in self._columns.values())!r}")
        if self._height > shown:
            lines.append(f"  ... {self._height - shown} more rows")
        return "\n".join(lines)

    def _lookup(self, name: str) -> Column:
        check_name(name)
        try:
            return self._columns[name]
        except KeyError:
            raise ColumnNotFoundError(f"column not found: {name!r}") from None

    def column(self, name: str) -> Series:
        """Return the named column as a Series. A missing name raises ColumnNotFoundError."""
        return Series._from_column(name, self._lookup(name))

    __getitem__ = column

    def _evaluate(self, expr: Expr) -> Column:
        result = evaluate_expr(expr, self._columns, height=self.height)
        if isinstance(result, Scalar):
            return broadcast_scalar(result, height=self.height)
        if len(result) != self.height:
            raise ShapeError("expression result height differs from frame height")
        return result

    def _project(self, exprs: Sequence[str | Expr]) -> dict[str, Column]:
        columns = {}
        for item in exprs:
            expr = col(item) if isinstance(item, str) else item
            name = output_name(expr)
            if name in columns:
                raise SchemaError(f"duplicate output name: {name!r}")
            columns[name] = self._evaluate(expr)
        return columns

    def select(self, *exprs: str | Expr) -> Self:
        """Project expressions in order, broadcasting scalars to the input height.

        Expressions are evaluated from left to right, so the first failing one decides the error.
        Selecting no expressions keeps the height and gives a frame without columns.
        """
        return self._from_columns(self._project(exprs), self.height)

    def with_columns(self, *exprs: str | Expr) -> Self:
        """Replace or append named expressions, evaluating all against the input."""
        return self._from_columns(self._columns | self._project(exprs), self.height)

    def group_by(self, *keys: str | Expr) -> GroupBy:
        """Define grouping keys for a subsequent eager aggregation."""
        return GroupBy(self, keys)

    def join(
        self,
        other: DataFrame,
        *,
        on: KeyNames | None = None,
        left_on: KeyNames | None = None,
        right_on: KeyNames | None = None,
        how: JoinMode = "inner",
        suffix: str = "_right",
    ) -> Self:
        """Join on equal typed keys in left-row order, appending unmatched right rows last.

        Null key components prevent a match. NaNs match each other. Right-only
        rows contribute their keys under the corresponding left key names.
        """
        if not isinstance(other, DataFrame):
            raise TypeError("other must be a DataFrame")
        columns, height = join_columns(
            self._columns,
            other._columns,
            on=on,
            left_on=left_on,
            right_on=right_on,
            how=how,
            suffix=suffix,
        )
        return self._from_columns(columns, height)

    def _take(self, indices: Sequence[int]) -> Self:
        columns = {name: column.take(indices) for name, column in self._columns.items()}
        return self._from_columns(columns, len(indices))

    def filter(self, predicate: Expr) -> Self:
        """Keep the rows where a Boolean predicate is True, dropping False and null rows."""
        mask = self._evaluate(predicate)
        if mask.dtype is not Boolean:
            raise SchemaError("filter predicate must be Boolean")
        return self._take([i for i in range(self.height) if mask.get(i) is True])

    def sort(
        self,
        by: str | Expr | Sequence[str | Expr],
        *,
        descending: bool | Sequence[bool] = False,
        nulls_last: bool | Sequence[bool] = False,
    ) -> Self:
        """Stably sort whole rows by named or computed lexicographic keys."""
        keys = (by,) if isinstance(by, (str, Expr)) else by
        check_sequence(keys)
        columns = [
            self._lookup(key) if isinstance(key, str) else self._evaluate(key) for key in keys
        ]
        return self._take(argsort(columns, descending=descending, nulls_last=nulls_last))

    def drop(self, *names: str) -> Self:
        """Remove named columns. Repeated requests raise SchemaError."""
        removed = set()
        for name in names:
            self._lookup(name)
            if name in removed:
                raise SchemaError(f"duplicate drop name: {name!r}")
            removed.add(name)
        kept = {name: column for name, column in self._columns.items() if name not in removed}
        return self._from_columns(kept, self.height)

    def rename(self, mapping: Mapping[str, str]) -> Self:
        """Rename existing columns, keeping their order. Duplicate results raise SchemaError."""
        if not isinstance(mapping, Mapping):
            raise TypeError("rename requires a mapping")
        check_rename_names(self, mapping.items())
        columns = {mapping.get(name, name): column for name, column in self._columns.items()}
        if len(columns) != self.width:
            raise SchemaError("renaming produces duplicate column names")
        return self._from_columns(columns, self.height)

    def _slice_end(self, n: int, *, tail: bool) -> Self:
        check_slice_length(n)
        length = min(n, self.height)
        offset = self.height - length if tail else 0
        columns = {name: column.slice(offset, length) for name, column in self._columns.items()}
        return self._from_columns(columns, length)

    def head(self, n: int = 5) -> Self:
        """Return the first n rows, or every row when the frame is shorter."""
        return self._slice_end(n, tail=False)

    def tail(self, n: int = 5) -> Self:
        """Return the last n rows, or every row when the frame is shorter."""
        return self._slice_end(n, tail=True)

    def _subset(self, subset: Sequence[str] | None) -> tuple[Column, ...]:
        if subset is None:
            return tuple(self._columns.values())
        check_sequence(subset)
        return tuple(self._lookup(name) for name in subset)

    def unique(self, subset: Sequence[str] | None = None) -> Self:
        """Keep each key's first row. An empty subset makes all rows tie."""
        return self._take(distinct_indices(self._subset(subset), self.height))

    def drop_nulls(self, subset: Sequence[str] | None = None) -> Self:
        """Remove rows with a null in any subset column, or in any column when subset is None."""
        checks = [column for column in self._subset(subset) if column.null_count]
        if not checks:
            return self._from_columns(self._columns.copy(), self.height)
        return self._take([i for i in range(self.height) if all(c.validity.get(i) for c in checks)])

    def vstack(self, other: DataFrame) -> Self:
        """Append the rows of a frame with the same ordered names and dtypes."""
        if not isinstance(other, DataFrame):
            raise TypeError("other must be a DataFrame")
        if self.columns != other.columns or self.schema != other.schema:
            raise SchemaError("vstack requires matching ordered schemas")
        columns = {
            name: column.concat(other._columns[name]) for name, column in self._columns.items()
        }
        return self._from_columns(columns, self.height + other.height)

    def lazy(self) -> LazyFrame:
        """Start a deferred query over this frame without copying it."""
        from .lazy import LazyFrame

        return LazyFrame(self)

    def rows(self) -> list[tuple[CellValue, ...]]:
        """Return each row as a tuple of logical values in column order, with None for null."""
        return [
            tuple(column.get(i) for column in self._columns.values()) for i in range(self.height)
        ]

    def to_dicts(self) -> list[dict[str, CellValue]]:
        """Return each row as a dict from column name to logical value, with None for null."""
        return [
            {name: column.get(i) for name, column in self._columns.items()}
            for i in range(self.height)
        ]

    def equals(self, other: DataFrame, *, null_equal: bool = True) -> bool:
        """Compare shape, ordered column names, dtypes, and values.

        Paired NaNs compare equal, as do signed zeros. With null_equal=False, a frame
        containing nulls does not equal itself.
        """
        if not isinstance(other, DataFrame):
            raise TypeError("other must be a DataFrame")
        if type(null_equal) is not bool:
            raise TypeError("null_equal must be a bool")
        return (
            self.shape == other.shape
            and self.columns == other.columns
            and all(self[name].equals(other[name], null_equal=null_equal) for name in self._columns)
        )


def check_rename_names(frame: DataFrame, pairs: Iterable[tuple[str, str]]) -> None:
    """Check rename sources and destinations in execution order, as eager and lazy rename do."""
    for source, destination in pairs:
        frame._lookup(source)
        check_name(destination)


class GroupBy:
    """A grouping of a source frame, evaluated on each call to agg."""

    __slots__ = ("_frame", "_keys")

    def __init__(self, frame: DataFrame, keys: tuple[str | Expr, ...]) -> None:
        check_grouping_keys(keys)
        self._frame = frame
        self._keys = keys

    def agg(self, *exprs: Expr) -> DataFrame:
        """Reduce each group in first-occurrence order.

        Every expression must have an aggregate at its root, ignoring aliases. It is
        evaluated on its group's rows only, including nested reductions and windows, where
        a nested reduction is repeated on every row of the group. Nested over is rejected.
        """
        keys = self._frame._project(self._keys)
        reductions: dict[str, Aggregate] = {}
        for expr in exprs:
            if not isinstance(expr, Expr):
                raise TypeError("expected an aggregate expression")
            name = output_name(expr)
            root = root_aggregation(expr)
            if root is None:
                raise ShapeError("expected an aggregate at the root of the expression")
            if name in keys or name in reductions:
                raise SchemaError(f"duplicate output name: {name!r}")
            reductions[name] = root
        partition = Partition.from_keys(tuple(keys.values()), self._frame.height)
        columns = {name: column.take(partition.first_rows) for name, column in keys.items()}
        columns |= evaluate_grouped(reductions, self._frame._columns, partition)
        return DataFrame._from_columns(columns, len(partition.groups))
