"""Count MiniFrame's Python instructions in one synchronous operation on CPython 3.14."""

import sys
from collections.abc import Callable
from functools import cache
from pathlib import Path
from threading import get_ident
from types import CodeType

import miniframe

_PACKAGE = Path(miniframe.__path__[0]).resolve()


def _claim_tool(name: str) -> int:
    for tool_id in (3, 4, 0, 1, 2, 5):
        try:
            sys.monitoring.use_tool_id(tool_id, name)
        except ValueError:
            continue
        return tool_id
    raise RuntimeError("no free sys.monitoring tool ID for instruction measurement")


def measure_instructions[T](operation: Callable[[], T]) -> tuple[T, int]:
    """Return the result and package instructions executed by the calling thread.

    Classify each filename once per measurement. Other Python code and native work
    are outside the count, even when the operation calls into them.
    """
    monitoring = sys.monitoring
    event = monitoring.events.INSTRUCTION
    thread = get_ident()
    count = 0

    @cache
    def in_package(filename: str) -> bool:
        path = Path(filename)
        return path.is_absolute() and path.resolve().is_relative_to(_PACKAGE)

    def instruction(code: CodeType, offset: int) -> None:
        nonlocal count
        if in_package(code.co_filename) and get_ident() == thread:
            count += 1

    tool = _claim_tool("miniframe-instructions")
    try:
        monitoring.register_callback(tool, event, instruction)
        monitoring.set_events(tool, event)
        result = operation()
    finally:
        monitoring.free_tool_id(tool)
    return result, count
