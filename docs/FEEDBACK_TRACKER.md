# MiniFrame feedback tracker

This document tracks every finding of the midterm report (`MIDTERM_FEEDBACK.md`, graded commit `c74832d`), including appendices A to D. It is updated in every feedback patch. Section numbers such as §4.A refer to that report. "Design" refers to `design-doc.md`.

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
| DONE | 22 |
| PARTIAL | 5 |
| Outstanding (TODO and IN PROGRESS) | 153 |
| DEFERRED | 0 |
| NOT APPLICABLE | 2 |
| Current algorithmic core, local estimate | 2,371 |
| Remaining deficit to 3,000, local estimate | 629 |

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

### Local measurements (patch 01, uncommitted, not verified by the instructor)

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
| `uv run ruff format --check .` | fails only on the untracked `docs/MIDTERM_FEEDBACK.md`, whose Python samples are not formatted. All other files pass. |
| `uv run pytest tests/test_groupby.py tests/test_window.py tests/test_expr.py tests/test_eval.py -q` | 387 passed |
| `uv run pytest -q` | 1,292 passed |
| `HYPOTHESIS_PROFILE=ci uv run pytest -q` | 1,292 passed |
| `HYPOTHESIS_PROFILE=ci uv run pytest -q tests/test_partition.py tests/test_grouped_context.py` | 200 passed |
| `git diff --check` | passed |
| Opt-in benchmarks | 24 passed |
| H1 tests on the code of `c74832d` | 3 failed, as intended |
| Ten injected faults in the grouped evaluation | 10 detected |

## Findings

### Confirmed bugs

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| BUG-01 | §13 Bug 1, §4.A, H1 | Evaluate non-row-local operands of `GroupBy.agg` and `Expr.over` inside the group. Implemented by ARC-01 to ARC-06. | P0 defect | DONE | `ops/groupby.py` (`Partition`, `reduce_groups`), `eval.py` (`evaluate_grouped`). Tests `test_h1_nested_reduction_inside_agg_is_computed_per_group`, `test_h1_window_inside_agg_restarts_in_each_group` (`test_groupby.py`), `test_h1_window_inside_over_restarts_in_each_group` (`test_window.py`): all three fail on `c74832d` code and pass now. | pending |
| BUG-02 | §13 Bug 2, H3, §7 | `write_mf` must give a new file the umask default mode and keep the mode of an existing file. Add H3. | P0 defect | TODO | — | — |
| BUG-03 | §13 Bug 3, H2, §4.B | Choose one Int64 overflow rule for every sum, write it in design 8.5 and 10.2, implement it once, add H2. Needs PP-2, PP-3, ORC-01. | P0 defect | TODO | — | — |
| BUG-04 | §13 Bug 4, H4 | Decide in design 5.2 whether Booleans are ordered. Let one function decide orderable dtypes for `min`, `max`, `cum_*`, `rolling_*`, comparisons, `sort` and `rank`. Add H4 and update the twelve test items that assert rejection. | P0 defect | TODO | — | — |
| BUG-05 | §13 Bug 5, H5, §10 | Reject `set`, `str` and `bytes` columns in `DataFrame` and `Series` with `TypeError`. State accepted containers in design 4.6. Add H5, one negative test per constructor and input kind. | P0 defect | TODO | — | — |

### Architecture cluster A: grouped evaluation context

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| ARC-01 | §4.A design change | Introduce one `Partition` (group of each row, rows of each group, first rows) built once per grouped operation and shared by `agg` and `over`. | P1 required | DONE | `ops/groupby.py`. `tests/test_partition.py` (invariants, key semantics, errors), `test_one_partition_serves_every_aggregate`. | pending |
| ARC-02 | §4.A fast path plus general path | Classify row-local expressions conservatively. Evaluate them once, evaluate all others per group. | P1 required | DONE | `expr.is_row_local`, `eval.evaluate_grouped`. `tests/test_grouped_context.py`: `test_classifier_*` (behavioural witness per AST node, completeness over all node classes), `test_unknown_nodes_never_take_the_fast_path`, `test_row_local_operands_never_gather_groups`. | pending |
| ARC-03 | §4.A | Check that the two paths agree. | P1 required | DONE | `tests/test_grouped_context.py`: `test_fast_and_general_paths_agree`. Also run ad hoc with 2,500 examples. | pending |
| ARC-04 | §4.A, §13 Bug 1 | Record the chosen design and its reason in design 8.3. | P1 required | DONE | Design 4.5, 4.7, 8.3, 8.4, 9, 10.2, 12. | pending |
| ARC-05 | §4.A, §13 Bug 1 | Make `agg` and `over` follow one rule for nested reductions. `over` previously raised `ShapeError`. | P1 required | DONE | Both call `evaluate_grouped`. `tests/test_grouped_context.py`: `test_aggregates_see_only_their_group` (17 cases, both contexts). | pending |
| ARC-06 | §4.A, §11 group 1 | Define the remaining nesting limit: `over` inside a grouped aggregate, and aggregation or `over` inside `over` keys, raise `ShapeError` regardless of data. | P1 required | DONE | Design 4.5, 4.10, register row 10. `tests/test_grouped_context.py`: `test_nested_over_is_rejected`, `test_over_keys_reject_grouped_expressions`. | pending |
| ARC-07 | §7 oracles, §13 Bug 1 | Replace the assertion at `tests/test_groupby.py:93` that encoded the whole-table result. | P1 required | DONE | `test_nested_sum_repeats_the_group_total_on_every_group_row`. | pending |

