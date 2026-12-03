# MiniFrame

A lightweight columnar DataFrame engine built from scratch in Python 3.14, featuring a Polars-inspired API.

## Features

- Columnar storage with explicit null handling
- Immutable Series and DataFrame
- Joins, grouping, sorting, and partitioned window functions
- MF1 binary read and write
- CSV reading with type inference and explicit schemas

The CSV writer and LazyFrame are planned.

## Partitioned windows

```python
from miniframe import DataFrame, col

df = DataFrame({"k": ["x", "y", "x", "y", "x"], "a": [1, 10, 2, 20, 3]})
result = df.select(
    col("a").cum_sum().over("k").alias("running"),
    col("a").shift(1).over("k").alias("previous"),
    col("a").rolling_sum(2).over("k").alias("rolling"),
)

assert result.rows() == [(1, None, None), (10, None, None), (3, 1, 3), (30, 10, 30), (6, 2, 5)]
```

`over` supports cumulative and rolling operations, rank, shift, and root
aggregations. Keys can be column names or expressions. Each window sees only the
rows in its group, and the result follows the input row order.

## Reading CSV

```python
from miniframe import Categorical, read_csv

df = read_csv("orders.csv", schema={"city": Categorical}, null_values=("", "NA"))
```

`read_csv` accepts UTF-8 files with comma delimiters and a header record. Columns
outside the schema infer Int64, Float64, Boolean or String from all their values.
Unquoted null markers become null, and quoted fields are literal. Malformed quoting,
duplicate names and records of the wrong width raise errors.

## Documentation

- [Design Document](docs/design-doc.md)

## Status

In development. See the design document for the implementation status.

## Development

Use uv to set up Python 3.14 and install MiniFrame with its development dependencies.

```bash
uv sync
```

Run the tests, lint checks, formatting checks, and branch coverage report.

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run pytest --cov=miniframe --cov-branch
```

Hypothesis uses the `dev` profile by default. Set `HYPOTHESIS_PROFILE` to `ci` or
`mutation` to select a different profile.
