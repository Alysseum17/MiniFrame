# MiniFrame feedback tracker

This document tracks every finding of the midterm report for graded commit `c74832d`, including appendices A to D. It is updated in every feedback patch. Section numbers such as §4.A refer to that report. "Design" refers to `design-doc.md`.

The report was available in full, and the tree of the starting commit `63d9dc8` is identical to `c74832d`, so its line references applied unchanged.

## Conventions

| Status | Meaning |
|---|---|
| TODO | No work has been done. |
| IN PROGRESS | Work has started and nothing can be verified yet. |
| DONE | Implementation and the required verification are both complete. |
| PARTIAL | A verified part is complete and the rest is stated in the evidence. |
| DEFERRED | Accepted, but postponed by an explicit decision. |
| NOT APPLICABLE | Outside the selected scope, or the finding no longer applies. |

| Priority | Meaning |
|---|---|
| P0 defect | Bug confirmed by the instructor. |
| P1 required | Needed to complete the final submission. |
| P1 selected extension | Part of the chosen scope extension. |
| P2 recommended | Engineering recommendation. |
| P3 optional | Suggested as an option only. |
| P4 alternative | Extension that was offered and not selected. |

Overlapping findings point to the item that carries the work ("See ..."). The Commit column stays "pending" until the manual commit.

## Progress summary

| Measure | Value |
|---|---|
| Total actionable items | 182 |
| DONE | 178 |
| PARTIAL | 1 |
| Outstanding (TODO and IN PROGRESS) | 0 |
| DEFERRED | 0 |
| NOT APPLICABLE | 3 |
| Algorithmic core, Appendix A with the instructor's judgment files only (cloc 2.10) | 3,218 |
| Algorithmic core, Appendix A with all judgment files (cloc 2.10) | 3,557 |
| Remaining deficit to 3,000 | 0 |

Items by priority: P0 defect 5, P1 required 100, P1 selected extension 11, P2 recommended 63, P3 optional 1, P4 alternative 2.

## Measurements

### Instructor baseline (historical, commit `c74832d`)

| Measure | Value |
|---|---|
| Recognized algorithmic core | 2,326 LOC |
| Required algorithmic core | at least 3,000 LOC |
| Initial deficit | 674 LOC |
| Production code | 2,573 LOC |
| Test code | 5,015 LOC |
| Tests | 1,088 passed |
| Statement coverage | 2,260/2,260 |
| Branch coverage | 860/862 |
| Mutation score, configured modules | 89.1% |
| Mutation score, configured modules, without verified equivalents | 92.0% |
| Mutation score, other core modules | 89.7% |
| Sabotages detected | 15/18 |

### Local measurements (patch 01, commit `a20e240`, not verified by the instructor)

| Measure | Value |
|---|---|
| Algorithmic core, estimate | 2,371 LOC |
| Production code, cloc 2.10 | 2,618 LOC (+45) |
| Test code, cloc 2.10 | 5,804 LOC (+789) |
| Tests, dev profile | 1,292 passed |
| Tests, ci profile | 1,292 passed |
| Statement coverage, dev profile | 2,292/2,292 |
| Branch coverage, dev profile | 854/856, the same two `dtype.py` arcs as before |
| Full mutation score | not measured |

The core estimate adds the per-file cloc change of the files appendix A counts to the instructor's 2,326: `eval.py` +39, `groupby.py` +20, `expr.py` +6, `frame.py` +1, `window.py` -21. Files with no change keep the instructor's figure.

Under the ci profile `ops/join.py:82` is missed by the derandomized join property. This also happens with the code of `c74832d`.

Timings on 20,000 rows, five interleaved process pairs, seven calls each, median of per-process minimums in milliseconds. The last four rows had wrong results before the patch.

| Workload | Before | After | Ratio |
|---|---|---|---|
| agg sum, 8 groups | 67.31 | 51.64 | 0.77 |
| agg sum, 2,000 groups | 78.23 | 58.41 | 0.75 |
| agg of five, 8 groups | 279.81 | 220.47 | 0.79 |
| agg of five, 2,000 groups | 316.75 | 252.35 | 0.80 |
| agg sum, composite key | 94.59 | 77.04 | 0.81 |
| over sum, 8 groups | 87.12 | 80.17 | 0.92 |
| over sum, 2,000 groups | 91.85 | 89.69 | 0.98 |
| agg cum_sum.max, 8 groups | 108.80 | 103.73 | 0.95 |
| agg cum_sum.max, 2,000 groups | 110.83 | 163.51 | 1.48 |
| agg centred sum, 2,000 groups | 113.54 | 199.12 | 1.75 |
| over shift.sum, 2,000 groups | 126.10 | 190.65 | 1.51 |

Peak traced memory on the same rows grew from 5 to 1,256 KiB (agg, 8 groups), 690 to 1,838 KiB (agg, 2,000 groups), 363 to 1,257 KiB (over, 8 groups) and 595 to 1,485 KiB (over, 2,000 groups). The partition's row indices cause the growth.

### Patch 01 validation

| Command | Result |
|---|---|
| `uv run ruff check .` | passed |
| `uv run ruff format --check .` | fails only on an untracked copy of the instructor report, whose Python samples are not formatted. All other files pass. |
| `uv run pytest tests/test_groupby.py tests/test_window.py tests/test_expr.py tests/test_eval.py -q` | 387 passed |
| `uv run pytest -q` | 1,292 passed |
| `HYPOTHESIS_PROFILE=ci uv run pytest -q` | 1,292 passed |
| `HYPOTHESIS_PROFILE=ci uv run pytest -q tests/test_partition.py tests/test_grouped_context.py` | 200 passed |
| `git diff --check` | passed |
| Opt-in benchmarks | 24 passed |
| H1 tests on the code of `c74832d` | 3 failed, as intended |
| Ten injected faults in the grouped evaluation | 10 detected |

### Patch 02 validation

Patch 02 was committed as `f3350aa` on top of `a20e240`. Commands used Python 3.14.10 through uv, with `UV_CACHE_DIR=/tmp/miniframe-uv` because the default cache directory was read-only.

| Command or check | Result |
|---|---|
| `uv run ruff check .` | passed |
| `uv run ruff format --check .` | 56 files already formatted |
| `uv run pytest tests/test_aggregate.py tests/test_series.py tests/test_eval.py tests/test_groupby.py tests/test_window.py tests/test_grouped_context.py tests/test_partition.py tests/test_reduction_contract.py -q` | 781 passed |
| `uv run pytest -q` | 1,432 passed |
| `HYPOTHESIS_PROFILE=ci uv run pytest -q tests/test_reduction_contract.py tests/test_grouped_context.py tests/test_partition.py` | 337 passed, including PP-2, PP-3 and PP-1 grouped-context and path-equivalence checks |
| `uv run pytest -q tests/benchmarks/test_complexity.py` | 24 passed |
| `git diff --check` | passed |
| H2 (all six permutations) | 2 failed with `Int64 overflow` and 4 passed on an archived `a20e240` tree. All 6 passed after the fix. |
| Pinned external oracles | Polars 2.1.0 regression tests cover NaN max, finite cancellation and std before rounding. DuckDB 2.0.0 probes confirmed both H2 orders, NaN max and Float64 cancellation. |

Controlled faults ran in separate scratch copies using `HYPOTHESIS_PROFILE=mutation` and focused pytest selections. Each listed failure was observed with its fault enabled.

| Fault | Tests failing |
|---|---:|
| Missing final Int64 range check | 1 |
| Restored prefix check in the shared integer accumulator | 2 |
| Boolean allowed for mean, var and std | 12 |
| Welford precision reduced to 28 digits | 10 |
| Naive Float64 sum-of-squares sample moments | 30 |
| Last tied extreme replaces the first | 4 |
| Numeric validation admits rolling String and Categorical operands | 4 |
| Departing NaN or infinity remains in the rolling accumulator | 7 |

Coverage and the full mutation score remain unmeasured for Patch 02. The existing `test_large_windows` bounds column reads for all four rolling operations. The more specific work counters in CPX-03 remain open.

### Local measurements (patch 02, commit `f3350aa`)

`cloc 2.10 --by-file` measured 2,551 production code lines versus 2,618 in Patch 01. The Appendix A estimate counts the same files and subtracts the unchanged sort-merge oracle (49 lines), Series facade (156), exports and error declarations (42). This gives 2,304 recognized core lines locally, 67 fewer than Patch 01 and 696 short of 3,000. The instructor's historical baseline remains 2,326. The per-file core changes were aggregate +109, eval −13, groupby −118 and window −45.

Local timings used 20,000 non-null rows, eight groups and a rolling width of 256 with minimum one observation. The table reports milliseconds per call on Python 3.14.10. Three alternating before/after process pairs each warmed up once and took the median of five batches of three calls. Each column reports the median across its three processes.

| Workload | Before | After | Ratio |
|---|---:|---:|---:|
| Series Int64 sum | 2.45 | 0.67 | 0.27 |
| Series Int64 mean | 0.72 | 0.64 | 0.89 |
| Series Float64 sum | 7.81 | 10.20 | 1.31 |
| Series Float64 mean | 7.44 | 10.03 | 1.35 |
| Series Float64 variance | 43.07 | 42.35 | 0.98 |
| Row-local grouped Int64 sum | 41.83 | 40.35 | 0.96 |
| Group-local sum of values centered on the group mean | 74.42 | 77.55 | 1.04 |
| Aggregated Int64 sum over | 64.94 | 63.50 | 0.98 |
| Cumulative Int64 sum | 30.72 | 31.13 | 1.01 |
| Rolling Int64 sum | 64.32 | 46.00 | 0.72 |
| Rolling Int64 min | 79.01 | 79.07 | 1.00 |

The standalone Float64 total scans were 31–35% slower. The shared state handles a logical cell per call and updates counts for reversibility. The old dense scans passed raw finite values directly to a total and used metadata for the mean divisor. Welford enters its Decimal context once per batch, retaining comparable variance performance. At 2,048 and 4,096 rows the opt-in median times were 6.04 and 12.31 ms for rolling sum, and 10.58 and 21.81 ms for rolling min at width 256. These timings and the read bounds are evidence for the existing linear algorithms.

### Patch 03 validation

Patch 03 was committed as `ff7a815` on top of `f3350aa`. All five supported dtypes can be ordered within their existing comparison compatibility groups. The comparison kernel and ReductionSpec use the existing algorithms for Boolean, with no separate Boolean ordering branch.

| Command or check | Result |
|---|---|
| `uv run ruff check .` | passed |
| `uv run ruff format --check .` | 56 files already formatted |
| `uv run pytest -q` | 1,462 passed |
| `uv run pytest -q tests/test_window.py -k h4` | 8 passed. The same eight cases failed against the Patch 02 implementation. |
| `uv run pytest -q tests/test_window.py -k 'h4 or boolean'` | 47 passed |
| `HYPOTHESIS_PROFILE=ci uv run pytest -q tests/test_reduction_contract.py -k 'test_pp3_reduction_contract and Boolean'` | 11 passed |
| `git diff --check` | passed |

The unchanged Appendix A classification applied to 2,546 production code lines measured by cloc 2.10 gives a local estimate of 2,299 core lines, five fewer than Patch 02.

### Patch 04 validation

Patch 04 was committed as `abec4ac` on top of `ff7a815`. `Series` and `DataFrame` build columns through one `series._build_column`, which rejects sets, text, bytes and non-iterable values.

| Command or check | Result |
|---|---|
| `uv run ruff check .` | passed |
| `uv run ruff format --check .` | 56 files already formatted |
| `uv run pytest -q` | 1,637 passed |
| `uv run pytest -q tests/test_frame.py -k h5` | 6 passed. The same six cases failed on `ff7a815`. |
| `git diff --check` | passed |

No CI-profile, coverage, mutation or benchmark run was made. cloc 2.10 counts 257 code lines in `frame.py`, two fewer than Patch 03. `series.py` stays outside the core.

### Patch 05 validation

Patch 05 was committed as `5df4722` on top of `abec4ac`. `write_mf` creates its temporary file exclusively with the ordinary creation mode, and keeps the permission bits of a regular file that it replaces.

| Command or check | Result |
|---|---|
| `uv run ruff check .` | passed |
| `uv run ruff format --check .` | 56 files already formatted |
| `uv run pytest -q` | 1,657 passed |
| `uv run pytest -q tests/test_mf_format.py` | 91 passed |
| H3 as written in the report, run from a scratch file | failed on `abec4ac`, passes now |
| `git diff --check` | passed |

No CI-profile, coverage, mutation or benchmark run was made. Permission tests ran on Linux only, and the branch without POSIX permissions is checked by a patched flag. cloc 2.10 counts 308 code lines in `mf_format.py`, 26 more than before.

### Patch 06 validation

Patch 06 was committed as `0e82e4d` on top of `5df4722`. On that revision the new reader and writer regression cases both failed. They now preserve the injected assertion object. A separate `uv run python -O` probe rejected a Float64 buffer supplied for Int64.

Of 31 named production `typing.cast` calls on Patch 05, four directly asserted the type of physical storage. Patch 06 has zero such casts. The remaining 27 narrow dtype-validated logical scalars and iterators, aggregate operation results and state, expression results, or join indices. MF1 uses `memoryview.cast("B")` for byte views.

| Command | Result |
|---|---|
| `uv run ruff check .` | passed |
| `uv run ruff format --check .` | 56 files already formatted |
| `uv run mypy miniframe tests/test_column.py tests/strategies.py` | passed, 24 files |
| `uv run mypy miniframe tests` | 248 errors in 22 test files, 51 files checked. Baseline: 47 package and 483 test diagnostics. |
| `uv run pytest -q` | 1,673 passed in 73.39 s, dev profile with construction checks |
| `git diff --check` | passed |

The four method-specific mypy override suppressions preserve vector and expression equality results despite the boolean return type of `object.__eq__` and `object.__ne__`. The PyArrow test oracle lacks typing metadata in the locked release. Only its imports receive the missing-stubs exception. Remaining test diagnostics include deliberate invalid API calls, heterogeneous test tables and nullable oracle values.