### Architecture cluster B: one reduction, one rule

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| ARC-10 | §4.B design change | One registry of reductions (`ReductionSpec`): output dtype and `SchemaError`, accumulator factory (`update`, `finish`, `remove`), empty value. Removes the dtype rules duplicated in `eval._REDUCTIONS` and `groupby._reduction` and the three different error messages. | P1 required | TODO | — | — |
| ARC-11 | §4.B | Document the `_Accumulator` contract: nulls, repeated `finish`, decimal precision. | P2 recommended | TODO | — | — |
| ARC-12 | §4.B, §11 group 3 | Let `_Welford` set its own decimal precision so that a cumulative variance cannot use 28 digits. | P2 recommended | TODO | — | — |
| ARC-13 | §4.B invariant check | Contract test: every reduction gives the same value or error in every context. See PP-3. | P1 required | TODO | — | — |
| ARC-14 | §4.B | Remove the Series kernels in favour of accumulators, or keep them as a fast path tested against the registry. | P2 recommended | TODO | — | — |

### Architecture cluster C: storage typing and validation errors

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| ARC-20 | §4.C design change | One storage class per dtype, or the lighter variant: one checked accessor per storage kind. Removes the 26 `typing.cast` calls on storage. | P2 recommended | TODO | — | — |
| ARC-21 | §4.C, §14 | Run mypy or pyright in CI over package and tests. mypy 2.4.1 reported 56 errors in 10 package files. See CI-01. | P2 recommended | TODO | — | — |
| ARC-22 | §4.C | Give validation its own `InvariantViolation` so that `AssertionError` means only a bug. Map it in the MF1 reader and writer. | P2 recommended | TODO | — | — |
| ARC-23 | §4.C invariant check | Reader test that injects an internal error into validation and requires that it is not reported as `CorruptedFileError`. | P2 recommended | TODO | — | — |

### Semantic decisions to write down

Each item needs the same answer in the design document, code, tests and register.

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| DEC-01 | §4 decisions row 1 | A reduction in `select` repeats on every row. | P1 required | DONE | Kept. Design 4.5, register row 9. `tests/test_grouped_context.py`: `test_selected_reduction_repeats_on_every_row_unlike_polars`. | pending |
| DEC-02 | §4 decisions row 2, §4.A | A reduction of a literal or nested reduction uses the broadcast scalar. | P1 required | DONE | Kept, with rationale. Design 4.5, register row 9. `tests/test_grouped_context.py`: `test_literal_reductions_span_their_context`, `test_scalar_broadcast_deviates_from_polars`. | pending |
| DEC-03 | §4 decisions row 3 | Output name ignores inner aliases and literal-first operands. | P1 required | TODO | — | — |
| DEC-04 | §4 decisions row 4 | NaN is the largest value in `min`, `max`, `cum_max`, `rolling_*`. | P1 required | TODO | — | — |
| DEC-05 | §4 decisions row 5, §7 | NaN comparisons are IEEE 754. Register row 7 is wrong: Polars 2.1.0 and DuckDB 2.0.0 answer `NaN == NaN` with true. Name the oracle each rule follows. | P1 required | TODO | — | — |
| DEC-06 | §4 decisions row 6 | Strictness of single-value casts (`1.5` to Int64, `2**53 + 1` to Float64, `nan`, `inf`, `1e-400` strings). | P1 required | TODO | — | — |
| DEC-07 | §4 decisions row 7 | Supported casts, including that support is checked by dtype even for empty columns. | P1 required | TODO | — | — |
| DEC-08 | §4 decisions row 8 | Int64 against Float64 compares exactly. | P1 required | TODO | — | — |
| DEC-09 | §4 decisions row 9 | Right join layout, key names and row order. Register row 6 covers only the full join. | P1 required | TODO | — | — |
| DEC-10 | §4 decisions row 10 | Exact float sums against oracle rounding. | P1 required | TODO | — | — |
| DEC-11 | §4 decisions row 11 | Positional access: `Series[-1]` and out-of-range `slice` raise. See API-02, API-03. | P1 required | TODO | — | — |
| DEC-12 | §11 group 4 | Which of two tied zeros `min` and `max` return. See MUT-04. | P2 recommended | TODO | — | — |

