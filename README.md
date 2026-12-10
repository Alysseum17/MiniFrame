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
same marker: read with `schema=df.schema, null_values=(null_value,)`. The writer takes one
`null_value` and the reader a sequence of `null_values`.

Both `write_csv` and `write_mf` write a temporary file in the destination directory and then
replace the destination atomically; they never write into an existing file. On POSIX the
directory's permissions govern replacement, so a mode-0444 file in a writable directory is
replaced and keeps mode 0444. A `PermissionError` from creating the temporary file or from the
replacement names the requested path and keeps the original error, with the temporary path, as
its `__cause__`. An empty path raises `FileNotFoundError` before any file is created.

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

`explain` prints the plan without evaluating it. It is a diagnostic description, not a
serialization format, and writes NaN and infinities as `float('nan')`, `float('inf')` and
`float('-inf')`. A LazyFrame has no `schema` or `columns`: use `query.collect().schema`, which
runs the query and can raise its deferred error.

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

## API contracts

- Cells and names use exact built-in types. Column names, Series names and String or Categorical
  cells must be `str`, not a subclass such as a `StrEnum` member. `fill_null` on Float64 needs
  `1.0`; `fill_null(1)` raises `SchemaError`, unlike Polars.
- Column values are any ordered iterable of supported built-in cells, including one-shot iterators
  and one-dimensional memoryviews. Values are never converted, so a NumPy array or a nullable pandas
  column raises `SchemaError`; pass `.tolist()` instead. Other memoryviews raise `TypeError`.
- A DataFrame is not a sequence: iteration, `in` and `len()` raise `TypeError`. Use `rows()`,
  `columns`, `height`, `width`, `shape` and `df[name]`. A frame keeps its height without columns,
  so `df.select().shape == (df.height, 0)`, while `DataFrame()` is `(0, 0)`.
- `select` and `with_columns` evaluate expressions from left to right and report the first
  failure. `group_by(...).agg` checks every expression's schema before computing any value.
- `DataFrame.join` takes a DataFrame. `LazyFrame.join` takes a LazyFrame or a DataFrame and checks
  the operand when the plan is built.

## Documentation

- [Design Document](docs/design-doc.md): API, semantics, storage, algorithms and testing strategy
- [MF1 format](docs/mf1-format.md): the binary file layout
- [Testing audit](docs/testing-audit.md): final coverage, mutation, fault-injection, benchmark and
  core-size evidence
- [Final mutation audit](docs/final-mutation-audit.md): all survivor classifications and focused
  detections
- [Mutation runbook](docs/mutation-runbook.md): the canonical 26-module scope and the authorized
  procedure for the next campaign
- [Injected bugs](docs/injected-bugs.md): the design faults and instructor sabotages
- [Feedback tracker](docs/FEEDBACK_TRACKER.md): the status of every midterm feedback item

## Status

The design document's MVP and both selected extensions, partitioned windows and LazyFrame, are
implemented and tested. Counted with cloc under the midterm Appendix A classification, the
algorithmic core has 3,557 lines, or 3,218 without the judgment files added since that count was made
(`docs/testing-audit.md`).

The [frozen mutation campaign](docs/testing-audit.md#final-frozen-mutation-campaign) ran 5,905
mutants across 23 modules at `276fd03afa3acf9b798d9e0be604035a2350ebc1`. Its strict score was
83.66%. The instructor-methodology figure was 96.33%, including 736 mutmut runner errors mapped
to timeout. All 217 survivors were reviewed. Focused regression checks detected all 40 identified
testing gaps in separate runs. The original campaign results are preserved. The submission suite passed
3,032 tests in the CI profile with 99.34% combined statement and branch coverage.

## Development

Use uv to set up Python 3.14 and install MiniFrame with its development dependencies.

```bash
uv sync --locked
```

These are the checks that CI runs. The coverage run fails below 90% (`fail_under` in
`pyproject.toml`) and uses the larger `ci` Hypothesis profile.

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy miniframe tests
HYPOTHESIS_PROFILE=ci uv run pytest --cov=miniframe --cov-branch
```

For a quicker local run use `uv run pytest`. Hypothesis uses the `dev` profile by default. Set
`HYPOTHESIS_PROFILE` to `ci` or `mutation` to select a different profile.

The `dev` and `ci` profiles generate random examples and print a `@reproduce_failure` blob for
every failure. CI restores the Hypothesis example database before pytest and saves it afterwards,
even after a test failure. The next compatible run therefore replays earlier counterexamples
first. A counterexample still becomes a committed `@example` or regression test. The `mutation`
profile is deterministic and uses no example database.

`[tool.mutmut]` in `pyproject.toml` is the canonical mutation scope: every package module except
the re-exporting `__init__.py` files and the exception declarations in `errors.py`, 26 modules in
all. CI does not run mutation testing. A campaign needs explicit approval and follows the
[runbook](docs/mutation-runbook.md).

Timing benchmarks live in `tests/benchmarks/` and are excluded from the default run. Run them
explicitly. The scale module runs the design document's scenarios on up to 1,000,000 rows and
takes about 25 minutes. Deterministic work-count checks in `tests/test_complexity.py` run with the
normal suite.

```bash
uv run pytest tests/benchmarks/test_runtime_benchmarks.py
uv run pytest -s tests/benchmarks/test_scale_benchmarks.py
```

Count the code lines of each module with `cloc --by-file miniframe`.