Local core estimate: 2,323 + 68 = 2,391 using cloc 2.10 changes against Patch 05. The net changes counted are column +62, arithmetic +4, comparisons +5, logic −1 and MF1 −2. The join import used only by the sort-merge oracle is outside the core estimate.

### Patch 07 validation

Patch 07 was committed as `18ab6fe` on top of `0e82e4d`. The decoder works directly on seekable streams. The file adapter owns file opening, size lookup and closure. Filesystem errors propagate with their original details. The required physical invariant check and its exception chaining remain in the decoder.

| Command | Result |
|---|---|
| `uv run pytest -q tests/test_mf_format.py` | 115 passed |
| `uv run pytest -q tests/test_mf_format.py -k every_prefix_and_byte_replacement --durations=1` | 0.99 s call time through files on Patch 06, 0.39 s through BytesIO on Patch 07. The same prefixes and byte replacements were tested. |
| `uv run ruff check .` | passed |
| `uv run ruff format --check .` | 56 files already formatted |
| `uv run mypy miniframe tests/test_column.py tests/strategies.py` | passed, 24 files |
| Same mypy command plus `tests/test_mf_format.py` | passed, 25 files |
| `uv run pytest -q` | 1,692 passed in 72.68 s under the default dev profile |
| `git diff --check` | passed |

The exhaustive reader sweep is included in mutmut. No mutation or CI-profile run was made. cloc 2.10 counts 318 code lines in `mf_format.py`, up 12, for an updated local core estimate of 2,403.

### Patch 08 validation

Patch 08 was committed as `d94c561` on top of `18ab6fe`. PP5 observes the concrete write stages on real temporary files. Short writes fail before replacement, and a secondary close or unlink error appears on the original exception as a note. The missing-parent error identifies the requested destination.

| Command | Result |
|---|---|
| `uv run pytest -q tests/test_mf_format.py` | 181 passed |
| `uv run ruff check .` | passed |
| `uv run ruff format --check .` | 56 files already formatted |
| `uv run mypy miniframe tests/test_column.py tests/strategies.py tests/test_mf_format.py` | passed, 25 files |
| `uv run pytest -q` | 1,758 passed in 73.63 s under the default dev profile |
| `git diff --check` | passed |

Boundary fixtures exercise all nine historical MUT-05 scenarios and cumulative accounting for MUT-06. Neither mutation verification nor a CI-profile run was performed. cloc 2.10 counts 333 code lines in `mf_format.py`, up 15, for a local core estimate of 2,418.

### Patch 09 validation

Patch 09 was committed as `bc6fd0c` on top of `d94c561`. MiniFrame preserves the signed infinity and NaN results for division by zero in design 5.2. The requested reference to a division-by-zero ComputeError conflicts with this existing contract.

| Command or check | Result |
|---|---|
| Focused pytest for column, frame, series, eval, expr, arithmetic, compare, cast, join, window and MF1 | 1,291 passed in 23.13 s |
| `uv run ruff check .` | passed |
| `uv run ruff format --check .` | 56 files already formatted |
| `uv run mypy miniframe tests/test_column.py tests/strategies.py tests/test_mf_format.py` | passed, 25 files |
| `uv run pytest -q` | 1,876 passed in 75.22 s under the default dev profile |
| `git diff --check` | passed |

Local probes used Polars 2.1.0, DuckDB 2.0.0 and PyArrow 26.0.1. Polars and DuckDB returned true for NaN equality and greater-than against 1.0. PyArrow returned false for both. Polars reported equality for the mixed numeric example and kept the right key name and order when requested. The full executable oracle registry and mutation verification remain separate work.

cloc 2.10 estimates 2,433 algorithmic core lines, up 15 from Patch 08 using the same file classification.

### Patch 10 validation

Direct partitioned windows build one Partition per over expression. The existing grouped reduction paths still broadcast scalar results. Window outputs are scattered as logical values, preserving row order without sharing group-local categorical codes.

| Command or check | Result |
|---|---|
| `uv run pytest -q tests/test_partitioned_window.py tests/test_expr.py tests/test_partition.py tests/test_grouped_context.py tests/test_window.py` | 489 passed in 11.41 s |
| `uv run ruff check .` | passed |
| `uv run ruff format --check .` | 57 files already formatted |
| `uv run mypy miniframe tests/test_column.py tests/strategies.py tests/test_mf_format.py` | passed, 25 files |
| Same mypy command plus `tests/test_partitioned_window.py` | passed, 26 files |
| `uv run pytest -q` | 1,943 passed in 65.94 s under the default dev profile |
| `git diff --check` | passed |

The equivalence property and Polars 2.1.0 comparison use the active Hypothesis profile. The existing H1 and PP1 tests still pass. The local core estimate rose by 39 with cloc 2.10 (expr +4, eval +19 and groupby +16). The test module, docstrings and documentation are excluded. No mutation or CI-profile run was made.

### Patch 11 validation

Patch 11 was committed as `c6b7733` on top of `90965ba` and adds the CSV reader. The path check moved unchanged from `mf_format.py` to `io/_path.py`.

| Command or check | Result |
|---|---|
| `uv run pytest -q tests/test_csv_io.py` | 109 passed in 0.99 s |
| `uv run pytest -q tests/test_csv_io.py tests/test_cast.py` | 154 passed, 1 failed on the Hypothesis deadline of `test_int_text_and_exact_float_roundtrip`. `tests/test_cast.py` alone gives the same failure on `90965ba`, with 45 passed. |
| `uv run ruff check .` | passed |
| `uv run ruff format --check .` | 60 files already formatted |
| `uv run mypy miniframe tests/test_column.py tests/strategies.py tests/test_mf_format.py tests/test_partitioned_window.py tests/test_csv_io.py` | passed, 29 files |
| `uv run pytest -q` | 2,052 passed in 73.86 s under the default dev profile |
| `git diff --check` | passed |

cloc 2.10 counts 187 code lines in `csv_io.py` and 7 fewer in `mf_format.py`. The shared path helper and the exports are excluded, so the local core estimate rises by 180. No mutation, coverage or CI-profile run was made.

### Patch 12 validation

Patch 12 was committed as `a9ef6c2` on top of `c6b7733` and adds the CSV writer. The MF1 atomic replacement moved to `io/_atomic.py`, where the temporary-file label became a parameter. MF1 messages and behavior are unchanged, and its tests patch the fault seams in the new module. The mutation configuration lists the new module so that the moved code stays covered by it.

| Command or check | Result |
|---|---|
| `uv run pytest -q tests/test_csv_writer.py tests/test_csv_io.py tests/test_mf_format.py` | 389 passed in 6.79 s |
| `uv run ruff check .` | passed |
| `uv run ruff format --check .` | 62 files already formatted |
| `uv run mypy miniframe tests/test_column.py tests/strategies.py tests/test_mf_format.py tests/test_partitioned_window.py tests/test_csv_io.py tests/test_csv_writer.py` | passed, 31 files |
| `uv run pytest -q` | 2,147 passed in 72.92 s under the default dev profile |
| `git diff --check` | passed |

cloc 2.10 counts 244 code lines in `csv_io.py`, up 57, and 276 in `mf_format.py`, down 50. The 56 lines of `_atomic.py` are excluded as filesystem infrastructure, although 50 of them were counted inside `mf_format.py` before. The estimate therefore rises by 7. Counting the moved lines would give 2,709. No mutation, coverage or CI-profile run was made.

### Patch 13 validation

Patch 13 was committed as `5f02d51` on top of `a9ef6c2` and adds the LazyFrame plan, execution and `explain`, without optimization rules. Two argument checks in `frame.py` became shared functions without changing their messages.

| Command or check | Result |
|---|---|
| `uv run pytest -q tests/test_lazy_frame.py tests/test_frame.py tests/test_groupby.py` | 441 passed in 3.46 s |
| `uv run ruff check .` | passed |
| `uv run ruff format --check .` | 67 files already formatted |
| `uv run mypy miniframe tests/test_column.py tests/strategies.py tests/test_mf_format.py tests/test_partitioned_window.py tests/test_csv_io.py tests/test_csv_writer.py tests/test_lazy_frame.py` | passed, 36 files |
| `uv run pytest -q` | 2,327 passed in 54.44 s under the default dev profile |
| `git diff --check` | passed |

The estimate counts 139 code lines of functions: traversal and execution in `lazy/plan.py` (44) and formatting in `lazy/explain.py` (95). It excludes the plan node declarations, imports, the operator symbol table, the forwarding API in `lazy/frame.py` (137 lines by cloc 2.10) and 9 new lines in `frame.py`. No mutation, coverage or CI-profile run was made.

### Patch 14 validation

Patch 14 was committed as `21b7eef` on top of `5f02d51` and adds constant folding and filter combination. The dtype compatibility test of the comparison kernel became the shared function `comparable` without changing its behavior.

| Command or check | Result |
|---|---|
| `uv run pytest -q tests/test_lazy_optimizer.py tests/test_lazy_frame.py tests/test_expr.py tests/test_eval.py tests/test_compare.py` | 603 passed in 5.91 s |
| `uv run ruff check .` | passed |
| `uv run ruff format --check .` | 69 files already formatted |
| `uv run mypy miniframe tests/test_column.py tests/strategies.py tests/test_mf_format.py tests/test_partitioned_window.py tests/test_csv_io.py tests/test_csv_writer.py tests/test_lazy_frame.py tests/test_lazy_optimizer.py` | passed, 38 files |
| `uv run pytest -q` | 2,489 passed in 56.33 s under the default dev profile |
| `git diff --check` | passed |

The estimate counts 105 code lines: functions of `lazy/optimizer.py` (73), `with_children` in `expr.py` (23), `comparable` in `compare.py` (6) and 3 new lines in `explain.py`. Imports, declarations and docstrings are excluded. `lazy/` is outside the documented mutation scope, so the configuration is unchanged. No mutation, coverage or CI-profile run was made.

### Patch 15 validation

Patch 15 was committed as `06c3411` on top of `21b7eef` and adds predicate and projection pushdown. Join validation and naming moved into `join_layout`, which the eager join and the optimizer share, with the same order of checks and messages.

| Command or check | Result |
|---|---|
| `uv run pytest -q tests/test_lazy_pushdown.py tests/test_lazy_optimizer.py tests/test_lazy_frame.py tests/test_join.py` | 563 passed in 8.36 s |
| Left-join fault in an isolated copy, `pytest tests/test_lazy_pushdown.py -k "left_join or pushing_into or generated_join"` | control 6 passed, injected 6 failed |
| `uv run ruff check .` | passed |
| `uv run ruff format --check .` | 71 files already formatted |
| `uv run mypy miniframe tests/test_column.py tests/strategies.py tests/test_mf_format.py tests/test_partitioned_window.py tests/test_csv_io.py tests/test_csv_writer.py tests/test_lazy_frame.py tests/test_lazy_optimizer.py tests/test_lazy_pushdown.py` | passed, 40 files |
| `uv run pytest -q` | 2,641 passed in 83.92 s under the default dev profile, before the follow-up |
| Follow-up, isolated copy without the scalar guard, `pytest tests/test_lazy_pushdown.py -k failing_scalar` | 18 failed |
| Follow-up, `uv run pytest -q tests/test_lazy_pushdown.py tests/test_lazy_optimizer.py tests/test_lazy_frame.py` | 513 passed in 7.03 s |
| Follow-up, `uv run pytest -q` | 2,660 passed in 81.87 s under the default dev profile |
| Follow-up, `ruff check`, `ruff format --check`, mypy and `git diff --check` as above | passed, 71 and 40 files |
| README lazy examples | ran, plans equal to the printed text |
| `git diff --check` | passed |

An independent review found that `total_dtype` accepted a literal-only operation whose folding had failed, so projection pushdown could remove its error and a filter holding it could move. Such operations are now never proven safe. Regressions: `test_unused_failing_scalars_are_not_removed` and `test_failing_scalar_predicates_do_not_move`.

The estimate counts 280 new code lines. `lazy/optimizer.py` grew from 73 to 228 and `lazy/schema.py` has 131, of which 6 are constructors and the entry point. The 21 lines that the join refactoring added to `ops/join.py` are not counted. The stricter figure also excludes 47 lines of adapters and plan rebuilding (`_with_inputs`, `_fold_plan`, `named_outputs`, `column_source`, `Schemas.join_layout`). No mutation, coverage or CI-profile run was made.

### Patch 16 validation

Patch 16 was committed as `1a14537` on top of `06c3411`. PP4 and PP6 add 107 pytest items. The properties use the active Hypothesis profile. No production defect surfaced, and the local core estimates remain 3,183 lines and 3,100 under the stricter classification.

| Command or check | Result |
|---|---|
| Focused expression, evaluator, kernel, grouped, reduction, partitioned-window, metamorphic and new property tests | 871 passed and 1 failed in 97.94 s. The existing `test_finite_arithmetic_against_arrow` exceeded its Hypothesis deadline on the first call and passed on replay. |
| `uv run ruff check .` | passed |
| `uv run ruff format --check .` | 73 files already formatted |
| `uv run mypy` with the Patch 15 targets and both new test modules | passed, 42 files |
| `uv run pytest -q` | 2,767 passed in 136.63 s under the default dev profile |
| `git diff --check` | passed |

### Patch 17 validation

Patch 17 was committed as `35c0a3d` on top of `1a14537` and adds 11 pytest items plus new explicit examples. Both cold PyArrow deadline failures reproduced on empty inputs before the fixture change. Each passed alone in a fresh process with the fixture and its existing deadline. No production defect surfaced. The core estimate remains 3,183 lines, or 3,100 under the stricter classification.

| Command or check | Result |
|---|---|
| Focused generator, window and stateful tests, dev | 21 passed in 15.57 s |
| Partition and three-way join properties, ci | 2 passed in 9.11 s |
| Window properties and both state machines, mutation | 7 passed in 2.89 s |
| Effective profile settings | dev and ci randomize 100 and 500 examples. Mutation is deterministic with 30 examples and no deadline. Both machines inherit the budget and all three profiles enable blobs. |
| `uv run ruff check .` and `uv run ruff format --check .` | passed, 73 files already formatted |
| `uv run mypy` with the Patch 16 targets and both stateful modules | passed, 44 files |
| `uv run pytest -q` | 2,778 passed in 163.04 s under the default dev profile |
| `git diff --check` | passed |

