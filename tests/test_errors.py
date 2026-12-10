import miniframe as mf
import miniframe.column
import miniframe.errors
from miniframe import (
    ColumnNotFoundError,
    ComputeError,
    CorruptedFileError,
    InvariantViolation,
    MiniFrameError,
    SchemaError,
    ShapeError,
)


def test_exception_hierarchy() -> None:
    assert MiniFrameError.__bases__ == (Exception,)
    assert ColumnNotFoundError.__bases__ == (SchemaError,)

    direct_subclasses = (
        SchemaError,
        ShapeError,
        ComputeError,
        CorruptedFileError,
    )

    for error_type in direct_subclasses:
        assert error_type.__bases__ == (MiniFrameError,)


def test_invariant_violation_is_an_internal_exception_outside_the_library_hierarchy() -> None:
    assert InvariantViolation.__bases__ == (Exception,)
    assert not issubclass(InvariantViolation, (MiniFrameError, AssertionError))


def test_invariant_violation_has_one_class_at_every_import_path() -> None:
    assert InvariantViolation.__module__ == "miniframe.errors"
    assert mf.InvariantViolation is miniframe.errors.InvariantViolation
    assert miniframe.column.InvariantViolation is InvariantViolation


def test_package_root_exports_only_the_public_api() -> None:
    assert sorted(mf.__all__) == [
        "Boolean",
        "Categorical",
        "CellValue",
        "ColumnNotFoundError",
        "ComputeError",
        "CorruptedFileError",
        "DType",
        "DataFrame",
        "Expr",
        "Float64",
        "GroupBy",
        "Int64",
        "InvariantViolation",
        "LazyFrame",
        "LazyGroupBy",
        "MiniFrameError",
        "SchemaError",
        "Series",
        "ShapeError",
        "String",
        "col",
        "lit",
        "read_csv",
        "read_mf",
        "write_csv",
        "write_mf",
    ]
    assert all(hasattr(mf, name) for name in mf.__all__)
    internal = ("Binary", "LiteralExpr", "ColumnRef", "Storage", "StringStorage", "distinct_key")
    assert [name for name in internal if hasattr(mf, name)] == []
