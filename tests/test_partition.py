from collections.abc import Sequence
from itertools import chain
from math import copysign, isnan, nan

import pytest
from helpers import number
from hypothesis import example, given, settings
from hypothesis import strategies as st
from strategies import FLOAT_EDGES, sized_lists

from miniframe import Categorical, CellValue, DType, Float64, Int64, ShapeError, String
from miniframe.column import Column
from miniframe.ops.groupby import Partition


def key_token(row: tuple[CellValue, ...]) -> tuple[object, ...]:
    return tuple("NaN" if isinstance(x, float) and isnan(x) else x for x in row)


def partition_of(rows: Sequence[tuple[CellValue, ...]], dtypes: tuple[DType, ...]) -> Partition:
    keys = [Column([row[i] for row in rows], dtype) for i, dtype in enumerate(dtypes)]
    return Partition.from_keys(keys, len(rows))


def test_interleaved_groups_are_numbered_by_first_occurrence() -> None:
    partition = partition_of([("b",), ("a",), ("b",), (None,), ("a",), ("b",)], (String,))
    assert partition.group_ids == (0, 1, 0, 2, 1, 0)
    assert partition.groups == ((0, 2, 5), (1, 4), (3,))
    assert partition.first_rows == (0, 1, 3)
    assert partition.height == 6


def test_null_nan_and_signed_zero_keys_each_form_one_group() -> None:
    keys = [(nan,), (None,), (-0.0,), (float("nan"),), (0.0,), (None,)]
    assert partition_of(keys, (Float64,)).groups == ((0, 3), (1, 5), (2, 4))


def test_composite_keys_differ_when_any_component_differs() -> None:
    keys = [("x", 1), ("x", None), ("y", 1), ("x", 1), (None, None), ("x", None)]
    assert partition_of(keys, (Categorical, Int64)).groups == ((0, 3), (1, 5), (2,), (4,))


def test_empty_input_has_no_groups() -> None:
    partition = partition_of([], (Int64, String))
    assert partition == Partition((), ())
    assert partition.first_rows == ()
    assert partition.height == 0


@pytest.mark.parametrize(
    ("keys", "height"),
    [
        pytest.param([], 0, id="no-keys"),
        pytest.param([], 3, id="no-keys-for-rows"),
        pytest.param([Column([1], Int64)], 0, id="key-too-long"),
        pytest.param([Column([1, 2], Int64), Column([1], Int64)], 2, id="second-key-too-short"),
    ],
)
def test_keys_must_match_the_height(keys: list[Column], height: int) -> None:
    with pytest.raises(
        ShapeError, match="^a partition requires grouping keys of the frame height$"
    ):
        Partition.from_keys(keys, height)


SCATTERED = Partition.from_keys([Column([1, 2, 1], Int64)], 3)


def test_scatter_restores_group_results_to_input_order() -> None:
    result = SCATTERED.scatter([Column([10, None], Int64), Column([20], Int64)])
    assert result.dtype is Int64
    assert result.to_list() == [10, 20, None]


@pytest.mark.parametrize(
    ("results", "error", "message"),
    [
        pytest.param(
            [Column([10], Int64), Column([20], Int64)],
            ShapeError,
            "partitioned window must return one value per group row",
            id="short-group-result",
        ),
        pytest.param(
            [Column([10, 30], Int64), Column([2.0], Float64)],
            ShapeError,
            "partitioned window must return the same dtype for every group",
            id="mixed-dtypes",
        ),
        pytest.param(
            [Column([10, 30], Int64)],
            ValueError,
            "zip() argument 2 is shorter than argument 1",
            id="missing-group-result",
        ),
        pytest.param(
            [Column([10, 30], Int64), Column([20], Int64), Column([40], Int64)],
            ValueError,
            "zip() argument 2 is longer than argument 1",
            id="extra-group-result",
        ),
    ],
)
def test_scatter_fails_instead_of_misplacing_mismatched_results(
    results: list[Column], error: type[Exception], message: str
) -> None:
    with pytest.raises(error) as failure:
        SCATTERED.scatter(results)
    assert type(failure.value) is error
    assert str(failure.value) == message


def test_scatter_without_groups_has_no_result_dtype() -> None:
    with pytest.raises(ShapeError, match="^scatter requires at least one group$"):
        Partition.from_keys([Column([], Int64)], 0).scatter([])


def test_broadcast_repeats_each_group_value_at_its_rows() -> None:
    partition = partition_of([("b",), ("a",), ("b",)], (String,))
    result = partition.broadcast(Column([-0.0, None], Float64))
    assert result.to_list() == [-0.0, None, -0.0]
    assert copysign(1, number(result.get(0))) == -1


@settings(deadline=None)
@given(
    sized_lists(
        st.tuples(st.sampled_from([None, *FLOAT_EDGES]), st.sampled_from([None, "", "a", "猫"])),
        30,
    )
)
@example(rows=[(nan, "猫"), (-0.0, ""), (0.0, ""), (None, None), (1.0, None)] * 6)
def test_partition_invariants(rows: list[tuple[CellValue, ...]]) -> None:
    partition = partition_of(rows, (Float64, String))
    tokens = list(map(key_token, rows))
    order = list(dict.fromkeys(tokens))
    assert partition.group_ids == tuple(order.index(token) for token in tokens)
    assert partition.groups == tuple(
        tuple(row for row, token in enumerate(tokens) if token == key) for key in order
    )
    assert sorted(chain.from_iterable(partition.groups)) == list(range(len(rows)))
    assert partition.first_rows == tuple(tokens.index(key) for key in order)
    assert partition.first_rows == tuple(sorted(partition.first_rows))
