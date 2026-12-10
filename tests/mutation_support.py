"""Test-process settings for runs under mutmut's instrumentation."""

from collections.abc import Mapping

MUTATION_MARKER = "MUTANT_UNDER_TEST"
MUTATION_RECURSION_LIMIT = 4000


def recursion_limit(environ: Mapping[str, str], current: int) -> int:
    """Return the recursion limit a test process should use.

    mutmut 3.8.1 sets MUTANT_UNDER_TEST before every pytest session it starts: "" for the
    clean run, "fail", "stats", "list_all_tests", or a mutant name in a forked worker. Its
    trampolines add a frame to every instrumented call, so the variable's presence, not its
    value, selects the larger limit. Ordinary runs and higher limits are unchanged.
    """
    if MUTATION_MARKER in environ:
        return max(current, MUTATION_RECURSION_LIMIT)
    return current