### API design

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| API-01 | §4 API | Add `TypeError`, `ValueError` and `IndexError` to the error contract of design 4.10. | P2 recommended | TODO | — | — |
| API-02 | §4 API | Position errors in the user's terms, for example `row 5 out of range for length 1`. | P2 recommended | TODO | — | — |
| API-03 | §4 API | `Column` checks positions itself before any storage read. Run index tests on columns with and without nulls. | P2 recommended | TODO | — | — |
| API-04 | §4 API | `Series` and expressions raise one class for the same misuse (`+ "x"`, `& 1`). | P2 recommended | TODO | — | — |
| API-05 | §4 API | Decide how `read_mf` reports `OSError`, in particular a missing file. | P2 recommended | TODO | — | — |
| API-06 | §4 API | Accept and document the same path kinds in `read_mf` and `write_mf` (file descriptor, `bytes` path). | P2 recommended | TODO | — | — |
| API-07 | §4 API, §10 | `write_mf` into a missing directory must name the destination, not the temporary file. Add the missing negative test. | P2 recommended | TODO | — | — |
| API-08 | §4 API | Docstrings for `rank` result dtypes, `DataFrame.equals`, `shift` direction, and one wording for `n_unique`. | P2 recommended | TODO | — | — |
| API-09 | §4 API | Export `GroupBy`. Publish one cell-value type instead of private `_Scalar` and `Column` in public signatures. See STY-02. | P2 recommended | TODO | — | — |
| API-10 | §4 API | Empty column names: reject in the constructor or allow in MF1, and document in design 4.9. | P2 recommended | TODO | — | — |
| API-11 | §4 API | Describe the typed null in design 4.5. Reject or document `fill_null(None)`. | P2 recommended | TODO | — | — |

### Code quality and maintainability

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| STY-01 | §5 | Read-only `Column.storage` and `validity`. Remove underscores from helpers that other modules import. | P2 recommended | TODO | — | — |
| STY-02 | §5 | One name per concept: cell value, mode flags passed by keyword, unit in every offset and length name. | P2 recommended | TODO | — | — |
| STY-03 | §5 | Use `window_size` and `min_periods` throughout. Rename `periods` to a verb. | P2 recommended | TODO | — | — |
| STY-04 | §5, §3 | One shared root-aggregation traversal used by `Expr.over` and `GroupBy.agg`. | P2 recommended | DONE | `expr.root_aggregation` replaces `is_root_aggregation` and both inline loops. `test_expr.py::test_reduction_metadata`, `test_window.py::test_expr_composition_and_scalar_broadcast`. | pending |
| STY-05 | §5 | Document cross-field invariants of `_FloatTotal`, `_SlidingTotal` and `_StringStorage` at their declarations. Rename `_FloatTotal.total`. Separate the Int64 window total. | P2 recommended | TODO | — | — |
| STY-06 | §5 | Named tuples for the sort key and MF1 descriptor. Explicit markers instead of meaningful `None` in `_REDUCTIONS` and `_lengths`. | P2 recommended | TODO | — | — |
| STY-07 | §5 | Derive repeated constants: `(n + 7) // 8`, typecode `i`, type-inference map, rank methods and join modes. | P2 recommended | TODO | — | — |
| STY-08 | §5 | Delete or justify `DType.__hash__`. | P2 recommended | TODO | — | — |
| STY-09 | §5 | Let the storage builder return validity with values, removing the hidden ordering in `Column.__init__`. | P2 recommended | TODO | — | — |
| STY-10 | §5 | Add `__repr__` to `Series` and `DataFrame`. | P2 recommended | TODO | — | — |
| STY-11 | §11 equivalents | Remove causes of equivalent mutants: Boolean comparator in `ops/sort.py`, one record list instead of `zip(strict=True)` over parallel lists, duplicated conditions and fast paths. | P2 recommended | TODO | — | — |

