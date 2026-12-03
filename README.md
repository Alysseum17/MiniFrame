# MiniFrame

A lightweight columnar DataFrame engine built from scratch in Python 3.14, featuring a Polars-inspired API.

## Features

- Columnar storage with explicit null handling
- Immutable Series and DataFrame
- Joins, grouping, sorting, and partitioned window functions
- MF1 binary read and write
- CSV reading with type inference and explicit schemas, and atomic CSV writing
- Deferred queries with LazyFrame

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

## Writing CSV

```python
from miniframe import DataFrame, read_csv, write_csv

df = DataFrame({"city": ["Kyiv", "NA", None], "sales": [1.5, None, -0.0]})
write_csv(df, "sales.csv", null_value="NA")
restored = read_csv("sales.csv", schema=df.schema, null_values=("NA",))

assert restored.rows() == df.rows()
```

`write_csv` writes nulls as the unquoted `null_value` and quotes empty strings and values
spelled like it. CSV stores no dtypes, so an exact round trip needs the full schema and the
same marker. The destination is replaced atomically.

## Lazy queries

```python
from miniframe import DataFrame, col, lit

orders = DataFrame({"city": ["Kyiv", "Lviv", "Kyiv"], "sales": [10, 20, 30]})
query = (
    orders.lazy()
    .filter(col("sales") > 15)
    .with_columns((col("sales") * 2).alias("double"))
    .select("city", "double")
)

print(query.explain())
assert query.collect().rows() == [("Lviv", 40), ("Kyiv", 60)]
```

`explain` prints the plan without evaluating it.

```text
SELECT ['city', 'double']
  WITH_COLUMNS [(col('sales') * lit(2)).alias('double')]
    FILTER [(col('sales') > lit(15))]
      SOURCE ['city': String, 'sales': Int64] rows=3
```

`collect` runs the plan through the DataFrame methods each time it is called. By default the
plan is optimized first. Constant expressions are folded, filters that cannot fail are merged
and moved towards the sources, and columns no later operation needs are dropped early. The
result or the error is the same with `optimize=False`.

```python
filtered = orders.lazy().filter(col("sales") > lit(5) * 3).filter(col("city") != "Lviv")

print(filtered.explain(optimize=False))
print(filtered.explain(optimize=True))
```

```text
FILTER [(col('city') != lit('Lviv'))]
  FILTER [(col('sales') > (lit(5) * lit(3)))]
    SOURCE ['city': String, 'sales': Int64] rows=3

FILTER [((col('sales') > lit(15)) & (col('city') != lit('Lviv')))]
  SOURCE ['city': String, 'sales': Int64] rows=3
```

Here the filter moves below the renaming `select`, and the unused `note` column is dropped
before filtering.

```python
items = DataFrame({"id": [1, 2], "amount": [10, 20], "note": ["a", "b"]})
pushed = items.lazy().select("id", col("amount").alias("total")).filter(col("total") > 15)

print(pushed.explain(optimize=False))
print(pushed.explain(optimize=True))
```

```text
FILTER [(col('total') > lit(15))]
  SELECT ['id', col('amount').alias('total')]
    SOURCE ['id': Int64, 'amount': Int64, 'note': String] rows=2

SELECT ['id', col('amount').alias('total')]
  FILTER [(col('amount') > lit(15))]
    SELECT ['id', 'amount']
      SOURCE ['id': Int64, 'amount': Int64, 'note': String] rows=2
```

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