### Patch 18 validation

Patch 18 was committed as `e10c0ed` on top of `35c0a3d` and adds 25 pytest items, including 18 registry cases and the design-ID consistency check. The installed and locked versions agree on Polars 2.1.0, DuckDB 2.0.0, pandas 3.1.1, and PyArrow 26.0.1. No production defect surfaced. The algorithmic core estimates remain 3,183 lines and 3,100 under the stricter classification.

| Command or check | Result |
|---|---|
| Focused registry, dataframe oracle, window, grouped-context, join, metamorphic and reduction-contract tests | 591 passed in 54.38 s |
| `uv run ruff check .` and `uv run ruff format --check .` | passed, 75 files already formatted |
| `uv run mypy` with the Patch 17 targets and both new oracle modules | passed, 46 files |
| `uv run pytest -q` | 2,803 passed in 135.30 s under the default dev profile |
| `git diff --check` | passed |

### Patch 19 validation

Patch 19 was committed as `0f64342` on top of `e10c0ed`. The full suite collected 44 more test items than Patch 18 after adding matrix cases, decomposing examples and removing the synthetic exception table. No production defect surfaced. The algorithmic core estimates remain 3,183 lines and 3,100 under the stricter classification.

| Command or check | Result |
|---|---|
| Focused frame tests | 257 passed in 1.35 s |
| Focused join, GroupBy and hierarchy tests | 105 passed in 4.35 s |
| Focused window, metamorphic, sort, comparison and arithmetic tests | 272 passed in 14.95 s |
| Focused Series, expression and evaluator tests | 320 passed in 4.70 s |
| Focused Series, grouped-context, MF1, logic, aggregate, CSV, dtype and bitmap tests | 759 passed and 1 failed in 22.95 s. The existing Arrow logic property missed the deadline on its first call and passed on Hypothesis replay. |
| Focused cast, deviation-registry and lazy tests | 578 passed in 10.00 s |
| Focused PP4 cast and overflow checks | 27 passed, 28 deselected in 1.88 s |
| Isolated guards, directly selected tests | 8 controls passed. Arithmetic, suffix and set-sort faults each produced 1 failure. Unchecked unique lookup produced 1 failure and 1 pass. Skipped shared-on dtype validation produced 1 failure and 2 passes. |
| `uv run ruff check .` and `uv run ruff format --check .` | passed, 76 files already formatted |
| `uv run mypy` with the Patch 18 targets and `tests/helpers.py` | passed, 47 files |
| `uv run pytest -q` | 2,847 passed in 137.50 s under the default dev profile |
| `git diff --check` | passed |

### Patch 20 validation

Patch 20 builds on `0f64342`. Ordinary pytest collects 16 additional deterministic complexity items, including the sort test moved from the opt-in benchmark module. The two faults ran in disposable copies and preserved all expected results before the work bounds failed. No production defect surfaced. The algorithmic core estimates are 3,183 lines and 3,100 under the stricter classification.

| Command or check | Result |
|---|---|
| Focused complexity, join, partition, group-by, sort, window and logic tests | 370 passed in 11.19 s |
| Isolated complexity controls | 8 passed in 0.45 s |
| Isolated quadratic hash join | 1 complexity failure and 4 functional passes in 0.81 s |
| Isolated rolling extrema rescan | 1 complexity failure and 2 functional passes in 0.41 s |
| Standalone Arrow logic property | Before the fixture, the empty example took 262.09 ms and 0.29 ms on replay. After reusing `arrow_ready`, 1 passed in 0.82 s with the deadline active. |
| `uv run ruff check .` and `uv run ruff format --check .` | passed, 77 files already formatted |
| `uv run mypy` with the Patch 19 targets and `tests/test_complexity.py` | passed, 48 files |
| `uv run pytest -q` | 2,863 passed in 97.68 s under the default dev profile |
| `git diff --check` and `git diff --exit-code -- miniframe` | passed |

### Patch 21 validation

Patch 21 builds on `ccc3d25`. It ran the full mutation population of both campaigns, both fault catalogs and the historical gap faults in disposable copies. It added tests only, plus `also_copy = ["docs"]` in the mutmut configuration. Production code is unchanged, so LOC-01 keeps its estimate. Details are in `docs/testing-audit.md` and `docs/injected-bugs.md`.

| Command or check | Result |
|---|---|
| Campaign A, 9 configured modules, 3 workers | 1,894 of 1,894 executed in 2,171 s. 1,677 killed, 127 runner errors, 6 CPU timeouts and 84 survived. Strict 88.54%, instructor-comparable 95.57%. |
| Campaign B, 8 further modules, 3 then 12 workers | 2,741 of 2,741 executed in 2,539 s and 4,006 s. 2,019 killed, 627 runner errors, 4 CPU timeouts and 91 survived. Strict 73.66%, instructor-comparable 96.68%. |
| Direct pytest runs for runner errors (exit 255) | 751 of 754 failed genuine tests. Three `DType.__hash__` mutants break `import miniframe`. Control without a mutant: 2,863 passed. |
| Survivor classification, A and B | 33 genuine, 114 equivalent, 4 non-contractual, 24 unreachable, 0 unresolved |
| Focused mutmut rerun of the 33 genuine survivors on the final tree | 33 killed in 305 s |
| Instructor sabotage catalog | 18 of 18 detected. Scenario 7 needed the new production-mode regression. |
| Project design faults | 12 of 12 detected, fault 12 in the current optimizer |
| Historical gap faults MUT-01 to MUT-04 and MUT-08 to MUT-10 | All detected |
| Focused changed-test runs | 972 passed in six changed files, and 216 passed in `tests/test_column.py` under the mutation profile |
| `uv run ruff check .` and `uv run ruff format --check .` | passed, 77 files already formatted |
| `uv run mypy` with the Patch 20 targets | passed, 48 files |
| `uv run pytest -q` | 2,921 passed in 108.60 s under the default dev profile |
| `git diff --check` and `git diff --exit-code -- miniframe` | passed |

### Patch 22 validation

Patch 22 builds on `ff014ea`. It makes the full package-and-test mypy run clean and required in CI, and completes the internal style findings STY-01 to STY-10. Production behavior, public signatures, error messages and MF1 bytes are unchanged, and no mutation, coverage, benchmark or fuzz campaign was run. LOC-01 keeps its estimate of 3,183: the added repr methods, annotations, docstrings, named records, sentinel and byte-count helper are not algorithmic lines, and no algorithm changed. Details are in `docs/testing-audit.md`.

| Command or check | Result |
|---|---|
| `uv run mypy miniframe tests`, initial | 1 blocking error: duplicate module name `test_complexity`. After the benchmark rename, 226 diagnostics: 214 in 18 test files and 12 in the benchmark module. The package itself was clean. |
| `uv run mypy miniframe tests`, final | Success: no issues found in 72 source files |
| CI | `uv run --locked mypy miniframe tests` is a required step. Not run remotely. |
| Comparison against `ff014ea` | Identical MF1 bytes, read-back rows, rolling `explain()` text and rolling results |
| Targeted single faults in the new code | 12 distinct faults tried, all 12 detected after adding the exact accepted-set tests. Before that, the rank `"first"` superset fault survived. |
| Focused tests under the mutation profile | 1,372 passed in the changed core suites. 915 passed in the MF1, lazy, partitioned-window, stateful-column, CSV and regression suites. |
| `uv run ruff check .` and `uv run ruff format --check .` | passed, 77 files already formatted |
| `uv run pytest -q` | 2,940 passed in 130.29 s under the default dev profile |
| `git diff --check` | passed |

### Patch 23 validation

Patch 23 builds on `8e9e347` and reconciles every remaining item. Production changes are 15 docstring lines in `frame.py` and `expr.py`. It adds two regression tests, a CPU-time check for MF1 decoding, the coverage gate, the `tools/core_loc.py` audit (removed again in Patch 23.1), a redrawn figure 1 and the final documentation. The Patch 21 mutation campaigns were not rerun. Their results are labeled as `ccc3d25` results everywhere.

| Command or check | Result |
|---|---|
| `uv run ruff check .` and `uv run ruff format --check .` | passed, 78 files already formatted |
| `uv run mypy miniframe tests tools` (`tools/` removed in Patch 23.1) | Success: no issues found in 73 source files |
| `HYPOTHESIS_PROFILE=ci uv run --locked pytest --cov=miniframe --cov-branch` | 2,944 passed in 517.45 s, statements 99.60%, branches 98.66%, combined 99.34%, gate at 90% passed |
| `uv run pytest -q`, after all changes | 2,944 passed in 90.89 s |
| H1 to H5 and PP1 to PP6, ci profile | 245 passed |
| PP6 expression fuzz | 16,100 trees, 7 passed in 206.38 s |
| Opt-in benchmarks | 23 passed in 7.60 s |
| Fault replay on the Patch 23 source | Sabotages 18/18, design faults 12/12, gap faults 13/13, survivor faults 18/18 |
| Sabotage of the new tests | Linear work on the claimed MF1 row count: 1.44 s of CPU time, caught only by the CPU-time check. Production-only `null_count` fault: caught by the debug-versus-production test |
| LOC script, removed in Patch 23.1 | file-level 3,561, strict 2,146. 2,326 file-level at `c74832d` |
| README examples | All run, and the printed plans match the README text |
| `git diff --check` | passed |
| CI | `.github/workflows/ci.yml` runs the locked ruff, mypy and ci-profile coverage steps on Python 3.14 with uv 0.13.9. Not run remotely. |

### Patch 23.1 validation

Patch 23.1 builds on the uncommitted Patch 23 tree. It removes `tools/core_loc.py` and returns mypy to `miniframe tests`. It replaces the sort comparator with a Boolean predicate (STY-11), splits multi-behavior tests and centralizes private storage access in test helpers (RDB-01, RDB-06), adds the opt-in scale benchmarks (FIN-04), recounts the core with cloc (LOC-01, LOC-02) and classifies ORC-04 as not applicable. FIN-01 waits for the frozen source.

| Command or check | Result |
|---|---|
| `uv run ruff check .` and `uv run ruff format --check .` | Passed, 78 files already formatted |
| `uv run mypy miniframe tests` | Success: no issues found in 73 source files |
| `HYPOTHESIS_PROFILE=ci uv run --locked pytest --cov=miniframe --cov-branch` | 3,015 passed in 581.17 s, statements 3,240/3,253 (99.60%), branches 1,247/1,264 (98.66%), combined 99.34%, gate at 90% passed |
| `uv run pytest -q`, after all changes | 3,015 passed in 129.18 s |
| Targeted mutmut, `ops/sort.py`, mutation profile, 11 sorting test files | 157 mutants in 284 s: 151 killed, 1 timeout, 5 equivalent survivors in `argsort`. All 24 `_precedes` mutants killed |
| `uv run pytest tests/benchmarks/test_runtime_benchmarks.py` | 23 passed in 6.47 s. Two repeated sort and join runs: sort ratios 2.11 and 2.02 |
| `uv run pytest -s tests/benchmarks/test_scale_benchmarks.py` | 55 passed in 1,395 s. With strengthened oracles, the 19 join and group-by cases were rerun: 19 passed in 922.5 s |
| `cloc --quiet --by-file miniframe` (cloc 2.10) | 3,972 package code lines; Appendix A core 3,557, or 3,218 without the new judgment files |
| Static test scan | 601 test functions, 68 flagged and reviewed; private access in test modules down from 122 to 72 |
| `git diff --check` | Passed |
| CI | `.github/workflows/ci.yml` runs `uv run --locked mypy miniframe tests` again. Not run remotely. |

## Findings

### Confirmed bugs

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| BUG-01 | §13 Bug 1, §4.A, H1 | Evaluate non-row-local operands of `GroupBy.agg` and `Expr.over` inside the group. Implemented by ARC-01 to ARC-06. | P0 defect | DONE | `ops/groupby.py` (`Partition`, `reduce_groups`), `eval.py` (`evaluate_grouped`). Tests `test_h1_nested_reduction_inside_agg_is_computed_per_group`, `test_h1_window_inside_agg_restarts_in_each_group` (`test_groupby.py`), `test_h1_window_inside_over_restarts_in_each_group` (`test_window.py`): all three fail on `c74832d` code and pass now. | `a20e240` |
| BUG-02 | §13 Bug 2, H3, §7 | `write_mf` must give a new file the umask default mode and keep the mode of an existing file. Add H3. | P0 defect | DONE | Design 8.6 and `docs/mf1-format.md`. H3 (verbatim run and `test_h3_written_file_gets_ordinary_permissions`) fails on `abec4ac` with `0o600` twice and passes now. `test_new_file_follows_the_umask` (022, 027, 077) and `test_replacement_keeps_permissions_under_any_umask` (six mode and umask pairs) run in subprocesses with their own umask. | `5df4722` |
| BUG-03 | §13 Bug 3, H2, §4.B | Choose one Int64 overflow rule for every sum, write it in design 8.5 and 10.2, implement it once, add H2. Needs PP-2, PP-3, ORC-01. | P0 defect | DONE | Design 8.5 and 10.2. Exact Int64 sum checks only emitted results. H2 fails 2 of 6 orders on `a20e240` and passes all 6 on Patch 02. PP-2, PP-3, and both final-check and prefix-check faults exercised. | `f3350aa` |
| BUG-04 | §13 Bug 4, H4 | Decide in design 5.2 whether Booleans are ordered. Let one function decide orderable dtypes for `min`, `max`, `cum_*`, `rolling_*`, comparisons, `sort` and `rank`. Add H4 and update the twelve test items that assert rejection. | P0 defect | DONE | Design 5.2 and 8.5 define `False < True`. Comparisons retain the existing mixed-dtype rules and extrema admit every supported dtype through ReductionSpec. All eight H4 cases fail on `f3350aa` and pass with Patch 03. Boolean extrema, ordering comparisons, sort and rank stability, and numeric rejection are covered. | `ff7a815` |
| BUG-05 | §13 Bug 5, H5, §10 | Reject `set`, `str` and `bytes` columns in `DataFrame` and `Series` with `TypeError`. State accepted containers in design 4.6. Add H5, one negative test per constructor and input kind. | P0 defect | DONE | Design 4.4 and 4.6. `series._build_column` serves both constructors. `test_h5_constructors_reject_unordered_or_text_values`: all six cases fail on `ff7a815` and pass now. `test_constructors_reject_scalar_and_unordered_values` covers each input kind per constructor with the exact message. Ordered iterables, one-shot iterators, empty inputs and text cells are covered as accepted inputs. Tests in `test_frame.py` (`abec4ac`). Patch 09 also rejects a custom collections.abc.Set through both constructors and tests ordered mapping keys and memoryview. | `bc6fd0c` |