### Test kinds, oracles and the deviation register

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| ORC-01 | §7 oracles | Rewrite the overflow oracles in `test_aggregate.py` and `test_groupby.py::test_checked_sums` from the design rule, not the code's prefix loop. Depends on BUG-03. | P1 required | TODO | — | — |
| ORC-02 | §7 register, §15.3 | One parametrised test per register row, run on MiniFrame, Polars and DuckDB. | P1 required | PARTIAL | Row 9 only, against Polars: `test_scalar_broadcast_deviates_from_polars`, `test_selected_reduction_repeats_on_every_row_unlike_polars`. Row 10 was probed manually. Rows 1 to 8 remain. | pending |
| ORC-03 | §7 register, §4 | Add the roughly ten unlisted deviations to the register and correct row 7. | P1 required | PARTIAL | Rows 9 and 10 added. See DEC-03 to DEC-11. | pending |
| ORC-04 | §7 register | Optional: keep register rows as data that differential tests import. | P3 optional | TODO | — | — |
| ORC-05 | §7 comparison layer | Make `same` in `test_window.py` compare the sign of zero. Keep `canonical` in `test_join.py` as it is. | P2 recommended | TODO | — | — |
| ORC-06 | §7 table | Add the pandas comparison where semantics agree. | P2 recommended | TODO | — | — |
| ORC-07 | §7 table, §8 | More randomized differential tests. External oracles run mostly on fixed examples. | P2 recommended | PARTIAL | Added `test_grouped_expressions_match_polars`: 11 expression pairs, generated rows, `agg` and `over`. Other areas remain. | pending |
| ORC-08 | §8, design 10.2 | Test `sum of a group equals the sum after filtering on the key` for expressions, not only plain columns. See PP-1. | P1 required | DONE | `test_evaluation_contexts_agree`. | pending |

### Proposed properties

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| PP-1 | §8 PP1, §4.A | Evaluation contexts agree: `agg` equals evaluation on the group's rows, `over` equals `agg` mapped back. | P1 required | DONE | `tests/test_grouped_context.py`: `test_evaluation_contexts_agree` (row-local and cross-row) with independent group selection. Cross-row fails on `c74832d`. Passes with dev (100), ci (500) and an ad hoc 2,500-example run. In a 2,000-example sample 92% of cases had several groups, 84% were interleaved, and old whole-frame evaluation differed in 47% of cross-row cases. | pending |
| PP-2 | §8 PP2 | Integer sums do not depend on row order in any context, with values near 2^62. | P1 required | TODO | — | — |
| PP-3 | §8 PP3 | One reduction gives one result in six contexts. | P1 required | TODO | — | — |
| PP-4 | §8 PP4 | Trees over every row-local operator of design 4.5 agree bit for bit with a row model on special values. The focused PP-1 generator does not replace this. | P1 required | TODO | — | — |
| PP-5 | §8 PP5, §7 | Fail every I/O call of `write_mf` in turn, including partial writes and full disk: destination unchanged, no temporary file, retry succeeds. See MF1-01. | P1 required | TODO | — | — |
| PP-6 | §8 PP6, §10 | Every expression, including ill-typed ones, in every context ends in a result or a documented error. See FUZ-01. | P1 required | TODO | — | — |

### Generator coverage

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| GEN-01 | §8 generator reach | Widen `tree_cases`: division, unary minus, all comparisons, `~`, `is_null`, `fill_null`, `cast`, aggregates, windows, `over`. Fewer depth-0 trees and empty inputs. See PP-4. | P1 required | PARTIAL | A separate bounded generator in the PP-1 tests covers these nodes as aggregate operands. `tree_cases` is unchanged. | pending |
| GEN-02 | §8 | Use extremes where they matter: group-by values, join keys, window values. | P1 required | TODO | — | — |
| GEN-03 | §8 | Reach declared sizes: the group partition test never exceeded 26 of 40 rows. | P2 recommended | TODO | — | — |
| GEN-04 | §8 | Draw rolling window sizes from 1 to the column length so that windows slide. | P2 recommended | TODO | — | — |
| GEN-05 | §8 | `join_tables`: draw a float key per row so that different float keys meet. | P1 required | TODO | — | — |
| GEN-06 | §8 | State machines: generated arguments for filter, with_columns, sort flags, group by, every join mode. Fewer zero-column and zero-row states. | P2 recommended | TODO | — | — |

