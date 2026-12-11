"""The mutation scope in pyproject.toml and the test-process settings for instrumented runs."""

import tomllib
from pathlib import Path

import pytest
from mutation_support import MUTATION_RECURSION_LIMIT, recursion_limit

import miniframe

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = Path(miniframe.__file__).resolve().parent
NOT_MUTATED = frozenset(
    {
        "miniframe/__init__.py",
        "miniframe/errors.py",
        "miniframe/io/__init__.py",
        "miniframe/kernels/__init__.py",
        "miniframe/lazy/__init__.py",
        "miniframe/ops/__init__.py",
    }
)
INSTRUCTOR_FINAL_SCOPE = frozenset(
    f"miniframe/{name}"
    for name in (
        "bitmap.py column.py dtype.py eval.py expr.py frame.py series.py io/_atomic.py"
        " io/_path.py io/csv_io.py io/mf_format.py kernels/aggregate.py kernels/arithmetic.py"
        " kernels/cast.py kernels/compare.py kernels/logic.py lazy/explain.py lazy/frame.py"
        " lazy/optimizer.py lazy/plan.py lazy/schema.py ops/groupby.py ops/join.py ops/sort.py"
        " ops/window.py"
    ).split()
)


def mutmut_config() -> dict[str, list[str]]:
    with (ROOT / "pyproject.toml").open("rb") as file:
        config: dict[str, list[str]] = tomllib.load(file)["tool"]["mutmut"]
    return config


def test_mutation_scope_is_every_module_except_exports_and_exception_declarations() -> None:
    scope = mutmut_config()["only_mutate"]
    package = {
        f"miniframe/{path.relative_to(PACKAGE).as_posix()}" for path in PACKAGE.rglob("*.py")
    }
    assert len(scope) == len(set(scope))
    assert NOT_MUTATED <= package
    assert set(scope) == package - NOT_MUTATED
    assert INSTRUCTOR_FINAL_SCOPE <= set(scope)
    assert "miniframe/expr_schema.py" in scope


def test_mutation_runs_copy_documents_and_select_the_whole_test_directory() -> None:
    config = mutmut_config()
    assert config["source_paths"] == ["miniframe/"]
    assert config["pytest_add_cli_args_test_selection"] == ["tests/"]
    assert "docs" in config["also_copy"]


@pytest.mark.parametrize(
    "marker", ["", "stats", "fail", "list_all_tests", "miniframe.ops.sort.x_argsort__mutmut_1"]
)
def test_every_mutmut_marker_value_raises_the_recursion_limit(marker: str) -> None:
    environ = {"MUTANT_UNDER_TEST": marker}
    assert recursion_limit(environ, 1000) == MUTATION_RECURSION_LIMIT
    assert recursion_limit(environ, 2 * MUTATION_RECURSION_LIMIT) == 2 * MUTATION_RECURSION_LIMIT


def test_ordinary_runs_keep_their_recursion_limit() -> None:
    assert recursion_limit({}, 1000) == 1000
    assert recursion_limit({"MUTMUT_DEPENDENCY_DEPTH": "-1"}, 1234) == 1234
