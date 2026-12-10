class MiniFrameError(Exception):
    """Base exception for MiniFrame."""


class SchemaError(MiniFrameError):
    """Incompatible schema or types, or duplicate column names."""


class ColumnNotFoundError(SchemaError):
    """Reference to a column that does not exist."""


class ShapeError(MiniFrameError):
    """Incompatible dimensions or lengths."""


class ComputeError(MiniFrameError):
    """Computation failure, including overflow and invalid casts."""


class CorruptedFileError(MiniFrameError):
    """Malformed or corrupted MF1 file."""


class InvariantViolation(Exception):
    """Physical column storage violates its representation contract.

    This is an internal consistency failure, not a user-input category, so it derives from
    Exception rather than MiniFrameError. The MF1 reader reports it as CorruptedFileError and
    the MF1 writer as SchemaError, each with the violation as the cause.
    """