### Architecture cluster A: grouped evaluation context

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| ARC-01 | §4.A design change | Introduce one `Partition` (group of each row, rows of each group, first rows) built once per grouped operation and shared by `agg` and `over`. | P1 required | DONE | `ops/groupby.py`. `tests/test_partition.py` (invariants, key semantics, errors), `test_one_partition_serves_every_aggregate` (`a20e240`). Patch 10 verifies that a direct window builds one partition and gathers only referenced columns. | `90965ba` |
| ARC-02 | §4.A fast path plus general path | Classify row-local expressions conservatively. Evaluate them once, evaluate all others per group. | P1 required | DONE | `expr.is_row_local`, `eval.evaluate_grouped`. `tests/test_grouped_context.py`: `test_classifier_*` (behavioural witness per AST node, completeness over all node classes), `test_unknown_nodes_never_take_the_fast_path`, `test_row_local_operands_never_gather_groups`. | `a20e240` |
| ARC-03 | §4.A | Check that the two paths agree. | P1 required | DONE | `tests/test_grouped_context.py`: `test_fast_and_general_paths_agree`. Also run ad hoc with 2,500 examples. | `a20e240` |
| ARC-04 | §4.A, §13 Bug 1 | Record the chosen design and its reason in design 8.3. | P1 required | DONE | Design 4.5, 4.7, 8.3, 8.4, 9, 10.2, 12. | `a20e240` |
| ARC-05 | §4.A, §13 Bug 1 | Make `agg` and `over` follow one rule for nested reductions. `over` previously raised `ShapeError`. | P1 required | DONE | Both call `evaluate_grouped`. `tests/test_grouped_context.py`: `test_aggregates_see_only_their_group` (17 cases, both contexts). | `a20e240` |
| ARC-06 | §4.A, §11 group 1 | Define the remaining nesting limit: `over` inside a grouped aggregate, and aggregation or `over` inside `over` keys, raise `ShapeError` regardless of data. | P1 required | DONE | Design 4.5, 4.10, register row 10. `tests/test_grouped_context.py`: `test_nested_over_is_rejected`, `test_over_keys_reject_grouped_expressions` (`a20e240`). Patch 10 adds nested-over validation for row-shaped window operands, including aliases, unary and binary nodes. | `90965ba` |
| ARC-07 | §7 oracles, §13 Bug 1 | Replace the assertion at `tests/test_groupby.py:93` that encoded the whole-table result. | P1 required | DONE | `test_nested_sum_repeats_the_group_total_on_every_group_row`. | `a20e240` |

### Architecture cluster B: one reduction, one rule

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| ARC-10 | §4.B design change | One registry of reductions (`ReductionSpec`): output dtype and `SchemaError`, accumulator factory (`update`, `finish`, `remove`), empty value. Removes the dtype rules duplicated in `eval._REDUCTIONS` and `groupby._reduction` and the three different error messages. | P1 required | DONE | `kernels/aggregate.py` owns the eleven `ReductionSpec` entries, their accepted dtypes, result dtypes, state factories and empty results. Series, evaluator, grouping and windows share one validator. PP-3 checks values, schemas and exact errors. | `f3350aa` |
| ARC-11 | §4.B | Document the `_Accumulator` contract: nulls, repeated `finish`, decimal precision. | P2 recommended | DONE | `_Accumulator` documents null input, repeated finish, continued updates, empty state and precision ownership. `test_accumulator_can_finish_repeatedly` checks all eleven. Removal is a separate capability. | `f3350aa` |
| ARC-12 | §4.B, §11 group 3 | Let `_Welford` set its own decimal precision so that a cumulative variance cannot use 28 digits. | P2 recommended | DONE | `_Welford` owns the 50-digit Decimal context and uses it for updates and finalization. Caller precision, rounding and FloatOperation traps vary in `test_moments_own_precision_across_contexts`. The 28-digit injection fails 10 cases. | `f3350aa` |
| ARC-13 | §4.B invariant check | Contract test: every reduction gives the same value or error in every context. See PP-3. | P1 required | DONE | See PP-3 and the Patch 02 CI-profile run. | `f3350aa` |
| ARC-14 | §4.B | Remove the Series kernels in favour of accumulators, or keep them as a fast path tested against the registry. | P2 recommended | DONE | Series kernels delegate to the registry. PP-3 compares the column fast paths with grouped accumulators and independent expected results. The exact Int64 bulk total shares state and finalization with the per-cell fold. | `f3350aa` |

### Architecture cluster C: storage typing and validation errors

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| ARC-20 | §4.C design change | One storage class per dtype, or the lighter variant: one checked accessor per storage kind. Removes the 26 `typing.cast` calls on storage. | P2 recommended | DONE | Five checked accessors, including numeric and offset/code typecodes. Physical storage casts fell from four on Patch 05 to zero. | `0e82e4d` |
| ARC-21 | §4.C, §14 | Run mypy or pyright in CI over package and tests. mypy 2.4.1 reported 56 errors in 10 package files. See CI-01. | P2 recommended | DONE | Patch 22 baseline: `uv run mypy miniframe tests` stopped at one blocking error, because `tests/test_complexity.py` and `tests/benchmarks/test_complexity.py` shared a module name. After renaming the benchmark module to `tests/benchmarks/test_runtime_benchmarks.py`, mypy 2.4.1 reported 226 diagnostics: 214 in 18 test files and 12 in the benchmark module. The package itself was already clean. The final run reports no issues in 72 source files. Fixes use accurate annotations, `Sequence` parameters, isinstance narrowing and the typed test helpers `number` and `integer`. The 65 remaining `# type: ignore[code]` comments (6 already present) mark only deliberately invalid arguments, frozen-field assignments and non-Column operands. Each names its error code, and `warn_unused_ignores` stays on. No module is excluded and `ignore_errors` is not used. The pandas and PyArrow missing-stub exceptions are unchanged. | pending |
| ARC-22 | §4.C | Give validation its own `InvariantViolation` so that `AssertionError` means only a bug. Map it in the MF1 reader and writer. | P2 recommended | DONE | InvariantViolation is translated with chaining at MF1 read/write boundaries. The optimized-mode malformed-array probe raised InvariantViolation. | `0e82e4d` |
| ARC-23 | §4.C invariant check | Reader test that injects an internal error into validation and requires that it is not reported as `CorruptedFileError`. | P2 recommended | DONE | Both injected validation AssertionErrors were mistranslated on Patch 05 and propagate by identity on Patch 06. | `0e82e4d` |

### Semantic decisions to write down

Each item needs the same answer in the design document, code, tests and register.

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| DEC-01 | §4 decisions row 1 | A reduction in `select` repeats on every row. | P1 required | DONE | Kept. Design 4.5, register row 9. `tests/test_grouped_context.py`: `test_selected_reduction_repeats_on_every_row_unlike_polars`. | `a20e240` |
| DEC-02 | §4 decisions row 2, §4.A | A reduction of a literal or nested reduction uses the broadcast scalar. | P1 required | DONE | Kept, with rationale. Design 4.5, register row 9. `tests/test_grouped_context.py`: `test_literal_reductions_span_their_context`, `test_scalar_broadcast_deviates_from_polars`. | `a20e240` |
| DEC-03 | §4 decisions row 3 | Output name ignores inner aliases and literal-first operands. | P1 required | DONE | Design 4.5 and registry row 13 document naming. test_output_names checks root and inner aliases, literal-first expressions and empty source names. Probed Polars 2.1.0 for both examples. | `bc6fd0c` |
| DEC-04 | §4 decisions row 4 | NaN is the largest value in `min`, `max`, `cum_max`, `rolling_*`. | P1 required | DONE | Design 5.2, 8.5 and register row 11. PP-3 includes NaN in the applicable extrema contexts. `test_nan_max_deviates_from_polars` records the pinned Polars behavior. | `f3350aa` |
| DEC-05 | §4 decisions row 5, §7 | NaN comparisons are IEEE 754. Register row 7 is wrong: Polars 2.1.0 and DuckDB 2.0.0 answer `NaN == NaN` with true. Name the oracle each rule follows. | P1 required | DONE | Design 5.2 and registry row 7 distinguish IEEE expressions, total-order extrema and normalized keys. Expression and kernel regressions verify MiniFrame. Polars 2.1.0 and DuckDB 2.0.0 return true for the two NaN comparisons; PyArrow 26.0.1 returns false. | `bc6fd0c` |
| DEC-06 | §4 decisions row 6 | Strictness of single-value casts (`1.5` to Int64, `2**53 + 1` to Float64, `nan`, `inf`, `1e-400` strings). | P1 required | DONE | Design 5.2 and row 14 document fractional, precision, nonfinite-text and underflow rejections. Cast tests exercise those cases, including 1.5 and 1e-400. Probed installed Polars and DuckDB. | `bc6fd0c` |
| DEC-07 | §4 decisions row 7 | Supported casts, including that support is checked by dtype even for empty columns. | P1 required | DONE | Design 5.2 documents the five-by-five cast matrix. The cast suite checks every pair on empty, all-null and populated inputs. Registry row 15 records the probed Boolean-to-Float64 difference. | `bc6fd0c` |
| DEC-08 | §4 decisions row 8 | Int64 against Float64 compares exactly. | P1 required | DONE | Expression and comparison tests distinguish 2**53 + 1 from float(2**53). A Polars 2.1.0 probe gives equality. Design 5.2 and registry row 16 record the contract. | `bc6fd0c` |
| DEC-09 | §4 decisions row 9 | Right join layout, key names and row order. Register row 6 covers only the full join. | P1 required | DONE | Design 4.7 and row 6 cover right and full join. test_exact_order_and_schema checks left names and positions, left-major matches and trailing unmatched right rows. Probed Polars right join with maintain_order=right. | `bc6fd0c` |
| DEC-10 | §4 decisions row 10 | Exact float sums against oracle rounding. | P1 required | DONE | Design 8.5 and register row 12. `test_exact_float_sum_deviates_from_polars`, `test_std_before_float_rounding_deviates_from_polars`, and exact-rational tests cover cancellation and taking the square root before rounding. | `f3350aa` |
| DEC-11 | §4 decisions row 11 | Positional access: `Series[-1]` and out-of-range `slice` raise. See API-02, API-03. | P1 required | DONE | Design 4.4 and the Column/Series tests specify built-in nonnegative indexing, strict slice bounds and an empty slice at the end. See API-02 and API-03. | `bc6fd0c` |
| DEC-12 | §11 group 4 | Which of two tied zeros `min` and `max` return. See MUT-04. | P2 recommended | DONE | Design 5.2 and 8.5. `test_extrema_keep_the_first_tied_zero` covers both orders of signed zero, both extrema, and all applicable contexts, including expiry from a rolling window. | `f3350aa` |

### API design

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| API-01 | §4 API | Add `TypeError`, `ValueError` and `IndexError` to the error contract of design 4.10. | P2 recommended | DONE | Design 4.10 distinguishes domain errors, invalid argument type/value, invalid position, filesystem failures and internal invariant violations. Design 10.6 treats documented argument errors according to context. | `bc6fd0c` |
| API-02 | §4 API | Position errors in the user's terms, for example `row 5 out of range for length 1`. | P2 recommended | DONE | Exact messages identify the row or slice and column length. Series and Column tests cover dense and nullable input, empty columns and all five dtypes. | `bc6fd0c` |
| API-03 | §4 API | `Column` checks positions itself before any storage read. Run index tests on columns with and without nulls. | P2 recommended | DONE | Column validates positions and slices before physical reads. Fault guards in the positional suite verify the order, including String and Categorical take. | `bc6fd0c` |
| API-04 | §4 API | `Series` and expressions raise one class for the same misuse (`+ "x"`, `& 1`). | P2 recommended | DONE | Shared kernel checks reject incompatible logical types with SchemaError. Eager/expression tests include reflected operators. Unsupported arbitrary objects still raise TypeError. Design 5.2 preserves IEEE division by zero. | `bc6fd0c` |
| API-05 | §4 API | Decide how `read_mf` reports `OSError`, in particular a missing file. | P2 recommended | DONE | Both public MF1 functions propagate filesystem errors. Tests check the real missing-file errno and filename and preserve injected open, fstat and read errors by identity. | `18ab6fe` |
| API-06 | §4 API | Accept and document the same path kinds in `read_mf` and `write_mf` (file descriptor, `bytes` path). | P2 recommended | DONE | Shared path normalization accepts text paths and text-returning path-like objects. Tests reject bytes, bytes-returning path-like objects and descriptors in both APIs and confirm the descriptor stays open. | `18ab6fe` |
| API-07 | §4 API, §10 | `write_mf` into a missing directory must name the destination, not the temporary file. Add the missing negative test. | P2 recommended | DONE | A missing destination directory raises FileNotFoundError with ENOENT and the requested filename. The original exclusive-create error is chained. | `d94c561` |
| API-08 | §4 API | Docstrings for `rank` result dtypes, `DataFrame.equals`, `shift` direction, and one wording for `n_unique`. | P2 recommended | DONE | Docstrings and design 4.4–4.6 specify rank output types, shift direction, equality and n_unique. Window and equality tests verify the contracts, including non-reflexive equality with null_equal=False. | `bc6fd0c` |
| API-09 | §4 API | Export `GroupBy`. Publish one cell-value type instead of private `_Scalar` and `Column` in public signatures. See STY-02. | P2 recommended | DONE | CellValue and GroupBy are publicly exported. Series comparisons omit Column annotations while accepting the same internal operands at runtime. Export and annotation tests pass. | `bc6fd0c` |
| API-10 | §4 API | Empty column names: reject in the constructor or allow in MF1, and document in design 4.9. | P2 recommended | DONE | MF1 permits a zero-byte name with the same version-1 layout. Round trips for empty and populated frames pass. The reader still rejects duplicate names including duplicate empty names, and existing malformed-name cases pass. | `bc6fd0c` |
| API-11 | §4 API | Describe the typed null in design 4.5. Reject or document `fill_null(None)`. | P2 recommended | DONE | Typed null and fill_null(None) documented and tested in both expression and eager paths where applicable. | `bc6fd0c` |

