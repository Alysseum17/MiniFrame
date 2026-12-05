from collections.abc import Callable
from math import inf, nan
from pathlib import Path

import pytest
from strategies import frame_snapshot

import miniframe as mf
from miniframe import column


def test_literal_window_uses_first_referenced_column_name() -> None:
    df = mf.DataFrame({"key": ["a", "a", "b"]})
    window = mf.lit(1).sum().over(mf.lit(True), "key")
    assert df.select(window).to_dicts() == [{"key": 2}, {"key": 2}, {"key": 1}]
    with pytest.raises(mf.SchemaError, match="^duplicate output name: 'key'$"):
        df.select("key", window)
    assert df.select(mf.lit(1).sum().over(mf.lit(True))).columns == ["literal"]


def production_pipeline(directory: Path) -> list[mf.DataFrame]:
    frame = mf.DataFrame(
        {
            "k": ["b", None, "a", "b", "a", None],
            "i": [3, None, -(2**63), 7, 0, 2],
            "f": [-0.0, nan, None, inf, 1.5, -2.5],
            "s": ["é", "", None, "🙂", "a", "b"],
            "b": [True, None, False, True, None, False],
        },
        schema={"k": mf.Categorical},
    )
    keys = mf.DataFrame({"k": ["a", "b", "c"], "w": [10, None, 30]}, schema={"k": mf.Categorical})
    mf.write_mf(frame, directory / "frame.mf")
    mf.write_csv(frame.drop("k"), directory / "frame.csv")
    schema = {name: dtype for name, dtype in frame.schema.items() if name != "k"}
    return [
        frame,
        frame.filter(mf.col("b") | mf.col("i").is_null()),
        frame.sort(["k", "f"], descending=[True, False], nulls_last=True),
        frame.join(keys, on="k", how="full"),
        frame.group_by("k").agg(
            mf.col("i").sum(),
            mf.col("f").max(),
            mf.col("s").n_unique(),
            mf.col("f").var().alias("v"),
        ),
        frame.select(
            mf.col("i").cum_sum().over("k").alias("c"),
            mf.col("f").rolling_mean(2, 1).alias("r"),
            mf.col("s").rank("dense").alias("d"),
            mf.col("i").cast(mf.Float64).fill_null(0.5).alias("x"),
        ),
        frame.unique(["k"]).vstack(frame.tail(2)).head(3),
        mf.read_mf(directory / "frame.mf"),
        mf.read_csv(directory / "frame.csv", schema=schema),
    ]


def test_results_do_not_depend_on_debug_invariant_checks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    results: dict[bool, list[tuple[object, ...]]] = {}
    for debug in (True, False):
        monkeypatch.setattr(column, "DEBUG_INVARIANTS", debug)
        directory = tmp_path / str(debug)
        directory.mkdir()
        results[debug] = [frame_snapshot(frame) for frame in production_pipeline(directory)]
        with pytest.raises(mf.ComputeError, match="^Int64 overflow$"):
            mf.DataFrame({"i": [2**62, 2**62]}).select(mf.col("i").sum())
    assert results[False] == results[True]


@pytest.mark.parametrize(
    "build",
    [
        pytest.param(
            lambda lf, other: lf.drop("missing").join(other, on="k").select("k"),
            id="invalid-left-input",
        ),
        pytest.param(
            lambda lf, other: lf.join(other.drop("missing"), on="k").filter(mf.col("b") > 1),
            id="invalid-right-input",
        ),
    ],
)
def test_optimizer_keeps_the_error_of_a_join_over_an_invalid_input(
    build: Callable[[mf.LazyFrame, mf.LazyFrame], mf.LazyFrame],
) -> None:
    left = mf.DataFrame({"k": [1, 2, 3], "a": [1, 2, 3]}).lazy()
    right = mf.DataFrame({"k": [1, 2], "b": [5, 6]}).lazy()
    query = build(left, right)
    for optimize in (True, False):
        with pytest.raises(mf.ColumnNotFoundError, match="^column not found: 'missing'$"):
            query.collect(optimize=optimize)