### Hypothesis reproducibility

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| REP-01 | §8 reproducibility | Derandomize only the mutation profile. Twenty properties and both machines are derandomized everywhere. | P1 required | TODO | The new properties follow the active profile and add no override. | — |
| REP-02 | §8 | Enable `print_blob`. | P2 recommended | TODO | — | — |
| REP-03 | §8 | Keep every found failure as an `@example`. Consider caching the example database in CI. | P2 recommended | TODO | — | — |

### Expression, schema and file fuzzing

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| FUZ-01 | §7, §8, §10, design 10.6 | Random schemas and expressions, including ill-typed ones, raise only documented errors. Implemented by PP-6. | P1 required | TODO | — | — |
| FUZ-02 | §8 fuzzing | Add the planned MF1 timeout check. | P2 recommended | TODO | — | — |
| FUZ-03 | §10 | Positional access (`Series[i]`, `slice`) raised the only uncontrolled exceptions in the instructor's 16,000 trees. See API-01, API-02, DEC-11. | P2 recommended | TODO | — | — |

### Test readability

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| RDB-01 | §9 | Split act-assert-act-assert tests (81 of 239), starting with `test_frame.py::test_project_and_replace`. | P2 recommended | TODO | Existing tests are unchanged, apart from one nested-sum assertion split out of `test_key_and_operand_evaluation`. | — |
| RDB-02 | §9, §10 | Add `match=` with the library message to ambiguous `pytest.raises` (132 of 173 check only the type), always for `TypeError` and `ValueError`. | P1 required | TODO | New tests use `match=`. The existing tables are unchanged. | — |
| RDB-03 | §9 | Give every lambda table row a `pytest.param` id. | P2 recommended | TODO | New tables use ids. The existing tables are unchanged. | — |
| RDB-04 | §9 | Name MF1 offsets or build files from named fields. | P2 recommended | TODO | — | — |
| RDB-05 | §9 | Replace or delete `test_errors.py:28-46`, which tests Python itself. | P2 recommended | TODO | — | — |
| RDB-06 | §9 | Shared helpers: `assert_frame_consistent`, frame snapshot, named corruption helpers. Stop reaching into private fields. | P2 recommended | TODO | — | — |
| RDB-07 | §9 | Build join test inputs with `Column.from_list`. | P2 recommended | TODO | — | — |

### Negative-scenario matrix

