from miniframe import (
    ColumnNotFoundError,
    ComputeError,
    CorruptedFileError,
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