### Code quality and maintainability

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| STY-01 | §5 | Read-only `Column.storage` and `validity`. Remove underscores from helpers that other modules import. | P2 recommended | DONE | Package-internal helpers imported across modules lost their underscore: `checked_int64`, `gather`, `Extreme`, `RemovableAccumulator`, `AggregateOp`, `distinct_indices`, `to_float`, `to_int`, `build_column`, `check_grouping_keys`, `check_slice_length`, `check_sequence`, `check_name`, `without_aliases`, `child_expressions` and the new `packed_size`. None is in `miniframe.__all__`. AST node classes, storage classes and the instrumentation seams `_distinct_key`, `_hash_key` and `_compare_rows` keep their private names. Patch 21 mutant IDs in `docs/testing-audit.md` keep the old names because they identify mutants of `ff014ea`. | pending |
| STY-02 | §5 | One name per concept: cell value, mode flags passed by keyword, unit in every offset and length name. | P2 recommended | DONE | `CellValue` remains the single cell-value name. Total accumulators take the keyword flag `is_mean`, which no longer collides with the running `mean` of the variance state. `_StringStorage.slice(row_offset, row_count)` names the byte bounds `start_byte` and `end_byte`. Public parameters were not renamed. | pending |
| STY-03 | §5 | Use `window_size` and `min_periods` throughout. Rename `periods` to a verb. | P2 recommended | DONE | `ops/window.resolve_min_periods(window_size, min_periods)` replaces `periods(size, minimum)`. The rolling AST fields are now `window_size` and `min_periods`, and `eval.py`, `ops/window.py` and the `explain` formatter use the same names. Public signatures, defaults, validation order, messages and `min_periods=0` are unchanged. A working-tree versus `ff014ea` probe produced identical `explain()` text and identical ordinary, partitioned and grouped rolling results. | pending |
| STY-04 | §5, §3 | One shared root-aggregation traversal used by `Expr.over` and `GroupBy.agg`. | P2 recommended | DONE | `expr.root_aggregation` replaces `is_root_aggregation` and both inline loops. `test_expr.py::test_reduction_metadata`, `test_window.py::test_expr_composition_and_scalar_broadcast`. | `a20e240` |
| STY-05 | §5 | Document cross-field invariants of `_FloatTotal`, `_SlidingTotal` and `_StringStorage` at their declarations. Rename `_FloatTotal.total`. Separate the Int64 window total. | P2 recommended | DONE | `_FloatTotal` documents its numerator/denominator invariant and reversible nonfinite counts (`f3350aa`). Patch 22 documents `_StringStorage`: rows + 1 UTF-8 byte offsets, first 0, nondecreasing, last equal to the buffer length, empty ranges for nulls and valid UTF-8 for valid rows. It also documents `_CategoricalStorage`: one code per row, code 0 at nulls and first-occurrence dictionary order. | pending |
| STY-06 | §5 | Named tuples for the sort key and MF1 descriptor. Explicit markers instead of meaningful `None` in `_REDUCTIONS` and `_lengths`. | P2 recommended | DONE | Sort keys are a `_SortKey` NamedTuple (`values`, `descending`, `nulls_last`). The merge sort, comparator semantics and the `_compare_rows` seam are unchanged. MF1 `_lengths` marks variable-size dictionary and string-data buffers with `_Length.VARIABLE` instead of `None`. MF1 files written by the working tree are byte-identical to `ff014ea` for four frames covering every dtype, nullable and non-nullable. Sort and MF1 suites pass, and single faults that swap the sort flags or invert the variable-length check are detected. | pending |
| STY-07 | §5 | Derive repeated constants: `(n + 7) // 8`, typecode `i`, type-inference map, rank methods and join modes. | P2 recommended | DONE | `bitmap.packed_size` replaces every `(n + 7) // 8` in the bitmap, column validation and MF1 sizes. Tests keep their own expectations. `dtype.INDEX_TYPECODE` is the 32-bit offset and code typecode, used by `DType.array_typecode` and the storage code. `dtype.scalar_dtype` is the only scalar-inference table. CSV text inference is a separate parser concern. Rank methods and join modes are validated against `typing.get_args(Alias.__value__)` of their Literal aliases, with the same order and messages. New tests pin the exact accepted sets. Of the superset faults tried, the earlier suite missed only rank method `"first"`, while the existing invalid-mode table caught join mode `"outer"`. | pending |
| STY-08 | §5 | Delete or justify `DType.__hash__`. | P2 recommended | DONE | `DType.__hash__` was removed. No stable cross-process hash is required. DType sets and dicts are used only for membership, equality and lookup, never iterated in hash order, and MF1 uses explicit tags. Enum's default hash serves dict and set lookup within a process. Grouping, ordering and MF1 bytes are unchanged, and the dtype tests pass. Patch 21's three import-breaking `DType.__hash__` mutants no longer have a target. | pending |
| STY-09 | §5 | Let the storage builder return validity with values, removing the hidden ordering in `Column.__init__`. | P2 recommended | DONE | `column._build_storage(values, dtype)` returns `(storage, validity)`, and `Column.__init__` passes both at once. Validity is still recorded during the one validating pass inside the builder and is packed only after storage consumption finishes, with no extra list materialization. Validation order, messages, overflow, UTF-8 positions, offset limits, categorical codes, null slots and signed zero are unchanged. `test_column.py::test_construction_consumes_a_single_use_iterator_once` checks single-pass consumption and early stopping for every dtype. A fault that materializes the input first is detected only by this test. | pending |
| STY-10 | §5 | Add `__repr__` to `Series` and `DataFrame`. | P2 recommended | DONE | `Series.__repr__` shows the name, dtype, length and up to ten leading values. `DataFrame.__repr__` shows shape, schema and up to ten leading rows, then a count of the remaining rows. Both read only the preview rows through `Column.get`, and values use `repr`, so `-0.0`, `nan`, `inf`, `None` and quoted strings stay distinct. Both are documented as debugging aids. Tests cover empty frames, zero-column frames with positive height, nulls, strings, NaN, infinity, signed zero and the bounded read count. | pending |
| STY-11 | §11 equivalents | Remove causes of equivalent mutants: Boolean comparator in `ops/sort.py`, one record list instead of `zip(strict=True)` over parallel lists, duplicated conditions and fast paths. | P2 recommended | DONE | Earlier patches consolidated the duplicated reductions and guards (`f3350aa`) and made each sort key one named record. Patch 23.1 replaces the integer-sign comparator `_compare_rows` with the Boolean predicate `_precedes(keys, first, second)`, which says whether the first row goes strictly before the second. The merge takes the left row unless the right row precedes it, so ties keep input order. Stability, multi-key order, both directions, null placement, NaN as the largest float and equal signed zeros are unchanged, and the full suite and the comparison-count bound pass. A targeted mutmut run of `ops/sort.py` gave 157 mutants: 151 killed, 1 timeout and 5 survivors. All 24 mutants of `_precedes` were killed, against 9 of 38 surviving in `_compare_rows` at the midterm. The 5 survivors in `argsort` are equivalent: three relax `zip(strict=True)` over flag tuples that `_flags` has already checked, one changes the initial filler of the merge buffer, which is always overwritten, and one adds a final pass that copies the merged run unchanged. | pending |

### Test kinds, oracles and the deviation register

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| ORC-01 | §7 oracles | Rewrite the overflow oracles in `test_aggregate.py` and `test_groupby.py::test_checked_sums` from the design rule, not the code's prefix loop. Depends on BUG-03. | P1 required | DONE | `test_nullable_numeric_reductions` and `test_checked_sums` now use Python's exact sum and final bounds. Cumulative overflow checks remain. H2 and PP-2 distinguish prefix and result checking. | `f3350aa` |
| ORC-02 | §7 register, §15.3 | One parametrised test per register row, run on MiniFrame, Polars and DuckDB. | P1 required | DONE | Patch 01 probed broadcast and nested contexts. Patch 02 (`f3350aa`) added Polars extrema and precision tests and verified DuckDB cancellation. Patch 09 (`bc6fd0c`) probed naming, NaN, casts, mixed comparisons and right joins. Patch 10 (`90965ba`) covered literal window broadcasting and rank dtypes. Patch 18 executes all 18 rows against applicable engines with explicit expected results and a design-ID consistency check. | pending |
| ORC-03 | §7 register, §4 | Add the roughly ten unlisted deviations to the register and correct row 7. | P1 required | DONE | Patch 01 added rows 9–10 (`a20e240`), Patch 02 clarified row 3 and added rows 11–12 (`f3350aa`), Patch 09 corrected rows 6–7 and added rows 13–16 (`bc6fd0c`), and Patch 10 added row 17 (`90965ba`). Patch 18 adds positional access, verifies all known rows against installed and locked versions, and records SQL non-equivalents and the CSV cross-reference. | pending |
| ORC-04 | §7 register | Optional: keep register rows as data that differential tests import. | P3 optional | NOT APPLICABLE | Section 7 asks first for one parametrised test per register row, run on MiniFrame, Polars and DuckDB. ORC-02 implements this: `tests/test_oracle_deviations.py` runs 18 named rows against the applicable engines with explicit expected results, and a separate test checks the row IDs against design section 12. The instructor offered importable register data only "as an option", did not try it, and named its cost, a second copy of the register that must be kept in step with design 12. The differential properties compare exactly within documented compatible domains, so an unregistered disagreement already fails a test. Adding the data copy would create a second source of truth without closing a verification gap. | — |
| ORC-05 | §7 comparison layer | Make `same` in `test_window.py` compare the sign of zero. Keep `canonical` in `test_join.py` as it is. | P2 recommended | DONE | Patch 02 (`f3350aa`) checked zero signs in window and PP3 results. The tied-extrema injection failed all 4 cases. The shared result token now also serves the grouped comparison and registry. A direct regression rejects either swapped zero sign and verifies unchanged join-key canonicalization. | pending |
| ORC-06 | §7 table | Add the pandas comparison where semantics agree. | P2 recommended | DONE | `tests/test_dataframe_oracles.py` uses pandas nullable dtypes for generated filtering, stable multikey ordering, duplicate and null removal, and grouped reductions. Ordered inner and left joins use non-null keys and preserve duplicate multiplicities and Int64 extremes. | pending |
| ORC-07 | §7 table, §8 | More randomized differential tests. External oracles run mostly on fixed examples. | P2 recommended | DONE | Patch 01 (`a20e240`) added generated comparisons for 11 grouped expression pairs in agg and over. Patch 10 (`90965ba`) added generated comparisons for every direct partitioned window. Patch 18 adds generated eager pipelines and group reductions against pandas and Polars, and ordinary cumulative and rolling windows against Polars. | pending |
| ORC-08 | §8, design 10.2 | Test `sum of a group equals the sum after filtering on the key` for expressions, not only plain columns. See PP-1. | P1 required | DONE | `test_evaluation_contexts_agree`. | `a20e240` |

### Proposed properties

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| PP-1 | §8 PP1, §4.A | Evaluation contexts agree: `agg` equals evaluation on the group's rows, `over` equals `agg` mapped back. | P1 required | DONE | `tests/test_grouped_context.py`: `test_evaluation_contexts_agree` (row-local and cross-row) with independent group selection. Cross-row fails on `c74832d`. Passes with dev (100), ci (500) and an ad hoc 2,500-example run. In a 2,000-example sample 92% of cases had several groups, 84% were interleaved, and old whole-frame evaluation differed in 47% of cross-row cases. | `a20e240` |
| PP-2 | §8 PP2 | Integer sums do not depend on row order in any context, with values near 2^62. | P1 required | DONE | `test_pp2_permutation_invariance` covers Series, select, agg, aggregated over, and full-width rolling. It uses exact Python sums, boundary and cancellation generators, and explicit positive/negative cases. Rolling emits only when all valid observations are present. | `f3350aa` |
| PP-3 | §8 PP3 | One reduction gives one result in six contexts. | P1 required | DONE | In Patch 02 (`f3350aa`), `test_pp3_reduction_contract` covers 11 operations across 5 dtypes and 4 core contexts, plus only the applicable cumulative and rolling operations. Independent exact sums, fractions, statistics and window slices check values, types and errors under the CI profile. Patch 03 extends the model to expect Boolean extrema in all supported contexts. | `ff7a815` |
| PP-4 | §8 PP4 | Trees over every row-local operator of design 4.5 agree bit for bit with a row model on special values. The focused PP-1 generator does not replace this. | P1 required | DONE | Every row-local root is parameterized in `tests/test_expression_properties.py`. The independent Python row model checks dtype, scalar broadcasting, Int64 range, binary64 bits including signed zero, NaN classification, Kleene logic, strict casts, nulls and source immutability. | `1a14537` |
| PP-5 | §8 PP5, §7 | Fail every I/O call of `write_mf` in turn, including partial writes and full disk: destination unchanged, no temporary file, retry succeeds. See MF1-01. | P1 required | DONE | Patch 05 (`5df4722`) covered fchmod and os.replace faults. The PP5 matrix now covers every applicable pre-commit stage, plus unlink failure. It checks immediate errors, partial ENOSPC, short returns, preserved bytes and mode or absence, closed descriptors, cleanup and canonical retries. | `d94c561` |
| PP-6 | §8 PP6, §10 | Every expression, including ill-typed ones, in every context ends in a result or a documented error. See FUZ-01. | P1 required | DONE | `tests/test_expression_fuzz.py` runs successful and unconstrained expressions through select, with_columns, filter, expression sort, agg, aggregate over and partitioned-window over. Both lazy modes must match eager results or the first error's exact class and message. | `1a14537` |

