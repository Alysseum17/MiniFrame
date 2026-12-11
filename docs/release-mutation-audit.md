# Release mutation audit (P11)

This is the final mutation record for the release candidate. It covers the frozen full campaign
(P11A preflight, P11B execution) and its triage, targeted follow-up and final verification (P11C).
The [historical campaign at `276fd03`](final-mutation-audit.md) and its
[testing-audit summary](testing-audit.md#final-frozen-mutation-campaign) are preserved unchanged.
Raw artifacts are kept locally, outside the repository; their paths and hashes are listed at the end.
The per-survivor ledger is tracked as [release-mutation-survivors.csv](release-mutation-survivors.csv).

## 1. Frozen identity and environment

| Item | Value |
| --- | --- |
| Commit | `b1e6b655eefc172d3905d0a52a186a959b2499d6` on `dev`, "test: harden final release against adversarial cases" |
| Trees | root `aebadb49a25cae30c5981d56986dca8cdc455362`, `miniframe/` `362802183dbf61bd88f4d65678c8ef1f95cd4d27`, `tests/` `d55b25b7c7622c7c08bd4cf789edd6af6b0b25f0` |
| Config | `pyproject.toml` sha256 `54470f20…2d12e7e`, `uv.lock` sha256 `ef0ffb85…e90b` |
| Tools | CPython 3.14.10, mutmut 3.8.1, pytest 9.2.0, Hypothesis 6.170.17, uv 0.13.12, Polars 2.1.0, DuckDB 2.0.0 |
| Profile | `HYPOTHESIS_PROFILE=mutation` (30 examples, `derandomize=True`, no deadline, no database) |
| Runner | forkserver, `forkserver_warmup = none`, 12 workers |
| Machine | i5-13500H, 16 logical CPUs, 32 GB RAM, CachyOS, Linux 7.3.7 |
| Scope | the 26 paths of `[tool.mutmut] only_mutate`: the 25 instructor modules plus `expr_schema.py` |

The working tree was clean at freeze. P11A and P11B changed no tracked file. P11C re-verified that
all 105 tracked blobs of the manifest match the frozen copy, each of the three campaign work copies
and the repository at the start of P11C.

## 2. Preflight (P11A)

All evidence is in the campaign root's `preflight/` directory and `manifest.json`.

- Ordinary `mutation`-profile run: 4,540 passed in 104.2 s.
- Generation: 6,843 unique mutant IDs, every one of the 26 modules generating mutants; byte-identical
  mutated files in the preflight and the three campaign copies.
- Real statistics collection (`mutmut run` on 6 smoke IDs): 4,540 tests recorded, 447 functions with
  tests, no mutant without tests.
- Full instrumented clean run (mutmut's own `run_clean_tests`, `MUTANT_UNDER_TEST=""`): 4,540 passed,
  0 failed, errored or skipped (JUnit), runner exit 0. This includes all 42 complexity and
  instruction-growth tests, the 8 mutation-configuration tests and
  `test_lazy_pushdown.py::test_deep_plans_are_optimized_without_extra_recursion` under real trampolines.
- Smoke: 6 named mutants (5 killed, 1 exit 255 caused by the mutant). Smoke outcomes live only in
  the preflight copy and were not reused; each campaign ran those IDs again.

## 3. Campaign execution and reconciliation

The partition was derived from `only_mutate` by module: A 7 modules, B 9, C 10. The launcher ran
A, B and C sequentially, each as one `mutmut run` attempt, then aggregated read-only.

| Campaign | Start | End | Assigned | Killed | Survived | Timeout (−24) | Exit 255 |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| A | 20:27:20 | 21:14:17 | 1,664 | 1,206 | 34 | 6 | 418 |
| B | 21:14:20 | 22:12:00 | 2,297 | 1,978 | 115 | 1 | 203 |
| C | 22:12:02 | 22:59:20 | 2,882 | 2,603 | 77 | 4 | 198 |
| **Total** | | | **6,843** | **5,787** | **226** | **11** | **819** |

Times are Europe/Kyiv on 2026-12-10; every `mutmut run` exited 0, and aggregation finished at
23:16:48. Raw exit codes: 1 → 5,787, 0 → 226, −24 → 11, 255 → 819. No mutant is unchecked,
untested, skipped, suspicious, type-check filtered, segfaulted or interrupted.

P11C reconciled the raw mutmut metadata (`campaign-*/work/mutants/**/*.py.meta`) independently of
the exports. All 27 checks passed:

- the inventory has 6,843 unique IDs and all 26 configured modules generate mutants;
- the three selections are disjoint, free of duplicates, and their union is the inventory;
- every assigned ID has a terminal raw outcome in its own campaign copy and none in another;
- 13,686 unselected placeholders (`null`) in the copies are not counted;
- per-mutant JSON and CSV, `survivors.json` (226), `non-killed.json` (1,056) and all 1,056 diffs
  match the raw codes;
- each ledger and `completion.json` matches the raw outcomes;
- the frozen copy and the three work copies match the 105 manifest blobs.

### Scores

- **Strict:** killed / total = 5,787 / 6,843 = **84.57%**.
- **Inclusive (instructor method):** (killed + timeout + exit 255) / total = 6,617 / 6,843 = **96.70%**.

The inclusive score counts genuine timeouts and exit-255 runner errors. Neither is a demonstrated
semantic kill. mutmut 3.8.1 labels exit 255 as `timeout`; this audit keeps it separate.

### Per module

| Module | Total | Killed | Survived | Timeout | Exit 255 |
| --- | ---: | ---: | ---: | ---: | ---: |
| bitmap.py | 205 | 98 | 1 | 0 | 106 |
| column.py | 706 | 331 | 10 | 0 | 365 |
| dtype.py | 19 | 1 | 0 | 0 | 18 |
| eval.py | 461 | 439 | 11 | 1 | 10 |
| expr.py | 502 | 336 | 4 | 0 | 162 |
| expr_schema.py | 265 | 251 | 14 | 0 | 0 |
| frame.py | 392 | 314 | 1 | 0 | 77 |
| series.py | 310 | 270 | 4 | 2 | 34 |
| io/_atomic.py | 110 | 106 | 4 | 0 | 0 |
| io/_path.py | 10 | 10 | 0 | 0 | 0 |
| io/csv_io.py | 340 | 326 | 14 | 0 | 0 |
| io/mf_format.py | 548 | 533 | 15 | 0 | 0 |
| kernels/aggregate.py | 374 | 289 | 77 | 0 | 8 |
| kernels/arithmetic.py | 236 | 229 | 7 | 0 | 0 |
| kernels/cast.py | 124 | 120 | 4 | 0 | 0 |
| kernels/compare.py | 123 | 122 | 1 | 0 | 0 |
| kernels/logic.py | 49 | 49 | 0 | 0 | 0 |
| lazy/explain.py | 184 | 177 | 7 | 0 | 0 |
| lazy/frame.py | 194 | 191 | 2 | 0 | 1 |
| lazy/optimizer.py | 501 | 480 | 21 | 0 | 0 |
| lazy/plan.py | 67 | 66 | 1 | 0 | 0 |
| lazy/schema.py | 277 | 273 | 4 | 0 | 0 |
| ops/groupby.py | 86 | 63 | 0 | 0 | 23 |
| ops/join.py | 376 | 354 | 18 | 4 | 0 |
| ops/sort.py | 157 | 151 | 5 | 1 | 0 |
| ops/window.py | 227 | 208 | 1 | 3 | 15 |

### Historical comparisons

Each campaign measured a different source, test suite and in two cases a different module list.
The numbers describe their own populations; none is a controlled before-and-after experiment.

| Campaign | Source | Modules | Mutants | Killed | Survived | Timeout | Exit 255 | Strict | Inclusive |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Release (this audit) | `b1e6b65` | 26 | 6,843 | 5,787 | 226 | 11 | 819 | 84.57% | 96.70% |
| Release, same 25 modules without `expr_schema.py` | `b1e6b65` | 25 | 6,578 | 5,536 | 212 | 11 | 819 | 84.16% | 96.78% |
| Frozen student campaign | `276fd03` | 23 | 5,905 | 4,940 | 217 | 748 (incl. 736 exit 255) | | 83.66% | 96.33% |
| Instructor | graded snapshot | 25 | 6,393 | 5,431 | 184 | 9 | 769 | ≈85.0% | ≈97.1% |

The 25-module row uses exactly the instructor's module list (EF-076), but the mutant populations
differ because the source changed. The release figures are therefore not an unconditional
improvement or regression relative to the instructor's result.

## 4. Exit 255 and timeout investigation

### Exit 255

In a forkserver worker, mutmut 3.8.1 calls `set_mutant_under_test` and then
`PytestRunner.run_tests`. Pytest exit 4 raises `BadTestExecutionCommandsException`, and any
exception escaping `run_tests` becomes `os._exit(-1)`, recorded as 255. A mutation that breaks test
collection therefore produces 255, not a test failure.

P11C replayed 35 exit-255 mutants: a deterministic stratified selection of 34 (all 11 modules
with exit 255, quota by module, lowest mutant number per frequent function, a second mutant of a
function on later rounds) plus the P11A example `Column.slice` mutant 10. Each replay reproduced the
worker in an isolated copy and recorded, through `sys.monitoring`, whether mutated code ran. Each
of the 34 has a clean collect-only control of the same test selection; `Column.slice` mutant 10 has
the P11A clean replay of its 678 tests.

| Outcome | Count |
| --- | ---: |
| Mutation-induced collection error (module-level test code raised; pytest exit 4 → 255) | 33 |
| Mutation-induced import error while loading `conftest.py` (aggregate factory call fails at import) | 2 |
| Test-body failure | 0 |
| Tool or environment failure | 0 |
| Mutant not activated | 0 |
| Clean control failed | 0 |

Every one of the 35 reproduced raw 255 and executed mutated code. The other 784 exit-255 outcomes
were not replayed individually. Their concentration (710 in `column.py`, `expr.py`, `bitmap.py`
and `frame.py`, the modules that test modules use at import time) makes the same mechanism
plausible, but it is not verified for each of them.

### Genuine timeouts (exit −24)

All 11 diffs were inspected. Each was then run once as a minimal manual witness under
`timeout 8` and `prlimit --cpu=15 --as=2000000000`, with a clean control of the same input.

| Mutant | Path | Mechanism | Bounded witness |
| --- | --- | --- | --- |
| `series._infer_column` 20 | production | `repeat(leading_nulls)` has no count: infinite chain into `Column` | wall limit hit; clean `[1, 2]` |
| `series._infer_column` 21 | production | `repeat(None, )`: infinite chain | wall limit hit; clean `[1, 2]` |
| `eval.broadcast_scalar` 27 | production | `repeat(0, )`: infinite `take` when broadcasting a String or Categorical scalar | wall limit hit; clean result |
| `ops.sort.argsort` 115 | production | `width = 2` instead of doubling: merge-sort loop never ends for length > 2 | wall limit hit; clean result |
| `ops.window.rank` 24 | production | run end starts at `start − 1`, so `start` moves backwards | wall limit hit; clean result |
| `ops.window.rank` 31 | production | run end reset to 1 inside the tie loop | wall limit hit; clean result |
| `ops.window.rank` 32 | production | run end decremented, so the scan never reaches the run end | wall limit hit; clean result |
| `ops.join._run_end` 2 | test-only sort-merge oracle | run end starts at `start − 1`, so the merge revisits earlier rows | two inputs gave a wrong result and `IndexError`; a bounded search (0.2 s per call) found hangs, e.g. left `(1, 3)`, right `(2, 3)` |
| `ops.join._run_end` 16 | test-only sort-merge oracle | run end reset to 1 inside the run loop | wall limit hit; clean result |
| `ops.join.sort_merge_join_pairs` 23 | test-only sort-merge oracle | `i = 1` instead of `i += 1` | wall limit hit; clean `[]` |
| `ops.join.sort_merge_join_pairs` 28 | test-only sort-merge oracle | `j = 1` instead of `j += 1` | wall limit hit; clean `[]` |

All 11 are confirmed mutation-induced nontermination. Seven are on production paths and four in the
test-only sort-merge oracle, which is excluded from the algorithmic LOC count.

## 5. Survivor classification

All 226 survivors have a row in [release-mutation-survivors.csv](release-mutation-survivors.csv):
ID, campaign, module, function, the exact diff lines, category, group, number of tests mapped to
the function in the frozen statistics, evidence, regression and disposition. Every diff was read
together with the consumers of the changed value.

| Category | Count |
| --- | ---: |
| A. Genuine testing gap | 8 |
| B. Confirmed production defect | 0 |
| C. Equivalent under the supported contract | 63 |
| D. Unreachable under established invariants | 67 |
| E. Noncontractual implementation difference | 15 |
| F. Type-only difference | 14 |
| G. Mutation tool limitation | 59 |
| H. Unresolved | 0 |

### Reduction-registry factories (59 survivors, category G)

`kernels/aggregate.py` builds the reduction registry at import (`_SUM = _total_spec(...)`, `_MIN =
_extreme_spec(...)`, `_STD = ReductionSpec(..., _moments(...))`, and `_logical(...)` for the other
descriptors). 33 survivors are in `_total_spec`, 11 in `_extreme_spec`, 8 in `_moments` and 7 in
`_logical`. Several would break every reduction if active, for example `bind=None` or
`lambda: None` as a state factory.

The working hypothesis was that mutmut activates mutants only after the modules are imported. The
evidence refutes it:

- With `forkserver_warmup = none`, the fork server imports nothing from MiniFrame; the worker calls
  `set_mutant_under_test(id)` before `pytest.main` imports the package. A worker-equivalent replay of
  six representatives (all four factories, outer-call, nested-closure and dtype-check mutations)
  recorded the mutated factory code object executing at import (2 calls for the paired factories,
  7 for `_logical`). Two exit-255 mutants of the same factories (`_total_spec` 31,
  `_extreme_spec` 7) fail while `conftest.py` imports MiniFrame, which is only possible if import-time
  calls are mutated.
- mutmut's statistics collect trampoline hits per test at `pytest_runtest_teardown`. Hits made
  during collection are therefore attributed to the first test executed:
  `tests/test_aggregate.py::test_kernels_require_columns[aggregate_sum]`. The frozen statistics map
  each of the four factories to exactly that one test, and exactly these 59 survivors had a
  single mapped test. That test passes a non-Column and never reaches a reduction, and no nested
  closure of a mutated factory executed during it.
- Manual activation of each of the 59 against the existing `tests/test_aggregate.py` and
  `tests/test_window.py` failed every time (43 at `test_empty_and_all_null`, 14 at
  `test_trailing_frames`, one each at `test_text_aggregates_after_slice` and
  `test_welford_against_exact_rational_oracle`); the clean control passed 272 tests.

The cause is mutmut's test selection for import-time calls, not equivalence and not a missing test.
No test or production change was made for these. A manual activation is not a mutmut verdict, so
their recorded outcome stays "survived".

### Other aggregate survivors (18)

- `_FloatTotal.update` 19, 23, 25 (counters move by `−direction`) are equivalent: the only consumer,
  `ratio`, tests the counters for truthiness and additions and removals stay paired.
- `update` 20, 21 only see ±inf, `update` 7 rescales by 1, and `ratio` 8, 9 cannot see a numerator
  of 0 or 1 on overflow: equivalent.
- `_Welford.extend` 16 negates every observation. With `prec=50, ROUND_HALF_EVEN`, a sign-symmetric
  rounding, `delta` and `x − mean` change sign together, so every `m2` increment and the returned
  variance are bit-identical. `extend` 12, 13 spell `Decimal('NaN')` differently: equivalent.
- `_valid_int64` 2 swaps the raw and filtered buffers. Because null Int64 slots store 0, sums are
  equal; only a constant factor changes on the dense path, still O(n). No finer performance
  obligation exists, so this is equivalent, not a work regression.
- `_IntegerTotal.absorb` 1, 4 assign instead of add. `absorb` is only called once, on a fresh state,
  by `ReductionSpec.reduce`, so they are unreachable. No private-state test was added.
- `Extreme.dominates` 1 needs a float and a non-float from one column: unreachable.
- `_Welford.finish` 6–8 reword an assertion that cannot fire: noncontractual.

### Other families

- **Optimizer (21):** 15 unreachable (strict-zip length checks on equal-length lists built in the
  same function; None-checks whose mixed case contradicts established schema invariants), 3
  equivalent (`_rename_requirements` 10 yields the same set because every rename source is unioned
  in; folding with height 2 or an unused schema), 2 noncontractual (an equal object rebuilt instead
  of reused) and 1 type-only (a PEP 695 constraint). No error-precedence, totality or pushdown
  change was found; H6/H7 and P01–P03 protections are unaffected.
- **Join (18):** 8 in the test-only sort-merge oracle (`_compare` sign magnitude, a weakened
  assertion and strict zips). In production, `used[right] = 2` is only tested for truthiness, null
  probe keys are never in the hash index, two `cast` targets are type-only and the strict zips pair
  validated equal-length key lists.
- **CSV (14) and MF1 (15):** codec names in another case (equivalent), parser flags set to `None`
  instead of `False` and a `None` state after a comma that takes exactly the `FIELD_START` branches
  (equivalent), strict zips after explicit width checks and an initial height that the first record
  always overwrites (unreachable), a
  trailer read that the file size already bounds, floor versus true division in an integer bound,
  signed byte views that are only measured, checksummed and written (equivalent), and four rewordings
  of a truncation label. `docs/mf1-format.md` promises `CorruptedFileError` for truncated data, not
  the message text, so these are noncontractual.
- **expr_schema (14):** 7 genuine gaps (below), 6 defensive raises unreachable through the public
  builders and 1 equivalent fall-through.
- **Remaining modules:** eval (11), column (10), lazy/explain (7), arithmetic (7), series (4),
  `_atomic` (4), cast (4), lazy/schema (4), sort (5), expr (4 unreachable defensive raises in
  `with_children`), lazy/frame (2: `LazyFrame.collect`, a gap, and `LazyFrame.head`) and one each in
  bitmap, frame, compare, window and lazy/plan. The series survivors were
  checked with an 8-case public-API witness. `Bitmap.slice` 19 over-reads the source bitmap before
  masking the identical result, costing O(source bytes) of C-level work per slice; `broadcast_scalar`
  13 and the verifying `from_storage` default similarly change only linear work. These are recorded
  as noncontractual limitations, not hidden complexity regressions.

## 6. Genuine testing gaps and new regressions

| Survivors | Contract | New regression | Independent expectation |
| --- | --- | --- | --- |
| `expr_schema._binary_type` 19, 22, 71, 89, 92; `grouped_operand_types` 113 | Grouped typing, eager `select` and `group_by().agg()` report the same kernel diagnostic; a known-null operand is materialized, a known bool is raw | 8 `known-null-*` cases of `tests/test_eval.py::test_invalid_group_operand_uses_kernel_diagnostic` | Kleene logic (null∧true = null, null∧false = false, null∨true = true, null∨false = null), null propagation through `==`, `+` and `not`, and the existing raw/materialized message rule |
| `expr_schema.grouped_operand_types` 39 | A forbidden cast raises `ComputeError "cannot cast Boolean to Float64"` before evaluation, with and without rows | `cast-left-of-binary` and `cast-right-of-binary` in `INVALID`, `tests/test_grouped_context.py::test_invalid_operands_fail_with_and_without_rows` (8 cases) | The existing `cast` row's documented error; the mutant raised `AttributeError` |
| `LazyFrame.collect` 1 | `collect()` optimizes by default (docstring, README) | `tests/test_lazy_optimizer.py::test_collect_runs_the_optimized_plan_by_default` | The documented filter merge: one eager `DataFrame.filter` call by default, two with `optimize=False` |

Before the tests were written, a manual public-API witness showed each expr_schema mutant changing
`grouped_operand_types` and `group_by().agg()` (rows and empty frame) while eager `select` stayed
unchanged, i.e. the paths disagreed only under the mutant. The witness is in the local evidence.

**Verification.** All 17 new cases pass on the frozen production code. Each of the 8 survivors was
then checked in two separately labelled ways, in fresh copies of the owning campaign's work
directory holding the strengthened tests:

- **Manual targeted fault replay:** the new test node IDs fail with the mutant active (8 of 8,
  mutated code executed) and pass clean.
- **Actual mutmut targeted replay:** `mutmut run --max-children 4 <the 7 expr_schema IDs>` and
  `<the collect ID>`. mutmut reported "Found 17 new tests, rerunning stats collection", mapped the new
  tests to `_binary_type`, `grouped_operand_types` and `LazyFrame.collect`, and recorded raw exit 1
  (killed) for all 8.

| Test identity | `tests/test_eval.py` | `tests/test_grouped_context.py` | `tests/test_lazy_optimizer.py` |
| --- | --- | --- | --- |
| Frozen blob | `9caec36e` | `d4e80c4b` | `32d3609d` |
| Strengthened blob | `4579775a` | `6367ad97` | `9630e196` |

No other test file and no production file changed.

### Score integrity

The frozen full-campaign result stays 5,787 / 6,843 = 84.57% strict and 96.70% inclusive, measured
on the frozen source and tests. The targeted follow-up is a separate measurement on the
strengthened tests: 8 original survivors targeted, 8 detected by manual activation, 8 killed by
actual mutmut targeted replay, 8 clean controls passed, none unresolved. **No full campaign was run
against the strengthened tests, so no new full-campaign score exists**, and the targeted kills are
not added to the frozen numerator.

## 7. Final candidate and verification

The final candidate is `b1e6b65` plus the three test files of §6 and the documentation listed in
the checklist. `miniframe/`, `pyproject.toml` and `uv.lock` are byte-identical to `b1e6b65`. All runs
were made on 2026-12-11 on the machine of §1, with nothing else running during the coverage run and
the benchmarks.

| Gate | Result |
| --- | --- |
| `uv run --locked ruff check .` | exit 0 |
| `uv run --locked ruff format --check .` | exit 0, 97 files (ruff also checks Markdown; the 97th is this document) |
| `uv run --locked mypy miniframe tests` | exit 0, 86 files |
| `env HYPOTHESIS_PROFILE=dev uv run --locked pytest -q` | exit 0; 4,557 passed, 0 failed, 0 skipped; 177.9 s |
| `env HYPOTHESIS_PROFILE=ci uv run --locked pytest --cov=miniframe --cov-branch` | exit 0; 4,557 passed; 666.2 s; statements 3,500/3,512 = 99.66%, branches 1,329/1,344 = 98.88%, combined 99.44% |
| `git diff --check HEAD` | exit 0 |

Coverage equals P10 exactly (99.66%, 98.88%, 99.44%); the 90% `fail_under` gate is unchanged. The
test count is the P10 count of 4,540 plus the 17 new cases. The durations are longer than P10's
124.5 s and 521.4 s; timings are not a gate and were taken on a desktop session.

Benchmarks were run explicitly, each with
`env HYPOTHESIS_PROFILE=dev uv run --locked pytest -q -s -o addopts=--import-mode=importlib tests/benchmarks/<file>`:

| Module | Result |
| --- | --- |
| `test_runtime_benchmarks.py` | 23 passed, 5.7 s |
| `test_csv_growth.py` | 1 passed; best-of-three ratio 3.16 for fourfold input |
| `test_construction_growth.py` | 2 passed; Boolean ratio 4.47, String ratio 3.93 (limit 8) |
| `test_scale_benchmarks.py` | the full module: 55 passed in 1,174 s |

**LOC** (cloc 2.10, Appendix A classification, `scripts/loc.sh` in the P11C root):

| Measure | `b1e6b65` | Final candidate |
| --- | ---: | ---: |
| Original 22 classified paths | 3,632 | 3,632 |
| Test-only sort-merge excluded | 49 | 49 |
| `expr_schema.py` | 141 | 141 |
| **Expanded algorithmic core** | **3,724** | **3,724** |
| All production code | 4,306 | 4,306 |
| Tests, including `tests/benchmarks/` | 19,941 | 19,983 |
| of which `tests/benchmarks/` | 398 | 398 |
| of which the opt-in `test_construction_growth.py` | 35 | 35 |

The P10 audit reported 19,906 test lines: 19,868 at `0a8e570` plus 38 lines in `conftest.py` and
`test_instruction_growth.py`. It left out the new 35-line opt-in construction benchmark, although
the row includes benchmarks. The correct count at `b1e6b65` is 19,941.

**Frozen evidence.** All 37,359 files of the frozen campaign root were hashed before P11C began
and again at its end; the lists are identical. No file in the historical `276fd03` root or in
`~/miniframe-p10-audit/` changed after the P11B launch. No mutmut or pytest process remains.

## 8. Remote CI

The remote branches are `dev` at `6ea04c1` and `main` at `2364f59` (`git ls-remote`, 2026-12-11).
The eleven local commits from P01 to P10, including the P09 cache workflow, have never been pushed,
so no GitHub Actions run of the current workflow exists. EF-072 (compatible cache restore) and
EF-073 (save after a failed run, restored later) stay PARTIAL. Their implementation and local
verification are unchanged. To close them, a human must push and then inspect real runs:

1. the first run on a new key prefix: a cache miss on restore and a successful save;
2. a later run with the same lockfile and profile: a restore hit through the prefix;
3. for EF-073 only, a genuinely failing pytest run followed by a later run that restores it. This
   needs a deliberate failing commit on a throwaway branch and separate approval.

## 9. Human release checklist

These steps are for the human reviewer. None of them was run in P11C.

1. Review the diff: `git status --short`, `git diff --stat HEAD`, `git diff HEAD -- tests docs README.md`.
2. Confirm that nothing outside `tests/`, `docs/` and `README.md` changed: `git diff --name-only HEAD`.
3. Re-run the gates if anything changed after this audit:
   ```sh
   uv run --locked ruff check .
   uv run --locked ruff format --check .
   uv run --locked mypy miniframe tests
   env HYPOTHESIS_PROFILE=dev uv run --locked pytest -q
   env HYPOTHESIS_PROFILE=ci uv run --locked pytest --cov=miniframe --cov-branch
   git diff --check HEAD
   ```
4. Commit on `dev`:
   ```sh
   git add tests/test_eval.py tests/test_grouped_context.py tests/test_lazy_optimizer.py \
     README.md docs/design-doc.md docs/testing-audit.md docs/mutation-runbook.md \
     docs/final-adversarial-audit.md docs/FINAL_FEEDBACK_TRACKER.md \
     docs/release-mutation-audit.md docs/release-mutation-survivors.csv
   git commit -m "test: close final mutation gaps and finalize release evidence"
   ```
5. Push `dev` (`git push origin dev`) and inspect the GitHub Actions run: all steps green, the
   Hypothesis cache restore (a miss on the first run) and the save step. Push or re-run once more
   and confirm a restore hit (EF-072).
6. Optionally, for EF-073 and with separate approval, push a deliberately failing test to a
   throwaway branch, confirm that the cache is saved after the failure and restored by a later run,
   then delete the branch.
7. Merge `dev` into `main` by the normal route, push `main`, and confirm that CI passes on the
   submitted `main` commit. Record that commit SHA in the tracker; only then can EF-093 be closed.
8. Confirm that the submitted archive or branch contains `docs/release-mutation-audit.md` and
   `docs/release-mutation-survivors.csv`, and that the evidence named below stays available locally.

## 10. Evidence locations

Local only; not reachable from GitHub.

| Evidence | Path |
| --- | --- |
| Frozen campaign root (unchanged) | `~/.local/state/miniframe/mutation/b1e6b655eefc172d3905d0a52a186a959b2499d6/` |
| P11C analysis root | `~/.local/state/miniframe/p11c/b1e6b655eefc172d3905d0a52a186a959b2499d6/` |
| Reconciliation | `evidence/reconciliation.json` |
| Full ledger with per-ID evidence | `ledger/survivor-ledger.json` |
| Replay records (probe JSON and logs) | `replays/out/` |
| Exit-255 selection and results | `replays/e255-selection.json`, `replays/e255-results.json` |
| Timeout witnesses | `replays/timeouts/` |
| expr_schema and Series witnesses | `replays/witness/` |
| Targeted mutmut replays | `replays/mutmut-targeted/`, `replays/strengthened-{A,C}/` |
| Final gate logs | `verification/` |
| Scripts | `scripts/` |
| P10 audit (unchanged) | `~/miniframe-p10-audit/` |

| Local file (P11C root unless noted) | sha256 |
| --- | --- |
| `evidence/reconciliation.json` | `9996ad861e2ed18b6b9fc077501c43fb4e1903a82f8fe93ad96e70338e7b42ff` |
| `evidence/R-sha256-before.txt` and `R-sha256-after.txt` (identical) | `534872f3660c38e002643739c6b31b2cf928bed735c3adb4383065e846e18cd7` |
| `ledger/survivor-ledger.json` | `f7a245a3a28d554ba159a1514e4cce95b9af342a77cb5e4564204e98d7b8ebfb` |
| `replays/e255-selection.json` | `1dd8c3ca38e9eb80f7f6cd837c961ae72f8e9665469130e816a80d161dc15470` |
| `replays/e255-results.json` | `63de67f1d3de9b806b1bdf23ffa58b15d1ddac36fe254341b85d33d408227bec` |
| `replays/mutmut-targeted/campaign-A.log` | `671938996e336031eab4cc0590786d843f2fea2425a06a6bda11e1351b6d69f1` |
| `replays/mutmut-targeted/campaign-C.log` | `c33dfe2ba10c2608db49c2e6899504a723d349628fa076d939338eae82356219` |
| `verification/coverage.json` | `3b211963c89489d6b29bf5a1b9d578428e34fc06367e92e2b5a0161e655a23bc` |

The tracked [release-mutation-survivors.csv](release-mutation-survivors.csv) is a compact projection
of `ledger/survivor-ledger.json`: one row per survivor with the category, rationale group and a
one-line evidence summary. The JSON keeps the full per-ID evidence.