One item per missing or partly covered operation in the section 10 matrix. All guards work on `c74832d`, so these are missing tests.

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| NEG-01 | §10 constructors | `DataFrame(...)`: Int64 overflow. The wrong-type cell is BUG-05. | P1 required | TODO | — | — |
| NEG-02 | §10 | `df[name] = ...` raises `TypeError` on `DataFrame`. | P1 required | TODO | — | — |
| NEG-03 | §10 filter | Unknown column. | P1 required | TODO | — | — |
| NEG-04 | §10 filter | Int64 overflow. | P1 required | TODO | — | — |
| NEG-05 | §10 filter | Input unchanged after failure. | P1 required | TODO | — | — |
| NEG-06 | §10 sort | Unknown column. | P1 required | TODO | — | — |
| NEG-07 | §10 sort, sabotage 16 | A set of keys raises `TypeError`. See SAB-16. | P1 required | TODO | — | — |
| NEG-08 | §10 sort | Input unchanged after failure. | P1 required | TODO | — | — |
| NEG-09 | §10 unique, sabotage 17 | Unknown column raises `ColumnNotFoundError`. | P1 required | TODO | — | — |
| NEG-10 | §10 unique | Input unchanged after failure. | P1 required | TODO | — | — |
| NEG-11 | §10 drop_nulls | Wrong argument type. | P1 required | TODO | — | — |
| NEG-12 | §10 drop_nulls | Input unchanged after failure. | P1 required | TODO | — | — |
| NEG-13 | §10 drop, rename | Input unchanged after failure. | P1 required | TODO | — | — |
| NEG-14 | §10 head, tail | Input unchanged after failure. | P1 required | TODO | — | — |
| NEG-15 | §10 vstack | Input unchanged after failure. | P1 required | TODO | — | — |
| NEG-16 | §10 join, §12 sabotage 6 | Key dtype mismatch is checked by a single table row. Add independent cases for `on` and `left_on`/`right_on`. | P2 recommended | TODO | — | — |
| NEG-17 | §10 group_by.agg | Boolean `mean`, `var`, `std`. See MUT-02. | P1 required | TODO | New tests cover Boolean `sum` and Boolean operands under windows, not these three reductions on a plain column. | — |
| NEG-18 | §10 over | Boolean `mean`, `var`, `std`. See MUT-02. | P1 required | TODO | As NEG-17. | — |
| NEG-19 | §10 over | Int64 overflow. | P1 required | DONE | `tests/test_grouped_context.py`: `test_failed_evaluation_leaves_the_input_unchanged[spread-sum]`. | pending |
| NEG-20 | §10 over | Input unchanged after failure. | P1 required | DONE | Same test and `test_invalid_operands_fail_with_and_without_rows`, physical snapshots. | pending |
| NEG-21 | §10 rolling | Unknown column. | P1 required | TODO | — | — |
| NEG-22 | §10 rolling, sabotage 18 | String and Categorical operands. See SAB-18. | P1 required | TODO | — | — |
| NEG-23 | §10 rolling | Input unchanged after failure. | P1 required | TODO | — | — |
| NEG-24 | §10 cum | Unknown column. | P1 required | TODO | — | — |
| NEG-25 | §10 cum | Input unchanged after failure. | P1 required | TODO | — | — |
| NEG-26 | §10 positional access | `Series[i]` and `slice` out of range on columns without nulls. See API-03. | P1 required | TODO | — | — |
| NEG-27 | §10 what to do | One helper that checks error type, exact message and unchanged input. | P2 recommended | TODO | — | — |

### Mutation-testing gaps

The ten groups of section 11 and appendix D. Local targeted mutmut runs (mutmut 3.8.1, mutation profile, scratch copy) covered the functions changed by this patch only.

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| MUT-01 | §11 group 1 | Nested reduction inside `over` silently computed over the whole table (14 mutants). | P1 required | DONE | The mutated `in_partition` code no longer exists. PP-1, `test_nested_over_is_rejected` and ten injected faults (including whole-frame evaluation) fail as expected. In the local run no `evaluate_grouped` mutant survives, and the two `_reduce_within_groups` survivors only change `typing.cast` arguments. | pending |
| MUT-02 | §11 group 2 | `mean`, `var`, `std` of Boolean in group by and `over` (6 mutants). | P1 required | TODO | Local run: the six `_reduction` mutants still survive. | — |
| MUT-03 | §11 group 3 | `var().over(k)` without 50-digit precision (1 mutant). | P1 required | DONE | `window.over` is gone, `reduce_groups` sets the context. `test_grouped_variance_uses_extended_precision`. No `reduce_groups` mutant survives. Accumulator-level fix is ARC-12. | pending |
| MUT-04 | §11 group 4 | Tied zeros in grouped `max` and `min` (2 mutants). | P1 required | TODO | Local run: both `_Extreme.update` mutants still survive. | — |
| MUT-05 | §11 group 5 | MF1 limits at their documented values (9 mutants). | P1 required | TODO | — | — |
| MUT-06 | §11 group 6 | Writer file-size check uses all columns (1 mutant). | P1 required | TODO | — | — |
| MUT-07 | §11 group 7 | A set of Booleans as `descending` flags (1 mutant). | P1 required | TODO | — | — |
| MUT-08 | §11 group 8 | Reader keeps the file-system error message (1 mutant). | P1 required | TODO | — | — |
| MUT-09 | §11 group 9 | `lit(1).cum_sum()` returns values (1 mutant). | P1 required | DONE | `test_aggregates_see_only_their_group[literal-window]` evaluates it. The cumulative-height mutant of `evaluate_expr` is killed in the local run. | pending |
| MUT-10 | §11 group 10 | Alias kept in `col("a").sum().alias("total").over("k")` (1 mutant). | P1 required | DONE | `test_over_aliases_name_the_output` builds the expression inside the test. Injected alias loss fails 16 tests. | pending |
| MUT-11 | §11 | `ops/sort.py` scored 78.9%, below the 80% target. See STY-11, MUT-07. | P1 required | TODO | — | — |
| MUT-12 | §11, §9 | 282 survivors change only message text. See RDB-02. | P2 recommended | TODO | — | — |
| MUT-13 | §7, §11 | Judge the MF1 reader with its exhaustive test under mutation. See MF1-02. | P2 recommended | TODO | — | — |