### Generator coverage

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| GEN-01 | §8 generator reach | Widen `tree_cases`: division, unary minus, all comparisons, `~`, `is_null`, `fill_null`, `cast`, aggregates, windows, `over`. Fewer depth-0 trees and empty inputs. See PP-4. | P1 required | DONE | Patch 01 (`a20e240`) added a bounded PP-1 generator for aggregate operands. PP4 now uses typed row trees with all row-local operators and PP6 uses general trees with reductions, cumulative and rolling windows, rank, shift and both forms of over. Internal nodes and nonempty inputs are favored. The total Polars and filter domain retains `tree_cases`. | `1a14537` |
| GEN-02 | §8 | Use extremes where they matter: group-by values, join keys, window values. | P1 required | DONE | GroupBy exercises exact checked Int64 totals, cancellations, Float64 special and extreme finite values, and independent reductions on original and reversed groups. Join keys and window operands cover numeric extremes. Window properties independently check emitted overflow and other results. | pending |
| GEN-03 | §8 | Reach declared sizes: the group partition test never exceeded 26 of 40 rows. | P2 recommended | DONE | Size-first strategies draw ordinary and bitmap-boundary sizes. Explicit examples exercise 40 GroupBy rows, 30 Partition rows, both sides of 15-row model joins and 12-row differential joins, and 18-row windows. | pending |
| GEN-04 | §8 | Draw rolling window sizes from 1 to the column length so that windows slide. | P2 recommended | DONE | Rolling size depends on input length and usually slides. Exact window scans verify emitted values and overflow, including full-width, single-row, oversized and empty cases with valid min_periods. | pending |
| GEN-05 | §8 | `join_tables`: draw a float key per row so that different float keys meet. | P1 required | DONE | `join_tables` independently draws each row's float and label. A 12-per-side example checks distinct keys, duplicate NaN matches, both zero signs and nulls in the existing ordered Polars and DuckDB comparison. | pending |
| GEN-06 | §8 | State machines: generated arguments for filter, with_columns, sort flags, group by, every join mode. Fewer zero-column and zero-row states. | P2 recommended | DONE | FrameMachine draws typed predicates, simultaneous projections, independent sort flags, composite groups and diverse reducers, and all four join modes. Bounded nonempty starts, slicing and vstack support recovery from explicit empty states. CSV and MF1 transitions retain the row model and verify persistence. | pending |

### Hypothesis reproducibility

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| REP-01 | §8 reproducibility | Derandomize only the mutation profile. Twenty properties and both machines are derandomized everywhere. | P1 required | DONE | Only mutation is deterministic. Representative dev, ci and mutation runs and settings inspection verify randomized 100/500 budgets, deterministic 30, inherited state machine settings and the targeted external-oracle limits. | pending |
| REP-02 | §8 | Enable `print_blob`. | P2 recommended | DONE | The three registered profiles and both state machines inherit print_blob=True. Focused checks inspect their effective settings. | pending |
| REP-03 | §8 | Keep every found failure as an `@example`. Consider caching the example database in CI. | P2 recommended | DONE | Testing documentation describes replaying blobs and preserving minimized inputs as examples or focused tests. The two reproducible Arrow deadline cases are preserved as explicit empty-input examples and timed setup is isolated. CI database caching was considered and the existing workflow retained. | pending |

### Expression, schema and file fuzzing

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| FUZ-01 | §7, §8, §10, design 10.6 | Random schemas and expressions, including ill-typed ones, raise only documented errors. Implemented by PP-6. | P1 required | DONE | PP6 generates ordered schemas across all logical dtypes, including empty and zero-column frames, and fuzzes ill-typed expressions. Successful frames pass physical invariant checks. Malformed schemas and public argument violations have exact exception checks. Uncontrolled exceptions fail. | `1a14537` |
| FUZ-02 | §8 fuzzing | Add the planned MF1 timeout check. | P2 recommended | DONE | `test_tiny_files_with_extreme_claims_are_rejected_using_little_cpu_time` reads five tiny MF1 files with extreme claims. After each read returns, it requires the elapsed process CPU time to be below 0.25 s (measured 0.04–0.11 ms). This is a measurement after the call, not a hard timeout: a decoder that never returns would hang the test rather than fail it. The tracemalloc test keeps the 1 MiB memory bound. A decoder looping over the claimed `4 * rows` offsets passed the memory test, used 1.44 s of CPU time and failed the new test. | pending |
| FUZ-03 | §10 | Positional access (`Series[i]`, `slice`) raised the only uncontrolled exceptions in the instructor's 16,000 trees. See API-01, API-02, DEC-11. | P2 recommended | DONE | API-01, API-02 and DEC-11 fixed the positional cases. Patch 23 ran the PP6 generated-schema property with 2,300 examples in each of its seven contexts, 16,100 trees in total, in 206 s with no failure (testing-audit, final audit). | pending |

### Test readability

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| RDB-01 | §9 | Split act-assert-act-assert tests (81 of 239), starting with `test_frame.py::test_project_and_replace`. | P2 recommended | DONE | Patch 23.1 split 18 multi-behavior example tests into 55 focused test functions, several of them parametrized, keeping every assertion: frame construction, `from_series`, float and categorical keys, IEEE comparisons and casts, public exports and typed nulls, expression names and immutability, aggregate NaN and overflow rules, Float64 casts, empty and scalar group inputs, group sums and means, Series reductions, window composition, literal broadcasting and window nodes, `over` reductions (one case per reduction), the MF1 golden file and zero-column lazy frames. A static scan still flags 68 of 601 test functions for a call after an assertion. They were reviewed: they are sequences whose order is the contract (MF1 write, damage, retry and recovery; buffer ownership after mutation; lazy build, explain and collect; optimizer before and after), Hypothesis properties that state several facts about one generated input, single contracts checked over several inputs, or assertions that read one result through accessor calls. | pending |
| RDB-02 | §9, §10 | Add `match=` with the library message to ambiguous `pytest.raises` (132 of 173 check only the type), always for `TypeError` and `ValueError`. | P1 required | DONE | Exact reduction negatives (`f3350aa`) and MF1 diagnostics (`18ab6fe`) are retained. Public tables and ambiguous arithmetic, cast, comparison, expression and other failures assert contract messages. A static audit found no remaining bare TypeError or ValueError assertions. Arithmetic and suffix guard removal each failed its exact regression in isolation. | pending |
| RDB-03 | §9 | Give every lambda table row a `pytest.param` id. | P2 recommended | DONE | Callable parameter rows use descriptive IDs, including the constructor, frame, GroupBy, window and lazy error tables. Join argument rows name the invalid argument or validation order. | pending |
| RDB-04 | §9 | Name MF1 offsets or build files from named fields. | P2 recommended | DONE | Golden header and descriptor edits use independently derived layout offsets. Malformed payloads use the structured wire builder. | `18ab6fe` |
| RDB-05 | §9 | Replace or delete `test_errors.py:28-46`, which tests Python itself. | P2 recommended | DONE | The synthetic raise-and-catch table was removed. Public exception hierarchy coverage and concrete library-operation regressions remain. | pending |
| RDB-06 | §9 | Shared helpers: `assert_frame_consistent`, frame snapshot, named corruption helpers. Stop reaching into private fields. | P2 recommended | DONE | `tests/helpers.py` now provides `column_of(series)` and `assert_separate_buffers(result, source)`, so test bodies no longer reach through `Series._column`. Frame immutability checks use `frame_snapshot`, and invariant checks use `assert_frame_consistent` instead of looping over `DataFrame._columns`. A scan for `._name` attribute access in the test modules now counts 72, down from 122 before this patch. The midterm report counted 191. What remains is deliberate: Column, Bitmap and kernel unit tests that check buffer ownership through `_data`; the MF1 in-memory decoder `_decode_mf` and `_from_columns` for frames the public API cannot build (8,388,608 rows without columns, invalid frames for writer faults); optimizer tests that inspect `LazyFrame._plan`; complexity instrumentation of `_hash_key`, `_distinct_key` and `_precedes`; and a zero-copy tracing check. No public accessor was added for tests. | pending |
| RDB-07 | §9 | Build join test inputs with `Column.from_list`. | P2 recommended | DONE | Internal hash and sort-merge cases build keys with Column.from_list and explicit dtypes, including generated composite keys. Public joins still verify original rows, order, multiplicity and schema. | pending |

### Negative-scenario matrix

One item per missing or partly covered operation in the section 10 matrix. All guards work on `c74832d`, so these are missing tests.

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| NEG-01 | §10 constructors | `DataFrame(...)`: Int64 overflow. The wrong-type cell is BUG-05. | P1 required | DONE | `test_frame_rejects_int64_overflow` checks both bounds, inferred and explicit dtype, the exact ComputeError and an unchanged input list. `test_constructors_reject_unsupported_cell_types` covers cell types. The wrong-type cell is BUG-05. | `abec4ac` |
| NEG-02 | §10 | `df[name] = ...` raises `TypeError` on `DataFrame`. | P1 required | DONE | Existing and new DataFrame item targets raise the exact TypeError and preserve the input frame. | pending |
| NEG-03 | §10 filter | Unknown column. | P1 required | DONE | A missing column in a Boolean null-check predicate raises the exact ColumnNotFoundError through filter. | pending |
| NEG-04 | §10 filter | Int64 overflow. | P1 required | DONE | A Boolean predicate containing Int64 addition overflows before the comparison, raising ComputeError with exact text. | pending |
| NEG-05 | §10 filter | Input unchanged after failure. | P1 required | DONE | The filter tests verify logical and physical immutability on missing-column, overflow, wrong-dtype and wrong-argument failures. | pending |
| NEG-06 | §10 sort | Unknown column. | P1 required | DONE | Named sort tests cover missing named keys and column references inside expression keys with exact errors. | pending |
| NEG-07 | §10 sort, sabotage 16 | A set of keys raises `TypeError`. See SAB-16. | P1 required | DONE | The set-key public sort case checks the sequence guard message. Removing the guard caused the isolated case to fail. | pending |
| NEG-08 | §10 sort | Input unchanged after failure. | P1 required | DONE | Sort failures assert an unchanged input snapshot for missing keys, unordered keys and invalid flags. | pending |
| NEG-09 | §10 unique, sabotage 17 | Unknown column raises `ColumnNotFoundError`. | P1 required | DONE | The explicit missing unique subset checks the exact ColumnNotFoundError. Unchecked lookup failed with KeyError in isolation. | pending |
| NEG-10 | §10 unique | Input unchanged after failure. | P1 required | DONE | Both missing and string unique subsets preserve the input frame. | pending |
| NEG-11 | §10 drop_nulls | Wrong argument type. | P1 required | DONE | Bare-string and set drop_nulls subsets raise the exact sequence error. The missing-column case remains covered. | pending |
| NEG-12 | §10 drop_nulls | Input unchanged after failure. | P1 required | DONE | Each drop_nulls argument or lookup failure preserves the input frame. | pending |
| NEG-13 | §10 drop, rename | Input unchanged after failure. | P1 required | DONE | Named drop and rename cases check missing columns, duplicate drop requests, invalid rename arguments and output collisions with unchanged input. | pending |
| NEG-14 | §10 head, tail | Input unchanged after failure. | P1 required | DONE | Both head and tail reject a Boolean length and a negative length with precise messages and unchanged inputs. | pending |
| NEG-15 | §10 vstack | Input unchanged after failure. | P1 required | DONE | Vstack rejects a non-frame operand and different column order, membership, names and dtypes. Snapshots cover both frames. | pending |
| NEG-16 | §10 join, §12 sabotage 6 | Key dtype mismatch is checked by a single table row. Add independent cases for `on` and `left_on`/`right_on`. | P2 recommended | DONE | Shared on, separate keys and the second column of separate composite keys check the precise SchemaError and unchanged inputs. The shared-key guard removal failed the shared case and kept both separate cases passing. | pending |
| NEG-17 | §10 group_by.agg | Boolean `mean`, `var`, `std`. See MUT-02. | P1 required | DONE | `test_grouped_boolean_numeric_rejection[group-by]` cases verify Boolean mean, var and std with empty and nonempty inputs and exact SchemaError text. See MUT-02. | `f3350aa` |
| NEG-18 | §10 over | Boolean `mean`, `var`, `std`. See MUT-02. | P1 required | DONE | Same regression as NEG-17, through aggregated over. | `f3350aa` |
| NEG-19 | §10 over | Int64 overflow. | P1 required | DONE | Patch 01 covered the final-overflow over case at `a20e240`. Patch 02 adds both signed boundaries, representable cancellation and final overflow on row-local and nested operands, with unchanged inputs. | `f3350aa` |
| NEG-20 | §10 over | Input unchanged after failure. | P1 required | DONE | Same test and `test_invalid_operands_fail_with_and_without_rows`, physical snapshots. | `a20e240` |
| NEG-21 | §10 rolling | Unknown column. | P1 required | DONE | All four rolling expression methods reject a missing source column through public select with exact text and unchanged input. | pending |
| NEG-22 | §10 rolling, sabotage 18 | String and Categorical operands. See SAB-18. | P1 required | DONE | `test_rolling_rejects_nonnumeric_text` checks the canonical SchemaError for String and Categorical in rolling_sum and rolling_mean. The narrowed guard injection fails all 4 cases. | `f3350aa` |
| NEG-23 | §10 rolling | Input unchanged after failure. | P1 required | DONE | Text dtype rejection and emitted-window overflow tests assert that the input frame is unchanged. | `f3350aa` |
| NEG-24 | §10 cum | Unknown column. | P1 required | DONE | All three cumulative expression methods reject a missing source column through public select with exact text and unchanged input. | pending |
| NEG-25 | §10 cum | Input unchanged after failure. | P1 required | DONE | `test_emitted_sum_overflow_leaves_input_unchanged[cumulative]` checks the exact error and unchanged frame. | `f3350aa` |
| NEG-26 | §10 positional access | `Series[i]` and `slice` out of range on columns without nulls. See API-03. | P1 required | DONE | Dense Series tests cover both sides of the index boundary and strict slices for every dtype. Column tests also cover nullable and zero-length inputs and take. | `bc6fd0c` |
| NEG-27 | §10 what to do | One helper that checks error type, exact message and unchanged input. | P2 recommended | DONE | `tests/helpers.py::assert_fails` checks exact class and text and compares logical and physical snapshots of one or both input frames. The generated failure sequence also checks continued reuse. | pending |

### Mutation-testing gaps

