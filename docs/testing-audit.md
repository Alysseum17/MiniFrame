# MiniFrame Stage 1 quality audit

**Stage 1 engineering milestone reached. Strict design-document MVP incomplete.** The working engine contains 2,573 conventional Python code lines. The stricter exclusions give a conservative estimate of about 1,450 algorithmic lines. Branch coverage exceeds 90%. The full mutation gate, CSV API and 3,000-line algorithmic threshold remain open. Patch 21 later executed the full configured mutation population. See [Patch 21 full mutation campaigns](#patch-21-full-mutation-campaigns).

## Engine and tests

The engine implements the five nullable physical DTypes, packed validity and Boolean values, typed kernels, expression evaluation and eager frames. Relational operators include stable multi-key merge sort, first-seen hash grouping, hash and sort-merge joins, and grouped and ordered windows. MF1 stores validated column buffers with deterministic encoding and checksums.

| Layer | Evidence |
|---|---|
| Unit and negative | Exact truth tables, strict casts, Int64 overflow, physical normalization, schema and shape errors, and zero-width frames. Generated failure sequences now check that subsequent operations can reuse the original inputs. |
| Property and metamorphic | Existing tests compare sorting to stable permutations, join pairs to nested loops, group partitions to Python and windows to naive scans. New properties check filter commutation and the true/false/null partition, inverse shifts on retained positions, and physical immutability. |
| Differential | Random composite full joins followed by a grouped count compare every ordered output row to **both** Polars and DuckDB. Generated predicate trees compare a two-filter pipeline to Polars and a scalar row evaluator. Existing tests also use Arrow buffers/kernels and exact rational sample-variance oracles. |
| Frame state machine | Twelve transitions exercise filter, select, with_columns, sort, drop, rename, unique, drop_nulls, vstack, grouping, left joins and MF1 persistence. An independent Python row list preserves multiplicity, row order and zero-column height. Ordered schema, float bits, invariants and the previous frame's physical bytes are checked after each transition. Failed MF1 reads may intervene before the same file is rewritten and read successfully. |
| Column state machine | A list model follows takes, slices, concatenations, strict casts and null fills. Initial lengths include 7, 8, 9, 16 and 17. Checks include physical validity, canonical placeholders, UTF-8 offsets, category code interpretation and prior-buffer snapshots. Both machines use 12 stateful steps and inherit the active example budget. |
| Fuzz | The fixed MF1 fixture exercises every byte replacement and truncated prefixes. Other tests cover arbitrary bytes, insertion, deletion, reordered payload, checksummed structural damage and tracemalloc bounds on extreme claims. These are bounded samples of the input space. |
| Mutation, fault injection and performance | Generated mutants, hand-injected faults and separate opt-in benchmarks have distinct denominators and results below. |

**Defect found and fixed.** Section 4.5 names an expression after its first referenced column unless it has an outer alias. In `lit(1).sum().over("key")`, the original name traversal ignored the grouping keys and produced `literal`. This could let a duplicate name through a projection. The regression failed before the fix. The traversal now checks the reduction followed by its keys in order, including when an earlier key is a literal. Expressions made entirely of literals retain the fallback name.

**Oracle conventions.** Join comparisons keep both row IDs, sort the oracle by left ID then right ID with nulls last, and coalesce the keys for right-only rows. Repeated matches remain separate rows. Composite keys containing null never match. NaNs match and group together, signed zeros compare equal as keys, and float value-preservation checks compare raw bits. SQL and Polars window counts include every row. GroupBy checks use first-seen order. Integer overflow, IEEE elementwise NaN comparison and SQL's empty sum follow the deviations in design section 12. Exact scalar checks cover the passing pipelines here. Existing approximate comparisons are confined to numerical reductions that require rounding.

## Execution

Linux x86-64, CPython 3.14.10, uv 0.13.8, pytest 9.2.0, Ruff 0.17.6, Hypothesis 6.170.17, coverage.py 7.17.3, mutmut 3.8.1 and pytest-benchmark 5.3.1. Installed oracle versions were Polars 2.1.0, DuckDB 2.0.0 and PyArrow 26.0.1. pandas 3.1.1 was installed. Runtime dependencies are empty. The Python pin, packaging constraint, Ruff target, lockfile and CI Python selector already target 3.14. Offline locked sync and lockfile verification succeeded.

| Command | Result |
|---|---|
| `uv run ruff check .` | Passed |
| `uv run ruff format --check .` | All 52 files already formatted |
| `uv run pytest` | 1,088 passed in 31.93 s |
| `uv run pytest --cov=miniframe --cov-branch --cov-report=term-missing` | 1,088 passed in 32.22 s |
| `uv run pytest -q tests/test_stateful_{frame,column}.py tests/test_metamorphic.py tests/test_regressions.py` | 7 passed in 7.50 s |
| `HYPOTHESIS_PROFILE=ci uv run pytest` | 1,088 passed in 142.34 s |
| Separate benchmarks | 23 passed in 5.86 s on the first run. After adding the comparison-count check, all 24 passed in 5.10 s. |

The development, coverage and CI-profile runs had zero skips or xfails. The registered dev, ci and mutation profiles were inspected. Their example counts are 100, 500 and 30. Mutation sets derandomize to true and deadline to None. The existing join property retains its 120-example development budget and inherits the CI and mutation budgets. Benchmarks require explicit selection. The CI workflow uses the CI profile. For a longer standalone MF1 fuzz run use `HYPOTHESIS_PROFILE=ci uv run pytest tests/test_mf_format.py`. The development checks include the exhaustive small-fixture corruption test.

### Patch 17 randomized verification

The generated group, join and window tests now draw bounded sizes first, including bitmap boundaries. Explicit examples reach 40 group-by rows, 30 partition rows, 15 rows per side for the nested-loop join comparison, 12 rows per side for the Polars and DuckDB comparison, and 18 window rows. The numerical domains include integer limits and cancellation, Float64 nonfinite values, signed zeros and subnormals. Group sums and emitted window totals have their own overflow assertions, so the other reductions still run. Rolling sizes usually cause outgoing rows to leave the window. The differential join draws float keys independently for each row.

The 12-step FrameMachine now uses typed predicates, simultaneous column updates, independent multikey sort flags, composite grouping keys and a selection of reducers, plus all four join modes. It exercises and can recover from empty states. The CSV transition restores the ordered schema and logical values under multiple markers and line endings. The MF1 transition retains its corruption checks and also verifies the restored physical storage. Previous-state snapshots are checked after every step.

#### Reproducing generated failures

- `dev` and `ci` randomize 100 and 500 examples respectively. `mutation` is deterministic, uses 30 examples and has no deadline. Both machines inherit the active budget. The three-way join retains 120 dev examples, and the external grouped-expression Polars comparison caps each profile at 40 examples to limit the cost of running the external engine.
- All profiles enable `print_blob`. To replay a failure, use the printed `@reproduce_failure(version, blob)` locally with the reported Hypothesis version and run the failing test node. Keep the minimized input as an `@example` or a deterministic regression that tests the documented behavior, then remove the temporary blob decorator. Stateful failures can be saved as a focused sequence of the failing operations.
- The local `.hypothesis/examples` database is ignored by Git. CI database caching was considered and left out of the workflow. Committed regressions replay on fresh runners and remain available after any cache expiry.
- The two Arrow deadline flakes reproduced on empty inputs in fresh processes. The first `pa.array` loaded pandas and took 369.97 ms in a standalone measurement. The next took 0.03 ms. A fixture initializes the adapter before the two affected properties run and leaves their per-example deadlines in effect. Explicit empty inputs preserve the observed cases.

### Patch 18 oracle verification

The installed and locked versions were Polars 2.1.0, DuckDB 2.0.0, pandas 3.1.1, and PyArrow 26.0.1 on Python 3.14.10. The 18 named cases in `tests/test_oracle_deviations.py` assert the engines' expected results and exceptions separately. A consistency test checks their IDs against design section 12. In particular, DuckDB widens Int64 sums to HUGEINT, Polars wraps Int64 overflow, and both return infinity on the large sample standard deviation for which MiniFrame returns a finite value. DuckDB SQL has no direct equivalent of MiniFrame's expression naming or a nested Expr in `GroupBy.agg`. The registry uses SQL windows, bind errors, ordered queries and list access where their contracts apply.

The generated eager comparison covers pandas and Polars on nullable filters, stable multikey sorting with independent null placement, duplicate removal, and subset null removal. The grouped comparison uses small integer operands to make ordinary sums exact, with explicitly nullable Int64 keys around 2^53 and both Int64 limits. pandas joins use non-null Int64 keys and nullable payloads with an exact row-order comparison. A separate generated Polars property compares ordinary cumulative sums and rolling sums and minima.

Result comparisons distinguish the two zero signs while treating NaNs by classification. The compatible group comparison keeps its rounding tolerance for finite values. The independent arithmetic and grouped models, key equivalence, and existing external-oracle properties retain their own contracts. Registry probes and differential domains share these conventions, while each differential property still selects its own compatible operations and options.

### Patch 19 negative scenarios and readability

The public failure tests now cover frame assignment, filter overflow and invalid predicates, missing or unordered sort keys, missing unique subsets, invalid drop-null subsets, drop and rename failures, head and tail validation, vstack schema and operand validation, join key dtype mismatches, and unresolved input columns for each rolling and cumulative operation. Existing constructor, grouped and partitioned overflow, nonnumeric rolling, and dense Series access regressions remain in use.

`tests/helpers.py` checks the exact exception class and message and compares logical and physical snapshots of every supplied frame in a `finally` block. Frame consistency checks use ordered schema and column lengths alongside storage invariants. MF1 comparisons reuse exact buffer snapshots and verify restored column independence. Deliberate MF1 null-slot corruption uses a named helper, and internal join comparisons construct typed Columns directly while the public join checks retain exact rows and schema.

Callable parameter rows have descriptive IDs, including deferred and construction failures. Frame projection, replacement, no-op, and empty aggregation tests name their separate contracts. Series access and MF1 corruption examples were split where distinct behaviors had shared a test. Stateful sequences, round trips, and writer recovery remain intact. Synthetic exception raises were removed while the exception hierarchy and real public errors remain tested. Other multi-behavior examples and focused physical-storage inspections remain.

Eight directly selected control cases passed. In isolated copies, removing the arithmetic and suffix guards each caused the exact-message regression to fail on the incidental Python error. Removing the sort sequence check caused the set-key regression to fail. An unchecked unique-column lookup failed with KeyError while the string-subset control passed. Skipping shared-key dtype validation failed the shared-on regression while both separate-key cases passed. These were focused checks, separate from any full mutation or sabotage campaign.

## Coverage and source audit

Branch-only coverage is **860/862 (99.77%)**. All 2,260 executable statements ran. The only missing arcs are exits at lines 40 and 55 of dtype.py, where exhaustive matches over the five declared Enum members could fall through for a hypothetical additional member. The audit found no uncovered reachable branches in the eleven named critical modules. No coverage exclusions were added.

| Module under miniframe | Branches hit / total | cloc code | Conservative algorithmic proxy |
|---|---:|---:|---:|
| bitmap.py | 30/30 | 109 | 68 |
| column.py | 80/80 | 275 | 178 |
| dtype.py | 16/18 | 44 | 11 |
| errors.py | 0/0 | 6 | 0 |
| eval.py | 82/82 | 189 | 116 |
| expr.py | 42/42 | 243 | 42 |
| frame.py | 80/80 | 258 | 153 |
| series.py | 28/28 | 156 | 43 |
| kernels/aggregate.py | 50/50 | 159 | 102 |
| kernels/arithmetic.py | 34/34 | 80 | 53 |
| kernels/cast.py | 34/34 | 69 | 55 |
| kernels/compare.py | 26/26 | 61 | 37 |
| kernels/logic.py | 4/4 | 26 | 17 |
| ops/groupby.py | 48/48 | 146 | 58 |
| ops/join.py | 78/78 | 182 | 127 |
| ops/sort.py | 40/40 | 80 | 63 |
| ops/window.py | 82/82 | 172 | 126 |
| io/mf_format.py | 106/106 | 282 | 217 |
| Package initializers (root 34 code lines, io 2, kernels and ops 0) | 0/0 | 36 | 0 |
| **Total** | **860/862** | **2,573** | **1,466** |

`cloc --by-file miniframe` and `cloc tests` used cloc 2.10 with its default Python docstring classification. The package contains **3,328 physical lines** (608 blank, 147 comment/docstring, 2,573 code). Tests including benchmarks contain **5,767 physical lines** (740 blank, 12 comment/docstring, 5,015 code). Across the whole project there are **11,029 physical lines across 58 text files**, including 1,767 blank lines. cloc recognizes 55 files in that inventory and counts 1,728 blank, 159 comment, 8,495 code lines. It omits the lockfile and two dotfiles from its language totals. This whole-tree tally includes documentation, CI, configuration and the lockfile, and excludes binary images, caches, the environment, Git metadata and mutation output.

The last table column is a reproducible lower-end proxy for a subjective classification. Using the Python AST, take the union of physical body lines of functions with at least two non-docstring statements, excluding bodies consisting solely of assignments. Exclude definitions and signatures, decorators, imports, type aliases, docstrings and lines containing no alphanumeric characters. Count a nested body line once. This omits forwarding, most expression builders and even some substantial one-expression implementations. Counting only executable statement-start lines under the same function selection gives 1,339. Neither count can establish the strict 3,000-line gate. Even the entire package before algorithmic exclusions contains fewer than 3,000 cloc code lines.

## Mutation evidence

mutmut 3.8.1 generated **2,026** mutants across the eight configured modules. The experiment completed all mutants in two modules and all generated mutants of one selected function in each other module. The raw score counts only pytest failures as kills and includes equivalent survivors in the denominator. Unexecuted mutants have no result.

| Module and measured scope | Generated in module | Executed | Killed | Survived | Equivalent among survivors | Final timeout/error | Raw score |
|---|---:|---:|---:|---:|---:|---:|---:|
| kernels/logic, whole module | 52 | 52 | 51 | 1 | 1 | 0 | 51/52 = 98.08% |
| kernels/compare, whole module | 119 | 119 | 119 | 0 | 0 | 0 | 119/119 = 100% |
| bitmap, Bitmap._position | 213 | 17 | 17 | 0 | 0 | 0 | 17/17 = 100% |
| ops/sort, _compare_rows | 166 | 38 | 29 | 9 | 9 | 0 | 29/38 = 76.32% |
| ops/join, _hash_key | 357 | 7 | 7 | 0 | 0 | 0 | 7/7 = 100% |
| ops/groupby, group_ids | 216 | 10 | 10 | 0 | 0 | 0 | 10/10 = 100% |
| ops/window, _dominates | 353 | 15 | 12 | 3 | 3 | 0 | 12/15 = 80% |
| io/mf_format, _validate_layout | 550 | 34 | 31 | 3 | 3 | 0 | 31/34 = 91.18% |
| **Measured population** | **2,026** | **292** | **276** | **16** | **16** | **0** | **276/292 = 94.52%** |

The first comparison run killed 104/119. All fifteen survivors changed error diagnostics, including which operand type was reported. Exact assertions on existing negative cases killed all fifteen on rerun. Three bitmap bounds-message mutations also fell to strengthened assertions. In the initial extended run fifteen mutants timed out under the default fork runner. Replaying those IDs with forkserver isolation and focused test nodes produced three kills and twelve survivors. Timeouts receive no kill credit. Excluding the sixteen reviewed equivalents gives 276/276 for the measured subset. **1,734 mutants remain unexecuted.** The eight-module 80% gate is unverified.

| Surviving function and mutmut suffixes | Reason for equivalence on supported inputs |
|---|---|
| logic._boolean_buffers 6 | The annotation argument to typing.cast changes. The identical bitmap object is returned at runtime. |
| sort._compare_rows 7, 9, 14, 15, 22, 27, 32, 34 | Each changes the magnitude of a positive or negative result from one to two. The sole consumer tests its sign with `<= 0`. Direction reversal preserves that sign distinction. |
| sort._compare_rows 33 | Changes less-than to less-than-or-equal after equal keys have already continued. Nulls and NaNs have their own preceding branches. |
| window._dominates 4 | The first argument of typing.cast changes. The previous floating-point value passed to the comparator is identical. |
| window._dominates 14, 15 | The non-float comparison removes an older equal candidate instead of retaining it. Either candidate emits the same Int64 or text value. The newer equal candidate expires later and remains available whenever the older one would have contributed. Valid-count tracking is separate. Float ties, including signed zero, use a different branch. |
| mf_format._validate_layout 10, 13, 14 | Relax the strict zip. The parser derives the descriptor count from the same dtype, flag and row count as the expected lengths. Both lists therefore have equal length on every path from the public reader, including malformed file inputs reaching this function. |

To reproduce the selected production scopes with the final configuration and the current suite, run the following from the repository root on Linux. mutmut writes its generated copies under the ignored mutants directory.

```sh
export HYPOTHESIS_PROFILE=mutation
uv run mutmut run --max-children 3 'miniframe.kernels.logic.*' 'miniframe.kernels.compare.*'
uv run mutmut run --max-children 3 'miniframe.bitmap.*_position__mutmut_*' \
  'miniframe.ops.sort.x__compare_rows__mutmut_*' 'miniframe.ops.join.x__hash_key__mutmut_*' \
  'miniframe.ops.groupby.x_group_ids__mutmut_*' 'miniframe.ops.window.x__dominates__mutmut_*' \
  'miniframe.io.mf_format.x__validate_layout__mutmut_*'
uv run mutmut results
```

The measured runs used disposable source copies with pytest selection narrowed to test_logic, test_compare and test_bitmap for the first batch, and test_bitmap, test_sort, test_join, test_groupby, test_window and test_mf_format for the second. The fifteen timeout retries selected the invalid-index, stable null-placement, IEEE ties, multi-key flags, trailing-window, signed-zero extrema and expiring-text extrema tests. The final configuration uses forkserver with no pre-fork test collection. At the time of this Stage 1 run the mutation runner omitted the exhaustive byte-replacement sweep. Patch 21 confirmed that it now runs under mutmut. The initial extended run reported 0.12 mutants per second. For the full gate run `HYPOTHESIS_PROFILE=mutation uv run mutmut run --max-children 3` without name filters, then inspect survivors with `uv run mutmut show MUTANT_NAME`.

All eleven design faults applicable at Stage 1 were killed by their paired control/changed-source experiments. Scenario 12 was not applicable then because LazyFrame did not exist yet. It was detected after LazyFrame was implemented and again in Patch 21 against the current optimizer. The fault definitions, pytest nodes and observed failures are recorded separately. [Injected-bug evidence](injected-bugs.md)

### Patch 21 full mutation campaigns

The Stage 1 run above measured 292 selected mutants. Patch 21 executed every generated mutant of the nine configured modules (Campaign A) and of eight further modules (Campaign B). Both ran on `ccc3d25`, before the Patch 21 test changes, with mutmut 3.8.1, CPython 3.14.10, forkserver isolation, `HYPOTHESIS_PROFILE=mutation` (30 examples, derandomized, no deadline) and the repository configuration plus `also_copy = ["docs"]`. That line is needed because `test_deviation_registry_ids_match_design` reads the design document. Without it, mutmut stops with "failed to collect stats". Each campaign ran in a disposable copy with its own environment.

```sh
HYPOTHESIS_PROFILE=mutation uv run mutmut run --max-children 3    # Campaign A
HYPOTHESIS_PROFILE=mutation uv run mutmut run --max-children 12   # Campaign B, second phase
```

Campaign A used 3 workers and took 2,171 s. Campaign B's `only_mutate` listed column, dtype, kernels/arithmetic, kernels/cast, kernels/aggregate, eval, expr and frame. It ran 2,539 s with 3 workers and was stopped deliberately after 399 results. A resumed run with 12 workers finished the rest in 4,006 s and kept the stored results. mutmut's CPU limit uses CPU seconds, so extra workers do not shorten it. Its wall-clock watchdog does shorten under load: it fires at half the CPU limit.

**Result codes.** No mutant was uncovered, skipped, suspicious, segfaulted or left unexecuted. mutmut labels two different outcomes as timeouts, and they are reported separately here.

- *Runner error (exit 255).* The forkserver child exits with −1 when `pytest.main` raises. That happens when the mutant breaks test collection, for example a module-level `Column` or `Bitmap` built while a test module imports. Every such mutant was rerun directly with `pytest --continue-on-collection-errors` on the same mutated tree, with `--maxfail` set above the number of collection errors. The same run with no active mutant gave 2,863 passed, no failures and no errors. Campaign A: 127 of 127 produced genuine test failures besides the collection errors. Campaign B: 624 of 627 did the same. The other three, `DType.__hash__` 1 to 3, make `import miniframe` itself raise, because a module-level set needs hashable dtypes. No test can run against them.
- *CPU timeout (SIGXCPU, −24).* All six in Campaign A are non-terminating loops: `join._run_end` 16, `sort_merge_join_pairs` 23 and 28, `argsort` 110 and `window.rank` 31 and 32 reassign or reverse a loop counter. In Campaign B, `broadcast_scalar` 27 takes from an infinite `repeat(0)`. `Expr.__eq__` 9 and the two `_to_float` message mutants 12 and 13 failed their mapped tests in 4 to 6 s when run alone, so the watchdog fired because of the 12-worker load.

| Campaign A module | Generated | Killed | Runner error | CPU timeout | Survived | Strict | Instructor-comparable |
|---|---:|---:|---:|---:|---:|---:|---:|
| bitmap | 213 | 105 | 106 | 0 | 2 | 49.3% | 99.1% |
| io/_atomic | 83 | 72 | 0 | 0 | 11 | 86.7% | 86.7% |
| io/mf_format | 551 | 529 | 0 | 0 | 22 | 96.0% | 96.0% |
| kernels/compare | 119 | 118 | 0 | 0 | 1 | 99.2% | 99.2% |
| kernels/logic | 49 | 49 | 0 | 0 | 0 | 100% | 100% |
| ops/groupby | 85 | 73 | 0 | 0 | 12 | 85.9% | 85.9% |
| ops/join | 384 | 360 | 0 | 3 | 21 | 93.8% | 94.5% |
| ops/sort | 169 | 155 | 0 | 1 | 13 | 91.7% | 92.3% |
| ops/window | 241 | 216 | 21 | 2 | 2 | 89.6% | 99.2% |
| **Total** | **1,894** | **1,677** | **127** | **6** | **84** | **88.5%** | **95.6%** |

| Campaign B module | Generated | Killed | Runner error | CPU timeout | Survived | Strict | Instructor-comparable |
|---|---:|---:|---:|---:|---:|---:|---:|
| column | 719 | 329 | 364 | 0 | 26 | 45.8% | 96.4% |
| dtype | 23 | 1 | 21 | 0 | 1 | 4.3% | 95.7% |
| eval | 453 | 426 | 10 | 1 | 16 | 94.0% | 96.5% |
| expr | 501 | 332 | 160 | 1 | 8 | 66.3% | 98.4% |
| frame | 370 | 297 | 72 | 0 | 1 | 80.3% | 99.7% |
| kernels/aggregate | 346 | 317 | 0 | 0 | 29 | 91.6% | 91.6% |
| kernels/arithmetic | 217 | 210 | 0 | 0 | 7 | 96.8% | 96.8% |
| kernels/cast | 112 | 107 | 0 | 2 | 3 | 95.5% | 97.3% |
| **Total** | **2,741** | **2,019** | **627** | **4** | **91** | **73.7%** | **96.7%** |

| Score | Campaign A | Campaign B | Combined |
|---|---:|---:|---:|
| Strict raw: pytest failures / generated | 1,677/1,894 = 88.54% | 2,019/2,741 = 73.66% | 3,696/4,635 = 79.74% |
| Instructor-comparable: failures and all mutmut timeouts / generated | 1,810/1,894 = 95.57% | 2,650/2,741 = 96.68% | 4,460/4,635 = 96.22% |
| Equivalent-adjusted strict: failures / (generated − equivalent survivors) | 1,677/1,842 = 91.04% | 2,019/2,679 = 75.36% | 3,696/4,521 = 81.75% |

The strict raw score gives no credit to runner errors or timeouts. A low strict score for bitmap, column, dtype and expr therefore shows where mutants break test collection, not weak tests. The instructor-comparable score counts every mutmut timeout as a kill, as the midterm report did. Directly verified runner errors and non-terminating loops are listed above, separately from both scores.

**Survivors.** All 175 survivors were classified from their diffs, with focused control and mutant probes where the code alone did not decide the question.

| Category | Campaign A | Campaign B |
|---|---:|---:|
| 1. Genuine missing behavioral test, now killed | 17 | 16 |
| 2. Equivalent under supported public inputs | 52 | 62 |
| 3. Justified non-contractual difference | 2 | 2 |
| 4. Test-only or unreachable production path | 13 | 11 |
| 5. Unresolved | 0 | 0 |

- *Genuine, A.*
  - MF1 reader: `_bitmap` 2 (a bitmap that fills its last byte), `_dictionary` 14 and 32 (entry count and entry length bounds), `_decode_mf` 2, 3 and 17 (inclusive minimum size and a header reaching into its checksum or trailer), `_read_header` 4.
  - Atomic writer: `_replaced_mode` 5 (replacing a symbolic link) and `_create_temporary` 23, 25, 26, 28, 29 and 31 (errno, message and filename of the exhausted temporary-name error).
  - Sort-merge join, used only as a test oracle: `join._compare` 15, 17 and 21 (NaN keys within composite keys and against a larger number).
- *Genuine, B.* The exact messages of `_check_bitmap` 2–5, `_init_storage` 3–6, `int64_storage` 2, 6, 7, 8 and `float64_storage` 2, 6, 7, 8.
- *Equivalent (114).*
  - 28 `typing.cast` arguments: `_gather` 3, `_materialize` 15, `rolling` 31, `Column.__init__` 16, 25, 33, 53, 69, `_reduce_within_groups` 14, 35, `with_children` 23, 13 in `kernels/aggregate`, arithmetic `_values` 5 and `_binary` 88, `cast_column` 49, 55.
  - 8 spellings that compare equal at runtime: 6 codec names (`_encode_text` 3, `_text` 6, `check_invariants` 49, `_utf8_chunks` 8, `_get_at` 9, `DType.__hash__` 4) and `Decimal("nan")` or `"NAN"` (`_Welford.extend` 17, 18).
  - 24 strict-zip relaxations over lengths that are equal by construction:
    - `_validate_layout` 10, 13, 14;
    - `scatter` 6, 9, 10;
    - `join._compare` 3, 6, 7;
    - `join_layout` 52, 55, 56;
    - `join_columns` 30, 33, 34;
    - `argsort` 48, 52, 53;
    - `with_children` 5, 8, 10;
    - arithmetic `_binary` 55, 58, 67.
  - 12 comparator-magnitude changes whose sign alone is consumed: `sort._compare_rows` 7, 9, 14, 15, 22, 27, 32, 37 and `join._compare` 18, 22, 29, 34.
  - 9 scalar-evaluation changes:
    - Scalars broadcast to 2 rows and then read at row 0: `_binary` 48 and `_elementwise` 14, 22, 48, 57.
    - A `Scalar` dtype that is inferred from its `bool` value: `_elementwise` 33, 35.
    - An internal dictionary key: `evaluate_expr` 105, 106.
  - 11 numeric changes that differ only for values that cannot reach them:
    - `_FloatTotal.update` 12, 24, 25, 26, 28, 30 and `finish` 15, 16. These are a rescale by 1, sign-flipped counters consumed as truthiness, and `>=` or `> 1` applied to infinities or overflowing numerators.
    - `_divide` 11 and 20: infinity divided by ±1 or multiplied by ±2.
    - The negated Welford input, `extend` 21. Variance is invariant under negation, and Decimal rounding is symmetric.
  - 22 further changes:
    - Results equal by construction:
      - `bitmap.slice` 19, 23: extra bytes are masked.
      - `_create_temporary` 4, 5: token length.
      - `_physical_buffers` 8, 14, 24: identical byte views.
      - `_dictionary` 13: true division in a bound.
      - `_decode_mf` 28, 30: reading the remaining trailer.
      - `_ordered_pairs` 21: a truthy marker.
      - `hash_join_pairs` 20: the index holds no null key.
      - `_valid_numeric_values` 2, 3: canonical zero placeholders in an Int64 sum.
      - `_to_float` 24: a strip set gains a letter that numeric text cannot contain.
    - Asserts or work only:
      - `compare._compare` 48 and `join._compare` 23: asserts weakened on paths that never see null.
      - `argsort` 59, 62, `_rolling_extreme` 4, `broadcast_scalar` 13 and `head` 3: extra work or a falsy flag.
- *Non-contractual.* `atomic_write` 42 and 43 only change the note added when the temporary file vanished concurrently. `_init_storage` 1 and `from_storage` 1 enable verification of already valid storage by default, which costs work but returns the same result. Tests run with `DEBUG_INVARIANTS` and cannot observe it.
- *Unreachable.*
  - `Partition.scatter` 12–14, 18–20 and 25–27: `_window_within_groups` checks the shape first.
  - The header-CRC read label (`_read_header` 89, 93–95): the bytes were bounded before the read.
  - The partitioned-window shape check (`_window_within_groups` 19, 22–24).
  - The `with_children` fallback (14, 34–36): leaves return before the match.
  - The Welford non-negativity assertion message (`finish` 6–8).

**Focused rerun.** The 33 genuine survivors were rerun by name in a fresh copy of the final working tree. The production source was unchanged from `ccc3d25`, so mutant numbering and diffs were identical. The rerun mutated column, ops/join, ops/sort, io/_atomic and io/mf_format with 6 workers and took 305 s. All 33 were killed by pytest failures. The other campaign results belong to `ccc3d25` with its own tests and were not rerun. Each module score above would rise by the number of its genuine survivors.

The diagnostic-message population differs from the historical 282. Of 35 message-only survivors in Patch 21, 22 are now killed and 13 are on the unreachable paths above. `mutmut tests-for-mutant` confirms that reader mutants select `test_every_prefix_and_byte_replacement` along with the checksum-valid structure and storage tests and the inclusive-limit tests.

### Patch 22 internal-quality changes

Patch 22 changes types, names and structure, not behavior. The Patch 21 campaigns and scores above describe `ff014ea` and are not relabelled. Mutant IDs there keep the names of that tree: `x__to_float__mutmut_*` now targets `to_float`, `_gather` became `gather`, `_children` became `child_expressions`, `_Extreme` became `Extreme`, and `DType.__hash__` no longer exists. No campaign was rerun.

| Production module | Change category |
|---|---|
| `bitmap` | Local refactor: the shared `packed_size` helper replaces four byte-count expressions. |
| `column` | Docstrings for `_StringStorage` and `_CategoricalStorage`. Mechanical rename of the slice bounds. Local refactor: `_build_storage` returns storage and validity together. Named typecode constant. |
| `dtype` | `INDEX_TYPECODE` constant. `__hash__` removed in favour of the Enum default. |
| `io/mf_format` | Named sentinel `_Length.VARIABLE` instead of `None`, and the shared byte-count helper. |
| `ops/sort` | Named record: the `_SortKey` NamedTuple. |
| `ops/window`, `expr`, `eval`, `lazy/explain` | Mechanical rename: `resolve_min_periods`, `window_size` and `min_periods`. Rank methods derived from their Literal. |
| `ops/join` | Join modes derived from their Literal. |
| `kernels/aggregate` | Mechanical rename: `is_mean`, plus underscore removal from shared helpers. |
| `series`, `frame` | Bounded `__repr__` debugging aids. Underscore removal. |
| `kernels/arithmetic`, `kernels/cast`, `io/csv_io`, `ops/groupby`, `lazy/frame`, `lazy/optimizer`, `lazy/schema` | Mechanical rename of imported helpers, or annotations only. |

No behavioral correction was needed. A comparison against `ff014ea`, run from an extracted copy of that commit, gave identical results for:

- MF1 bytes of four frames covering every dtype with and without nulls, and their read-back rows;
- the `explain()` text of ordinary and partitioned rolling expressions;
- ordinary, partitioned and grouped rolling results.

Targeted single faults were applied to the new code one at a time and restored with a hash check. These are verification probes, not mutation-score observations.

| Fault | Result |
|---|---|
| `packed_size` rounds with 6 instead of 7 | Detected: `tests/test_bitmap.py` fails at collection with `IndexError`. |
| `_build_storage` marks every row valid | Detected by `test_column.py`. |
| `_build_storage` materializes the input before validation | Detected only by the new `test_construction_consumes_a_single_use_iterator_once`. |
| Sort keys swap `descending` and `nulls_last` | Detected by `test_sort.py::test_stable_indices_and_null_placement`. |
| MF1 checks only variable-length buffers, or expects `4 * rows` string offsets | Both detected by `test_mf_format.py::test_schema_descriptors_and_physical_bytes`. |
| Default `min_periods` becomes 1 | Detected by `test_window.py::test_trailing_frames`. |
| Rank methods also accept `"first"` | Survived the earlier suite. Detected by the new `test_rank_accepts_exactly_the_documented_methods`. |
| Join modes drop `"full"`, or also accept `"outer"` | Detected by `test_exact_order_and_schema` and the existing invalid-mode table. |
| `Series` or `DataFrame` repr previews too many rows | Detected by the repr tests. |

## Performance observations

The opt-in suite uses seeded inputs, nine single-call rounds after two warmups and median wall time. Both inputs to the joins have two rows per key, so the inner join emits exactly 2n pairs. GroupBy uses eight or n/2 groups. Frame sort includes row gathering. Rolling windows use a minimum of one valid observation. File timings include local filesystem operations and are sensitive to caching.

| Operation | 2,048 rows, ms | 4,096 rows, ms | 2n/n | Repeat 2n/n |
|---|---:|---:|---:|---:|
| Stable frame sort | 17.448 | 80.389 | 4.61 | 4.03 |
| Hash join pairs | 8.050 | 18.884 | 2.35 | 2.05 |
| Sort-merge join pairs | 32.679 | 69.699 | 2.13 | 2.13 |
| GroupBy, eight groups | 6.210 | 12.078 | 1.95 | 1.89 |
| GroupBy, n/2 groups | 9.448 | 18.562 | 1.96 | 1.85 |
| Rolling minimum, width 16 | 8.348 | 28.588 | 3.42 | 1.72 |
| Rolling minimum, width 256 | 14.325 | 30.556 | 2.13 | 1.69 |
| Rolling sum, width 256 | 12.719 | 13.558 | 1.07 | 2.00 |
| Naive sum of each 256-row slice | 11.612 | 27.181 | 2.34 | 2.09 |
| MF1 read | 1.993 | 3.829 | 1.92 | 2.21 |
| MF1 write | 2.511 | 3.856 | 1.54 | 1.98 |

GroupBy and fixed-multiplicity hash join timings are broadly consistent with linear work. The frame sort exceeded 4× on both sequential benchmark runs. The short-window timing ratio varied from 3.42× to 1.72×. A separate instrumented sort counted 19,909 and 43,961 comparisons (2.21×), both below n × ceil(log₂ n). The existing large-window regression checks a linear bound of five column reads per input row. These counts support the expected work on these data. A diagnostic shuffled the order of argsort, gather and whole-frame measurements at 2,048, 4,096 and 8,192 rows (seed 17, two warmups, eleven measured cycles). Median wall times in milliseconds were 11.04/23.77/50.74 for argsort, 6.41/11.49/22.46 for gather, and 15.20/34.16/83.55 for frame sort. The interleaved frame ratios were 2.25× and 2.45×. The sequential timing anomaly remains unexplained. These finite measurements cannot prove asymptotic complexity. No wall-time assertion runs in CI.

For 100,000 distinct integers above the small-int cache, resident object sizes were **829,497 bytes** for the Column and its value/validity storage and **3,600,056 bytes** for the list and its elements (4.34×). This is a resident-size comparison on the tested CPython build. It excludes allocator/process overhead and construction peaks. Reproduce timing and memory measurements with `uv run pytest tests/benchmarks/test_runtime_benchmarks.py -qs --benchmark-json=/tmp/miniframe-bench.json`.

### Patch 20 deterministic work counts

`tests/test_complexity.py` runs in ordinary pytest. The sort comparison test was moved from the opt-in benchmark module. Existing stable multikey sort tests remain in the standard suite, as does the rolling read-count test. Bounds count algorithm operations on deterministic inputs and use independent expected pairs, partitions, sums, permutations, or trailing-window results.

| Operation | Input sizes | Observed work | Regression bound |
|---|---|---|---|
| Full hash join with duplicate right keys, null keys and unmatched keys | 1,000 × 504 and 2,000 × 1,004 | 1,000 and 2,000 key equality comparisons for 1,005 and 2,005 output pairs | Positive work, at most 4(n+m) comparisons and up to 3× growth |
| Composite hash partition | 1,000 and 2,000 rows with 500 and 1,000 groups | 1,000 and 2,000 component equality comparisons | Positive work, at most 4n and up to 3× growth |
| Row-local GroupBy sum | 1,000 and 2,000 rows | 1,000 and 2,000 accumulator updates | One update per input row |
| Stable single-key argsort | 2,048 and 4,096 shuffled rows | 19,909 and 43,961 row-comparator calls | Positive work, at most n × ceil(log₂ n) calls |
| Rolling min/max with monotonic, repeated and alternating data | 384 and 768 rows, widths 96 and 192 | 348–522 and 697–1,046 comparisons | Positive work, at most 2n and up to 3× growth |
| Int64 and Float64 rolling sum/mean | 384 and 768 rows, widths 96 and 192 | 349 additions and 261 removals, then 698 additions and 523 removals, for each dtype and operation | One addition per valid incoming cell and one removal per valid outgoing cell |

The key wrappers return the original normalized key hash and are distinct objects for each call. The join count represents expected work for non-adversarial keys with a bounded output. Pair generation is output-sensitive, O((n+m)·k+r). Group partitioning and the measured reduction use fixed key widths and a single row-local reducer. Nonlocal group expressions may have additional costs. The window counters observe actual deque comparisons and accumulator state changes at the current seams. Float64 removal delegates to a negative update and is counted once. Big-integer bit costs are outside these operation counts.

The isolated quadratic join returned the exact expected pairs and increased comparisons to **503,496 and 2,006,996**. Its complexity test failed and all four join functional cases passed. The separate rolling rescan increased comparisons to **27,764 and 111,622** with the same outputs. Its complexity test failed while both text-window cases passed. See [the fault checks](injected-bugs.md). The existing opt-in benchmarks remain available for advisory runtime measurements. Patch 20 adds and runs no wall-clock growth assertion.

The standalone Arrow logic property reproduced the cold deadline failure at 262.09 ms for empty input and 0.29 ms on replay. The test now uses the existing `arrow_ready` fixture and keeps an explicit empty example. It passed in a fresh process with the 200 ms deadline active.

## Remaining design requirements

CSV reading, writing and the corresponding CSV oracle/fuzz coverage remain absent from the mandatory Section 3.1 API. Some public operations still lack individual contract docstrings. Larger scale and skew benchmarks from Section 11 and the strict algorithmic LOC target remain open. Patch 21 executed the full mutation population. LazyFrame is optional and outside Stage 1. The eager engine and measured quality gates support the original approximately 2,000-line working-code milestone, with the stricter MVP gates tracked independently.