### Sabotages

15 of 18 were detected at the midterm.

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| SAB-15 | §12 sabotage 15 | Undetected: quadratic hash join. See CPX-01. | P1 required | TODO | — | — |
| SAB-16 | §12 sabotage 16 | Undetected: `sort` accepts a set. See NEG-07. | P1 required | TODO | — | — |
| SAB-18 | §12 sabotage 18 | Undetected: rolling dtype guard narrowed. See NEG-22. | P1 required | TODO | — | — |
| SAB-17 | §12 sabotage 17 | Partially detected: only through the string-subset row. See NEG-09. | P1 required | TODO | — | — |
| SAB-06 | §12 sabotage 6 | Detected by one table row. See NEG-16. | P2 recommended | TODO | — | — |
| SAB-11 | §12 sabotage 11, §4.B | Detected by one test. See ARC-13, ARC-14. | P2 recommended | TODO | — | — |

### Algorithmic complexity

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| CPX-01 | §12, design 11.2 | Ratio or work-counting test for join. | P1 required | TODO | — | — |
| CPX-02 | §12, design 11.2 | Ratio or work-counting test for group by. | P1 required | TODO | Local before-and-after timings exist for this patch, see the measurements above. They are not an automated check. | — |
| CPX-03 | §12 | Replace the `Column.get` bound in `test_large_windows` with counts of queue comparisons and total updates. | P1 required | TODO | — | — |
| CPX-04 | §12 | Provide the seams (key function or comparison parameter) that counting tests need. | P2 recommended | TODO | — | — |

### MF1

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| MF1-01 | §7 fault injection | Fault tests for temporary-file creation, each write, partial write, close, full disk, cleanup and retry. Implemented by PP-5. | P1 required | TODO | — | — |
| MF1-02 | §7 | Split `read_mf` into opening and `decode_mf(stream, size)`. Run unit and fuzz tests from memory and keep the byte sweep under mutation. | P2 recommended | TODO | — | — |
| MF1-03 | §7 | State in `docs/mf1-format.md` which failures the writer survives (no `fsync`). | P2 recommended | TODO | — | — |
| MF1-04 | §7, §13 Bug 2 | Test file metadata, not only bytes. See BUG-02. | P1 required | TODO | — | — |

### Global invariant verification

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| INV-01 | §7, §6, design 7.2 | Debug mode in `Column` that checks every column at construction, enabled in `tests/conftest.py`. Or remove the promise from design 7.2. | P1 required | TODO | — | — |
| INV-02 | §9 | Remove explicit `_column.check_invariants()` calls once INV-01 exists. | P2 recommended | TODO | — | — |

### CI and type checking

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| CI-01 | §4.C, §14 | Type checker in CI. See ARC-21. | P2 recommended | TODO | — | — |
| CI-02 | §7 table | Enforce the coverage target with `--cov-fail-under`. | P2 recommended | TODO | — | — |

### Documentation and README

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| DOC-01 | §6, §14 | README names Python 3.12 and has a stale Status line. | P1 required | TODO | — | — |
| DOC-02 | §6 | Mention the excluded `tests/benchmarks/` in the README. | P2 recommended | TODO | — | — |
| DOC-03 | §3 | Name the Arrow Columnar Format version in design 7.3. | P2 recommended | TODO | — | — |
| DOC-04 | §4 | Design 8.4 still says rolling Float64 sums are recomputed periodically. The code keeps an exact sum. | P2 recommended | TODO | — | — |
| DOC-05 | §4 | Redraw figure 1: IO beside the public API. | P2 recommended | TODO | — | — |
| DOC-06 | §1, §4 | Count `io/csv_io.py` in design 6.2 and drop the exclusion in 8.7. | P2 recommended | DONE | Design 3.4, 6.2, 8.7. | pending |
| DOC-07 | §13 Bug 1, §14 | Record the grouped rule in design 8.3 before relying on it. See ARC-04. | P1 required | DONE | Design 4.5, 4.7, 8.3, 8.4. | pending |
| DOC-08 | §14, §15.1 | Record the final scope and selected extensions in the design document. | P1 required | DONE | Design 3.5, 14. | pending |
| DOC-09 | §6, §7 | Refresh `docs/testing-audit.md` and `docs/injected-bugs.md`, which still describe `c74832d`. | P1 required | TODO | — | — |