The ten groups of section 11 and appendix D. Patch 01 used targeted mutmut runs (mutmut 3.8.1, mutation profile, scratch copy) for its changed functions. Patch 02 used controlled fault injection for the reduction behaviors listed below.

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| MUT-01 | §11 group 1 | Nested reduction inside `over` silently computed over the whole table (14 mutants). | P1 required | DONE | The mutated `in_partition` code no longer exists. PP-1, `test_nested_over_is_rejected` and ten injected faults (including whole-frame evaluation) fail as expected. In the local run no `evaluate_grouped` mutant survives, and the two `_reduce_within_groups` survivors only change `typing.cast` arguments. Patch 21 reproduced the gap on the shared evaluator: treating a reduction under an alias, unary, cast, fill, binary left or binary right operand as row-local failed 6, 7, 4, 2, 7 and 14 tests, and whole-frame grouped operands failed 52. Six new `test_aggregates_see_only_their_group` cases cover each wrapper directly. No `evaluate_grouped` mutant survived Campaign B. | `a20e240` |
| MUT-02 | §11 group 2 | `mean`, `var`, `std` of Boolean in group by and `over` (6 mutants). | P1 required | DONE | The six old grouped validation mutants survived Patch 01 at `a20e240`. That guard was replaced with registry validation. Allowing Boolean mean, var and std in the registry fails all 12 grouped and over cases. Patch 21: the same registry fault failed 19 tests. | `f3350aa` |
| MUT-03 | §11 group 3 | `var().over(k)` without 50-digit precision (1 mutant). | P1 required | DONE | Patch 01 at `a20e240` removed old window.over and set precision in reduce_groups. Patch 02 moves ownership to `_Welford`. The replacement 28-digit fault fails 10 precision cases spanning Series, select, group-by, over and the group-local path. Patch 21: the 28-digit fault failed 11 tests. | `f3350aa` |
| MUT-04 | §11 group 4 | Tied zeros in grouped `max` and `min` (2 mutants). | P1 required | DONE | Both old grouped comparison mutants survived Patch 01 at `a20e240`. The shared strict comparison now serves all extrema. Replacing ties with the last value fails all 4 dedicated cases. Patch 21: keeping the last tie failed 7 tests. | `f3350aa` |
| MUT-05 | §11 group 5 | MF1 limits at their documented values (9 mutants). | P1 required | DONE | Boundary tests from `d94c561`. Patch 21 Campaign A killed every limit mutant of `_supported_shape`, `_encode_dictionary`, `_prepare` and `_validate_layout` at `ccc3d25`. Three survivors were genuine gaps: `_dictionary` 14 (entry-count bound) and `_decode_mf` 2 and 3 (inclusive minimum file size). New dictionary rows, `test_minimum_file_size_is_inclusive` and `test_header_cannot_extend_into_its_checksum_or_trailer` kill them in the focused rerun. `_dictionary` 13 (`/` for `//` in a bound comparison) is equivalent. | `ff014ea` |
| MUT-06 | §11 group 6 | Writer file-size check uses all columns (1 mutant). | P1 required | DONE | Size tests from `d94c561`. Patch 21 Campaign A killed all `_prepare` header-size, payload-size and total-size mutants (51 to 65), including the per-column accumulation and the inclusive `_MAX_FILE` comparison. | `ff014ea` |
| MUT-07 | §11 group 7 | A set of Booleans as `descending` flags (1 mutant). | P1 required | DONE | `test_unordered_flag_collections_are_rejected` checks set, frozenset and dict-keys flags for `descending` and `nulls_last` with the exact message and unchanged keys. Public `sort` rows cover DataFrame and LazyFrame. Campaign A killed every `_flags` mutant. The historical `and`-for-`or` fault failed 8 of the new cases. | `ff014ea` |
| MUT-08 | §11 group 8 | Reader keeps the file-system error message (1 mutant). | P1 required | DONE | The old wrapping branch was removed. Open and read failure regressions assert the original exception object, preserving its error message and metadata. No mutation run was made. Patch 21: wrapping `OSError` again failed 4 tests. | `18ab6fe` |
| MUT-09 | §11 group 9 | `lit(1).cum_sum()` returns values (1 mutant). | P1 required | DONE | `test_aggregates_see_only_their_group[literal-window]` evaluates it. The cumulative-height mutant of `evaluate_expr` is killed in the local run. Patch 21: ignoring the literal height failed 2 tests. Campaign B killed every cumulative-height mutant of `evaluate_expr`. | `a20e240` |
| MUT-10 | §11 group 10 | Alias kept in `col("a").sum().alias("total").over("k")` (1 mutant). | P1 required | DONE | `test_over_aliases_name_the_output` builds the expression inside the test. Injected alias loss fails 16 tests. Patch 21: dropping the alias failed 15 tests. No alias mutant of `expr.py` or `eval.py` survived Campaign B. | `a20e240` |
| MUT-11 | §11 | `ops/sort.py` scored 78.9%, below the 80% target. See STY-11, MUT-07. | P1 required | DONE | Patch 21 Campaign A at `ccc3d25`: `ops/sort.py` killed 155 of 169 (91.7% strict), plus one non-terminating `argsort` mutant. All 13 survivors are equivalent: 8 change only the magnitude of a comparator result whose sign is consumed, and 5 are in `argsort` (three strict zips over equal lengths, an overwritten buffer and an extra copy pass). The Boolean comparator of STY-11 was not needed. | `ff014ea` |
| MUT-12 | §11, §9 | 282 survivors change only message text. See RDB-02. | P2 recommended | DONE | Patch 21 found 35 message-only survivors in the new campaigns. Campaign A had 10 and Campaign B had 25. New exact assertions kill 22 of them: 6 in the exhausted temporary-name error and 16 in Column invariant and typed-accessor messages. The other 13 are on unreachable paths: the header-CRC read label (4), the partitioned-window shape check (3), the `with_children` fallback (3) and the Welford non-negativity assertion (3). The historical 282 came from a different code base and population. | `ff014ea` |
| MUT-13 | §7, §11 | Judge the MF1 reader with its exhaustive test under mutation. See MF1-02. | P2 recommended | DONE | Patch 21: `mutmut tests-for-mutant` maps `test_every_prefix_and_byte_replacement`, the checksum-valid descriptor and storage corruption tests, and the inclusive-limit tests to `_read_header`, `_validate_layout` and `_decode_mf` mutants. Campaign A ran all 551 `io/mf_format.py` mutants with this selection: 529 killed and 22 survived, all classified. `also_copy = ["docs"]` lets the full suite collect under mutmut. | `ff014ea` |

### Sabotages

15 of 18 were detected at the midterm. Patch 21 detected 18 of 18 in disposable copies. Scenario 7 was undetected at `ccc3d25`, because the test-wide `DEBUG_INVARIANTS` rechecked every column. A production-mode regression now detects it. See `docs/injected-bugs.md`.

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| SAB-15 | §12 sabotage 15 | Undetected: quadratic hash join. See CPX-01. | P1 required | DONE | An isolated nested scan precomputed the right keys and preserved all 1,005 and 2,005 ordered pairs. The complexity case failed with 503,496 and 2,006,996 comparisons. The control made 1,000 and 2,000 comparisons. All four ordinary join cases still passed on the fault. Patch 21 repeated it: 1 complexity failure with the same counts, and all 75 join tests passed under the fault. | `ccc3d25` |
| SAB-16 | §12 sabotage 16 | Undetected: `sort` accepts a set. See NEG-07. | P1 required | DONE | The set-key case passed in control. Removing sort's sequence guard caused it to fail in the isolated copy because no TypeError was raised. Patch 21: 1 failed (`unordered-key-set`). | `0f64342` |
| SAB-18 | §12 sabotage 18 | Undetected: rolling dtype guard narrowed. See NEG-22. | P1 required | DONE | The separate rolling-only guard was removed. An equivalent relaxed registry guard for sum and mean fails all four String/Categorical cases. See NEG-22. Patch 21: narrowing the guard to Boolean failed 2 tests. | `f3350aa` |
| SAB-17 | §12 sabotage 17 | Partially detected: only through the string-subset row. See NEG-09. | P1 required | DONE | Under the missing-column variant, the new subset case failed on KeyError while the preserved string-subset case passed. Both passed in control. Patch 21 checked both cases separately: the missing column raised `KeyError` instead of `ColumnNotFoundError`, and the bare string raised no `TypeError`. | `0f64342` |
| SAB-06 | §12 sabotage 6 | Detected by one table row. See NEG-16. | P2 recommended | DONE | Skipping dtype validation for shared on failed its dedicated isolated regression. Both separate-key regressions passed under that fault; all three passed in control. Patch 21 injected the original fault, which skips the check for `left_on`/`right_on`. Both separate-key regressions failed. | `0f64342` |
| SAB-11 | §12 sabotage 11, §4.B | Detected by one test. See ARC-13, ARC-14. | P2 recommended | DONE | A naive Float64 sum-of-squares injection in the shared state fails 30 tests among the focused Series, global, grouped, over and group-local precision cases and existing Welford regressions. Patch 21: the grouped naive formula failed 15 tests. | `f3350aa` |

### Algorithmic complexity

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| CPX-01 | §12, design 11.2 | Ratio or work-counting test for join. | P1 required | DONE | The default-suite hash join regression counts actual normalized key equality calls for 1,000 × 504 and 2,000 × 1,004 inputs, checks exact pairs, and caps expected work at 4(n+m) and doubling growth at 3×. SAB-15 verifies detection with correct results. Runtime benchmarks remain opt-in. | pending |
| CPX-02 | §12, design 11.2 | Ratio or work-counting test for group by. | P1 required | DONE | Earlier local timings remain in the measurement history. The default suite now counts normalized grouping component comparisons and row-local grouped sum updates separately. At 1,000 and 2,000 rows each counter measured 1,000 and 2,000 with independently checked partitions and sums. | pending |
| CPX-03 | §12 | Replace the `Column.get` bound in `test_large_windows` with counts of queue comparisons and total updates. | P1 required | DONE | Default-suite tests bound deque comparisons at 2n and assert one update per valid incoming or outgoing cell for Int64 and Float64 rolling sums and means. An isolated rescan failed the comparison bound with correct values. The existing Column.get test remains an independent read-efficiency check. | pending |
| CPX-04 | §12 | Provide the seams (key function or comparison parameter) that counting tests need. | P2 recommended | DONE | Test-only wrappers instrument the existing _hash_key, _distinct_key, _compare_rows, _Extreme.dominates and integer/float accumulator methods. No production instrumentation API was needed. | pending |

### MF1

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| MF1-01 | §7 fault injection | Fault tests for temporary-file creation, each write, partial write, close, full disk, cleanup and retry. Implemented by PP-5. | P1 required | DONE | Patch 05 (`5df4722`) covered collisions and exhaustion, permission changes, replacement, cleanup and retry. PP-5 now covers metadata, creation, every write, flush, close and both short and partial writes. Separate cleanup faults verify exception notes and the retained temporary file when unlink fails. | `d94c561` |
| MF1-02 | §7 | Split `read_mf` into opening and `decode_mf(stream, size)`. Run unit and fuzz tests from memory and keep the byte sweep under mutation. | P2 recommended | DONE | read_mf owns the file and delegates to the bounded stream decoder. Corruption and fuzz tests use BytesIO. The unchanged exhaustive sweep is selected under mutmut. Patch 21 confirmed that the sweep runs under mutmut. See MUT-13. | `18ab6fe` |
| MF1-03 | §7 | State in `docs/mf1-format.md` which failures the writer survives (no `fsync`). | P2 recommended | DONE | Design 8.6 and the MF1 specification document the no-fsync durability boundary (`5df4722`). Patch 08 details pre-replacement failures, short writes, ENOSPC, failed cleanup and canonical retries. | `d94c561` |
| MF1-04 | §7, §13 Bug 2 | Test file metadata, not only bytes. See BUG-02. | P1 required | DONE | File modes are checked by the BUG-02 tests, `test_replacement_is_private_until_its_permissions_are_set`, `test_special_mode_bits_are_not_copied` and `test_new_file_matches_an_ordinary_file`. | `5df4722` |

### Global invariant verification

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| INV-01 | §7, §6, design 7.2 | Debug mode in `Column` that checks every column at construction, enabled in `tests/conftest.py`. Or remove the promise from design 7.2. | P1 required | DONE | Both constructors use _init_storage. Pytest enables DEBUG_INVARIANTS. Construction fault injection and the computation/decode integration test exercise the hook. | `0e82e4d` |
| INV-02 | §9 | Remove explicit `_column.check_invariants()` calls once INV-01 exists. | P2 recommended | DONE | Removed redundant post-operation checks. Explicit validation calls still test deliberately corrupted columns. | `0e82e4d` |

### CI and type checking

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| CI-01 | §4.C, §14 | Type checker in CI. See ARC-21. | P2 recommended | DONE | `.github/workflows/ci.yml` runs `uv run --locked mypy miniframe tests` as a required step. The restricted package-plus-storage-test step and the informational `continue-on-error` step were removed. Verified locally with the same command. Remote CI was not run in Patch 22. | pending |
| CI-02 | §7 table | Enforce the coverage target with `--cov-fail-under`. | P2 recommended | DONE | `[tool.coverage.report] fail_under = 90` in `pyproject.toml` applies to the CI step `pytest --cov=miniframe --cov-branch` and to local runs. A partial run below 90% failed with the gate. Not run remotely. | pending |