### CSV (remaining MVP)

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| CSV-01 | §14, design 8.7 | RFC 4180 state-machine reader and the writer. | P1 required | TODO | — | — |
| CSV-02 | §14 | Type inference, Int64 before Float64 before Boolean, consistent with cast rules for `nan` and `1e-400`. Test each rule. | P1 required | TODO | — | — |
| CSV-03 | §14 | Round-trip property with commas, quotes, line breaks, Unicode and all three line endings. | P1 required | TODO | — | — |
| CSV-04 | §14 | Differential test against Python's `csv` module on generated files. | P1 required | TODO | — | — |
| CSV-05 | §14 | Fuzz arbitrary bytes: result or documented error, never a hang. | P1 required | TODO | — | — |
| CSV-06 | §14 | Name the RFC 4180 corner cases that are not followed. | P1 required | TODO | — | — |

### Selected extension: direct partitioned windows

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| WIN-01 | §14 extension 2 | Allow `cum_*`, `rolling_*`, `rank`, `shift` directly inside `over`, on top of `Partition`. | P1 selected extension | TODO | Not implemented. `test_direct_windows_still_require_a_root_aggregation` pins the current contract. | — |
| WIN-02 | §14 extension 2 | Differential test against Polars `over` with generated partitions. | P1 selected extension | TODO | — | — |
| WIN-03 | §14 extension 2 | Property: window per group equals the window on the group's rows copied back, with null and NaN keys. | P1 selected extension | TODO | — | — |

### Selected extension: LazyFrame

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| LZY-01 | §14 extension 1, design 4.8 | LazyFrame, logical plan, `collect` and `explain`. | P1 selected extension | TODO | — | — |
| LZY-02 | §14, design 8.8 | Predicate pushdown. | P1 selected extension | TODO | — | — |
| LZY-03 | §14, design 8.8 | Projection pushdown. | P1 selected extension | TODO | — | — |
| LZY-04 | §14, design 8.8 | Merge consecutive filters. | P1 selected extension | TODO | — | — |
| LZY-05 | §14, design 8.8 | Constant folding. | P1 selected extension | TODO | — | — |
| LZY-06 | §14 | Property: optimized, unoptimized and eager results agree on generated plans. | P1 selected extension | TODO | — | — |
| LZY-07 | §14 | Each rule tested where it applies and where it must not. | P1 selected extension | TODO | — | — |
| LZY-08 | §14, design 10.8 bug 12 | Sabotage that pushes a predicate to the right side of a left join must be caught. | P1 selected extension | TODO | — | — |

### Alternative extensions not selected

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| ALT-01 | §14 extension 3 | Date and Datetime types. | P4 alternative | NOT APPLICABLE | Not part of the selected scope. | — |
| ALT-02 | §14 extension 4 | As-of, semi and anti joins. | P4 alternative | NOT APPLICABLE | Not part of the selected scope. | — |

### Algorithmic core size

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| LOC-01 | §1, §2, §15.1 | Reach at least 3,000 genuine algorithmic lines under the appendix A classification. | P1 required | PARTIAL | Local estimate 2,371 of 3,000 (instructor baseline 2,326). | pending |
| LOC-02 | §2, appendix A | Keep excluding the `Series` facade, sort-merge oracle, exports and error declarations from the count. | P1 required | TODO | Applied to the current estimate. Verify at the final audit. | — |

### Final validation and audit

| ID | Feedback reference | Action item | Priority | Status | Verification evidence | Commit |
|---|---|---|---|---|---|---|
| FIN-01 | §11, design 10.7 | Full mutmut run on configured and other core modules, 100% survivors analysed. | P1 required | TODO | — | — |
| FIN-02 | §7, design 10.7 | Final coverage with explained exclusions. | P1 required | TODO | — | — |
| FIN-03 | §12, design 10.8 | Replay the injected-bug catalogue and the 18 instructor sabotages. | P1 required | TODO | — | — |
| FIN-04 | §7, design 11 | Final benchmark and asymptotic report. | P1 required | TODO | — | — |
| FIN-05 | §7, §15.3 | Verify design document, register, oracles and tests agree. | P1 required | TODO | — | — |
| FIN-06 | §14 | Replay all H1 to H5 tests and PP1 to PP6 on the final commit. | P1 required | TODO | — | — |