### Documentation and README

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| DOC-01 | §6, §14 | README names Python 3.12 and has a stale Status line. | P1 required | DONE | The README names Python 3.14. Its Status section states the implemented scope, both LOC results and points to this tracker. A Development section lists the CI commands, profiles, both opt-in benchmark modules and the `cloc --by-file miniframe` command for the core count. | pending |
| DOC-02 | §6 | Mention the excluded `tests/benchmarks/` in the README. | P2 recommended | DONE | The README explains that `tests/benchmarks/` is excluded from the default run, gives the command to run it and names the deterministic `tests/test_complexity.py` checks. | pending |
| DOC-03 | §3 | Name the Arrow Columnar Format version in design 7.3. | P2 recommended | DONE | Design 7.3 names Apache Arrow Columnar Format version 1.0, the validity bitmap and 32-bit Utf8 offsets, and pyarrow 26.0.1 from `uv.lock` as the oracle. It also states the import-time platform check correctly. | pending |
| DOC-04 | §4 | Design 8.4 still says rolling Float64 sums are recomputed periodically. The code keeps an exact sum. | P2 recommended | DONE | Design 8.4 and 8.5 explain exact reversible totals and the linear sliding algorithms. | `f3350aa` |
| DOC-05 | §4 | Redraw figure 1: IO beside the public API. | P2 recommended | DONE | `docs/assets/miniframe-architecture.svg` replaces the PNG. IO stands beside the public API, returns DataFrame and builds Column, and no compute layer depends on it. The design section 6 text and caption say the same. The import claim was checked with grep. | pending |
| DOC-06 | §1, §4 | Count `io/csv_io.py` in design 6.2 and drop the exclusion in 8.7. | P2 recommended | DONE | Design 3.4, 6.2, 8.7. | `a20e240` |
| DOC-07 | §13 Bug 1, §14 | Record the grouped rule in design 8.3 before relying on it. See ARC-04. | P1 required | DONE | Design 4.5, 4.7, 8.3, 8.4. | `a20e240` |
| DOC-08 | §14, §15.1 | Record the final scope and selected extensions in the design document. | P1 required | DONE | Design 3.5, 14. | `a20e240` |
| DOC-09 | §6, §7 | Refresh `docs/testing-audit.md` and `docs/injected-bugs.md`, which still describe `c74832d`. | P1 required | DONE | `docs/testing-audit.md` opens with a final audit of the final source: commands, coverage, mutation scope, fault replay, fuzzing, benchmarks, LOC and limitations. Every older section is labeled with its commit. `docs/injected-bugs.md` opens with the fault replay on the Patch 23 source, labeled as such. The Stage 1 claims that CSV and mutation runs were missing are corrected. | pending |

### CSV (remaining MVP)

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| CSV-01 | §14, design 8.7 | RFC 4180 state-machine reader and the writer. | P1 required | DONE | The reader in `io/csv_io.py` is a four-state character parser with quote metadata, strict quoting and CR, LF and CRLF separators. `test_state_machine` and `test_malformed_quoting` cover its transitions and EOF states (`c6b7733`). Patch 12 adds `write_csv` with its own escaping, null-marker protection for every dtype and atomic replacement. `tests/test_csv_writer.py` checks exact bytes, errors and I/O failures. | `a9ef6c2` |
| CSV-02 | §14 | Type inference, Int64 before Float64 before Boolean, consistent with cast rules for `nan` and `1e-400`. Test each rule. | P1 required | DONE | `test_inference` covers every priority, limits, `nan` and `1e-400` using the strict cast helpers. Explicit schemas, conversion failures and the CSV-only nonfinite tokens have separate tests. Design 8.7. | `c6b7733` |
| CSV-03 | §14 | Round-trip property with commas, quotes, line breaks, Unicode and all three line endings. | P1 required | DONE | `test_full_schema_roundtrip` generates all five dtypes, nulls, empty frames, commas, quotes, line breaks, Unicode, marker collisions, extreme numbers and all three record endings, comparing signed zeros and NaN explicitly. `test_writer_matches_standard_csv_reader` checks the written records independently. | `a9ef6c2` |
| CSV-04 | §14 | Differential test against Python's `csv` module on generated files. | P1 required | DONE | `test_parser_matches_standard_csv_module` compares generated records with `csv.reader` for all three separators and checks `read_csv` with String columns. | `c6b7733` |
| CSV-05 | §14 | Fuzz arbitrary bytes: result or documented error, never a hang. | P1 required | DONE | `test_arbitrary_bytes_give_a_frame_or_documented_error` passes bytes and syntax fragments through `read_csv`. Only ComputeError, SchemaError and ShapeError are accepted. The parser makes one pass. | `c6b7733` |
| CSV-06 | §14 | Name the RFC 4180 corner cases that are not followed. | P1 required | DONE | Design 8.7 lists the reader's deviations and `test_intentional_differences_from_standard_csv_module` pins the main ones. Design 8.7 now also covers the writer's record endings, quote-aware nulls, blank records and rows without columns, with regressions in `tests/test_csv_writer.py`. | `a9ef6c2` |

### Selected extension: direct partitioned windows

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| WIN-01 | §14 extension 2 | Allow `cum_*`, `rolling_*`, `rank`, `shift` directly inside `over`, on top of `Partition`. | P1 selected extension | DONE | All nine window roots reuse Partition and the ordinary evaluator. Regressions check original order, aliases, empty schemas, nested operands, dtypes, overflow, input immutability and categorical re-encoding. | `90965ba` |
| WIN-02 | §14 extension 2 | Differential test against Polars `over` with generated partitions. | P1 selected extension | DONE | test_partitioned_windows_match_polars compares all nine operations against Polars 2.1.0 on generated interleaved composite groups with nulls, NaNs and signed-zero keys. Values and row order compare exactly, with dtype checked per engine. Registry row 17 records scalar and rank differences. | `90965ba` |
| WIN-03 | §14 extension 2 | Property: window per group equals the window on the group's rows copied back, with null and NaN keys. | P1 selected extension | DONE | test_partition_equivalence independently identifies groups by comparing key tuples and reconstructs the result by original row number. It exercises all operations, varied window arguments and nullable Float64 operands with NaNs, infinities and signed zeros. | `90965ba` |

### Selected extension: LazyFrame

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| LZY-01 | §14 extension 1, design 4.8 | LazyFrame, logical plan, `collect` and `explain`. | P1 selected extension | DONE | `miniframe/lazy` holds immutable typed plan nodes, execution through the eager API and `explain`. `tests/test_lazy_frame.py` covers every transformation, deferred and construction errors, argument snapshots, shared branches, genuine laziness, child order and exact explain text. Optimization rules are LZY-02 to LZY-05. | `5f02d51` |
| LZY-02 | §14, design 8.8 | Predicate pushdown. | P1 selected extension | DONE | `_Optimizer.push_predicates` moves proven-safe filters below Select, WithColumns, the left input of inner and left joins and the right input of inner joins, using the join layout shared with the eager join. `tests/test_lazy_pushdown.py` checks exact plans and rows for 11 movements and 31 barriers. Design 8.8. | `06c3411` |
| LZY-03 | §14, design 8.8 | Projection pushdown. | P1 selected extension | DONE | `_Optimizer.push_projections` propagates required columns and inserts ordered Selects before operations that copy data. Tests check exact plans for 19 pipelines, join pruning with stable suffixes, zero-column frames, 34 failing queries, nine String storage-limit cases and unused scalars that fail to evaluate. Design 8.8. | `06c3411` |
| LZY-04 | §14, design 8.8 | Merge consecutive filters. | P1 selected extension | DONE | `_rewrite_filter` in `lazy/optimizer.py` merges filters whose predicates are proven unable to fail under a known schema. `tests/test_lazy_optimizer.py` checks merged plans and rows for 18 safe pairs, chains and the Kleene truth table, and that 14 unsafe pairs, unknown schemas and separated filters stay apart. Design 8.8. | `21b7eef` |
| LZY-05 | §14, design 8.8 | Constant folding. | P1 selected extension | DONE | `fold_constants` evaluates scalar-only nodes through `evaluate_expr` and keeps the resulting dtype. Tests cover 31 folded constants, operands inside context-dependent expressions, every expression-bearing plan node, expressions that must not fold, and failing constants kept for `collect`. Design 8.8. | `21b7eef` |
| LZY-06 | §14 | Property: optimized, unoptimized and eager results agree on generated plans. | P1 selected extension | DONE | `test_generated_pipelines_match_eager` (`5f02d51`), `test_generated_rewrites_match_eager` (`21b7eef`), `test_generated_projections_match_eager` and `test_generated_join_pushdown_matches_eager` compare eager, unoptimized and optimized results. The last three verify that their rules fired, and repeated optimization must give an equal plan. | `06c3411` |
| LZY-07 | §14 | Each rule tested where it applies and where it must not. | P1 selected extension | DONE | All four rules have positive and negative tests of plan structure in `tests/test_lazy_optimizer.py` (`21b7eef`) and `tests/test_lazy_pushdown.py`, with first-error comparisons and generated properties. | `06c3411` |
| LZY-08 | §14, design 10.8 bug 12 | Sabotage that pushes a predicate to the right side of a left join must be caught. | P1 selected extension | DONE | Moving right-side predicates below a left join was injected into `_join_sources` in an isolated copy. Control: 6 passed. Injected: the same 6 failed. A probe returned (1, None), (2, 20), (3, None) for `score > 10` instead of (2, 20). `test_pushing_into_the_right_of_a_left_join_would_be_wrong` also builds the bad plans explicitly, including `is_null` with a residual filter. `docs/injected-bugs.md` row 12. Patch 21 repeated the production fault in `_join_sources` on the current optimizer: 332 passed in control and 8 failed, including the null-accepting `left-null` counterexample. | `06c3411` |

### Alternative extensions not selected

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| ALT-01 | §14 extension 3 | Date and Datetime types. | P4 alternative | NOT APPLICABLE | Not part of the selected scope. | — |
| ALT-02 | §14 extension 4 | As-of, semi and anti joins. | P4 alternative | NOT APPLICABLE | Not part of the selected scope. | — |

### Algorithmic core size

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| LOC-01 | §1, §2, §15.1 | Reach at least 3,000 genuine algorithmic lines under the appendix A classification. | P1 required | DONE | Counted with `cloc --quiet --by-file miniframe` (cloc 2.10) under the Appendix A file-level classification: 2,658 lines in core files, 3,218 with the instructor's judgment files `expr.py` and `frame.py`, and 3,557 with the new judgment files `lazy/plan.py`, `lazy/explain.py`, `io/_atomic.py` and `io/_path.py`. The requirement holds even without any new judgment file. The supplementary strict heuristic of Patch 23, which is not an instructor requirement, gives 2,142. No code was added to raise the count (design 6.2, testing-audit). | pending |
| LOC-02 | §2, appendix A | Keep excluding the `Series` facade, sort-merge oracle, exports and error declarations from the count. | P1 required | DONE | The cloc classification excludes `series.py`, `lazy/frame.py`, the package exports, `errors.py` and the 49-line sort-merge oracle in `ops/join.py` (from `_sorted_valid_rows` up to `_names`, counted by piping that range to cloc). Testing-audit lists every file with its decision. | pending |

### Final validation and audit

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| FIN-01 | §11, design 10.7 | Full mutmut run on configured and other core modules, 100% survivors analysed. | P1 required | PARTIAL | Patch 21 ran all 4,635 mutants of Campaign A (9 configured modules) and B (8 further modules) on `ccc3d25` and analysed all 175 survivors: 33 genuine and killed by new tests, 114 equivalent, 4 non-contractual, 24 unreachable. Campaign A scored 88.54% strict and 95.57% instructor-comparable, against the 80% target. Not rerun after the Patch 22 refactoring. The fault catalogs were replayed on the Patch 23 source (FIN-03), and the sort module changed in Patch 23.1 had a targeted mutmut run (STY-11). The full rerun waits for the frozen source. | `ff014ea` |
| FIN-02 | §7, design 10.7 | Final coverage with explained exclusions. | P1 required | DONE | Final ci-profile run: statements 3,243/3,256 (99.60%), branches 1,251/1,268 (98.66%), 99.34% combined, with no project exclusions. Two new tests cover the production `Column` branch and the lazy join schema error. Every remaining line and arc is explained in testing-audit as a platform guard, exhaustive match or defensive path. | pending |
| FIN-03 | §12, design 10.8 | Replay the injected-bug catalogue and the 18 instructor sabotages. | P1 required | DONE | Replayed on the Patch 23 source (`8e9e347` plus the Patch 23 changes), before the Patch 23.1 sort-comparator change, with a passing control for each fault: instructor sabotages 18/18, design faults 12/12, historical gap faults 13/13 and survivor-derived faults 18/18 (injected-bugs, final replay). | pending |
| FIN-04 | §7, design 11 | Final benchmark and asymptotic report. | P1 required | DONE | Patch 23.1 adds the opt-in `tests/benchmarks/test_scale_benchmarks.py` for every design 11.1 scenario at the documented sizes. These cover: sort at 10³ to 10⁶ rows with 1 and 3 keys and 0% and 30% nulls; hash against sort-merge join at 10⁵ and 10⁶ rows with 1%, 50% and 100% selectivity, all-equal skew and an end-to-end frame join; group by over 10⁶ rows with 10, 10³ and 10⁵ groups and 1 or 5 aggregates; rolling windows of 10 and 1,000 against a naive scan; filters at three selectivities and arithmetic over 10⁶ rows; MF1 and CSV round trips of 10⁶ rows; and Int64 and String column memory against lists. All 55 passed in 1,395 s on an i5-13500H. Each result is checked against a Python oracle. After the join and group-by oracles were strengthened to compare complete pair lists, joined rows and all five aggregates, those 19 cases were rerun and passed in 922.5 s. Times, traced peaks, file sizes and scaling are reported in testing-audit. Sort doubles by 1.9 to 2.3 from 5·10⁵ to 10⁶ rows, and rolling time does not depend on the window. The small-input module passed 23 tests, and the deterministic work-count bounds pass in every run. | pending |
| FIN-05 | §7, §15.3 | Verify design document, register, oracles and tests agree. | P1 required | DONE | The 18 deviation-register cases and the design-ID consistency test pass. All 37 classes and functions listed in the design API sections exist in `miniframe`. The README examples run, and their printed plans match the documented text exactly. Patch 23 added contract docstrings to the 15 undocumented DataFrame and Expr operations. The remaining undocumented public members are the LazyFrame builders, which the class docstring describes as the DataFrame transformations, and simple shape and name properties. | pending |
| FIN-06 | §14 | Replay all H1 to H5 tests and PP1 to PP6 on the final commit. | P1 required | DONE | H1 to H5 and PP1 to PP6 were selected and run under the ci profile on the Patch 23 source: 245 passed. They are part of the full suite, which passed under the ci profile on the final Patch 23.1 source (3,015 passed, Patch 23.1 validation). | pending |
