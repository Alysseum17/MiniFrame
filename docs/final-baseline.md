# MiniFrame P00 baseline evidence

This audit records the submitted source and tests before remediation. [Final tracker](FINAL_FEEDBACK_TRACKER.md) owns the work that follows.

## Provenance and environment

- Local audit date 2026-12-09, Europe/Kyiv. Branch `dev` tracked `origin/dev`. HEAD was `6ea04c1c9332efb87c59aaa7d91d46c46996a4ad`. The index and working tree started clean, with pre-existing ignored virtual environment, caches and coverage data.
- Graded commit `2364f59732a0926bf7472559d347ebea4f3ed1fa` exists on local `main` and `origin/main`. It merges `6ea04c1` into `c74832d`. Both graded and current HEAD point to tree `78c10936c3d2e88cfd5e06dc4fd72086e79ad140`. The entire tracked diff was empty. `git merge-base HEAD 2364f59` returned the dev HEAD. The merge commit itself is outside dev's ancestry.
- The baseline and reproductions used `git archive` of the full graded commit under `/tmp/miniframe-p00.ocbQHToc/tree` with a fresh venv inside that tree. Scratch storage holds the working evidence for this session. The primary venv, cache state and historical tracked files were left intact.
- Primary sources were found one directory above the repository. The English report and plan also had byte-identical copies under `~/Downloads`.

| Local source | SHA-256 |
| --- | --- |
| `~/EARLY_FINAL_FEEDBACK.md` | `a1d6c83342fff88023c999e8884a33f5d2e05a76968653722fc2aeab335698c5` |
| `~/MINIFRAME_FINAL_PATCH_PLAN.md` | `2b070afc1c9d5d09f5e2e2675277acdcef988a2815e5f794e4c26ecb1769ff49` |
| `~/MIDTERM_FEEDBACK.md` | `c095bf005312df2b3947f26f8c74c0e112d7018cf8166af025dac5b02ef407f3` |

| Environment | Observed |
| --- | --- |
| System | Linux `7.3.7-2-cachyos`, x86-64, POSIX, unprivileged UID 1000, umask `022` |
| Resources | Intel Core i5-13500H, 16 logical CPUs available by affinity, about 31 GiB RAM and 23 GiB available at initial inspection, and about 31 GiB swap |
| Python and tooling | CPython 3.14.10, uv 0.13.12, cloc 2.10. The workflow pins uv 0.13.9 and requests Python 3.14. |
| Locked test and static tools | pytest 9.2.0, Hypothesis 6.170.17, Ruff 0.17.6, mypy 2.4.1, mutmut 3.8.1, coverage.py 7.17.3, pytest-cov 7.1.0, pytest-benchmark 5.3.1 |
| External test oracles | Polars 2.1.0, DuckDB 2.0.0, pandas 3.1.1, pyarrow 26.0.1. Python's `csv` ships with CPython 3.14.10. NumPy 2.5.5 installed transitively. No runtime dependencies in the package metadata. |
| Environment overrides | Initially no `CI`, `HYPOTHESIS_PROFILE`, `PYTEST_ADDOPTS`, `PYTHONPATH`, `VIRTUAL_ENV`, `COVERAGE_*`, `UV_*` or exported `TZ` observed. Effective locale `LC_ALL=C.UTF-8` with `LANG=en_US.UTF-8` also set. Scratch `UV_CACHE_DIR` used for local `uv run` after sync. |
| Hypothesis | `dev` default in `tests/conftest.py`, explicit `dev` and `ci` in the recorded commands. Budgets 100 and 500 respectively, randomized with `print_blob=True`, plus individual test settings. The separate `mutation` profile uses 30 deterministic examples and no deadline. |
| Test setup | `DEBUG_INVARIANTS=True` via `tests/conftest.py` in the two full-suite runs. Fresh scratch checkout starts with an empty example database. The CI-profile run follows dev in the same scratch checkout. No concurrent mutation run. Benchmarks excluded by pytest config. |

## Locked baseline commands

Commands ran in the graded archive, except `git diff --check` in the primary Git checkout. The dependency and lockfile checksums matched the Git source before and after. The tracked midterm tracker was unchanged. Each suite completed under the specified profile with the regular project settings.

| Command | Exit | Observed result |
| --- | ---: | --- |
| `uv sync --locked` | 2 (initial) | Sandbox denied creating the default uv cache lock on a read-only filesystem. |
| `uv sync --locked` | 0 (approved retry) | Created the scratch venv with CPython 3.14.10, resolved 40 packages, installed 39. Hardlink fallback copied files into the venv. |
| `uv run --locked ruff check .` | 0 | All checks passed. |
| `uv run --locked ruff format --check .` | 0 | 79 files already formatted. |
| `uv run --locked mypy miniframe tests` | 0 | No issues in 73 source files. |
| `env HYPOTHESIS_PROFILE=dev uv run --locked pytest -q` | 0 | 3,032 passed, 0 failed, 0 skipped, in 138.37 s. Started 13:46:40 local. |
| `env HYPOTHESIS_PROFILE=ci uv run --locked pytest --cov=miniframe --cov-branch` | 0 | 3,032 collected and passed, 0 failed, 0 skipped, in 605.64 s. Started 13:49:02 local. Coverage 99.34%, above the 90% gate. |
| `cloc --quiet --by-file miniframe` | 0 | 31 files, 3,972 production code lines, 354 comment/docstring lines and 960 blanks. |
| `cloc --quiet tests` | 0 | 42 files, 14,947 test code lines, including opt-in benchmarks. |
| `git diff --check` | 0 | Starting and final tracked diff checks passed. For each new document, `git diff --no-index --check /dev/null <file>` returned 1 for the addition and emitted no whitespace diagnostics. |

Gate logs and coverage JSON are in `/tmp/miniframe-p00.ocbQHToc/` for the audit session. Each ordinary suite ran once per profile. `uv run --locked coverage json` exited 0. The result has 13 missing statements, 17 missing branches and 20 default-excluded lines. Coverage counts match the instructor report.

## Historical and local metrics

| Measure | Historical student report | Early-final instructor at `2364f59` | P00 local, same tree |
| --- | --- | --- | --- |
| Core LOC | 3,557 with all judgment files or 3,218 under the more restrictive midterm-derived subtotal, README and testing audit | 3,409, 22 files under early-final Appendix A | 3,409, same 22 files |
| Production / test LOC | 3,972 production and 14,827 test LOC in the historical audit | 3,972 / 14,947 | 3,972 / 14,947. The frozen `276fd03` archive separately measured 14,837 test LOC. |
| Ordinary suite | 3,032 in submission validation and 3,015 in the frozen mutation preflight | 3,032 collected and passed in each profile, 0 failed/skipped | 3,032 passed in each profile, 0 failed or skipped |
| Statement / branch / combined coverage | Submission 3,240/3,253 and 1,247/1,264, 99.34% combined | Same numerators and denominators | 3,240/3,253 statements (99.60%), 1,247/1,264 branches (98.66%), 4,487/4,517 combined (99.34%) |
| Static checks | Ruff and mypy pass in submission validation | Ruff passed. mypy was unavailable to the instructor. | Ruff and mypy passed |
| Manual sabotage | 61/61 across four local catalogs, including 18/18 adapted instructor midterm faults against frozen production | 62/68 with six misses, including all 18 adapted midterm cases caught | Located 68 diffs and checked applicability. Detection campaign pending. |
| Full mutation | At `276fd03`, 5,905 over 23 modules with 4,940 killed, 217 survived, 12 exit −24 and 736 exit 255. Strict 83.66%, inclusive 96.33%. | 6,393 over 25 with 5,431 killed, 184 survived, 0 uncovered, 9 timeouts and 769 runner errors. Strict 85.0%, inclusive 97.1%. | Deferred to P11. |
| Targeted follow-up | 40/40 focused gap detections after frozen campaign at `276fd03` | On 23 matching modules, 84.4% strict and 97.0% inclusive | Existing evidence reviewed. |
| Confirmed defects | Midterm Bugs 1–5 tracked in historical process | Bugs 1–5 fixed and Bugs 6–7 confirmed | H6 and H7 independently reproduced. Existing H1–H5 regressions ran inside the ordinary suite. The external H1–H5 harness and instructor probes remain unverified locally. |

The docs distinguish the frozen campaign from the subsequent tests. `git diff --numstat 276fd03 HEAD -- miniframe tests pyproject.toml uv.lock` reports only four test files changed (131 additions and one deletion). The cloc test count rises by 110 lines between these Git snapshots (14,837 to 14,947). The historical audit prose reports 14,827, 10 fewer than the frozen Git archive measurement. The precise inputs of that older line-count command were not preserved in the prose. The 751/754 runner-error summary in early-final §13 cites the earlier student audit section for Patch 21 at `ccc3d25`. The later frozen campaign records 736 raw exit-255 results, with eight sampled body failures, four collection-only and 724 unreplayed. These describe distinct datasets. The instructor's 40/769 reruns are a third dataset, and its `eval._check_height` mutant 2 stayed unresolved after two longer attempts. The strict score counts only kills. The inclusive score adds all timeout and runner-error records as a reporting convention.

The saved frozen campaign report and `results/combined.json` agree with the frozen aggregate ledger quoted above. The nine configured baseline mutation paths and missing CI database restore/save steps were verified in `pyproject.toml` and `.github/workflows/ci.yml`. The locked mutmut code reads `type_check_command` and calls `set_mutant_under_test("stats")` during stats collection. The report's proposed environment-variable guard remains to be verified under actual instrumentation in P09.

The instructor's randomized 260,000 lazy plans, 37,208 external differential cases and more than 200,000 format inputs are historical observations. P00 ran the existing suite and the bounded defect probe below. No fresh broad randomized audit, remote CI job, sabotage test campaign, optional benchmark or mutmut campaign ran in P00.

## Algorithmic core count

The local calculation used the precise Appendix A inclusion list and the report's sort-merge slice, from `_sorted_valid_rows` up to but excluding `_names`. cloc counts Python docstrings as comments. cloc 2.10 and the instructor's 2.12 give the same code totals.

```sh
cloc --quiet --by-file miniframe
cloc --quiet tests
sed -n '/^def _sorted_valid_rows/,/^def _names/{/^def _names/!p}' miniframe/ops/join.py |
  cloc --quiet --stdin-name=sort_merge.py -
```

| Appendix A core file under `miniframe/` | Code LOC | Counted LOC |
| --- | ---: | ---: |
| bitmap.py | 111 | 111 |
| column.py | 365 | 365 |
| dtype.py | 47 | 47 |
| eval.py | 232 | 232 |
| kernels/aggregate.py | 265 | 265 |
| kernels/arithmetic.py | 86 | 86 |
| kernels/cast.py | 69 | 69 |
| kernels/compare.py | 65 | 65 |
| kernels/logic.py | 27 | 27 |
| ops/groupby.py | 64 | 64 |
| ops/join.py | 210 | 161 |
| ops/sort.py | 81 | 81 |
| ops/window.py | 109 | 109 |
| io/mf_format.py | 280 | 280 |
| io/csv_io.py | 244 | 244 |
| io/_atomic.py | 56 | 56 |
| io/_path.py | 9 | 9 |
| lazy/optimizer.py | 280 | 280 |
| lazy/schema.py | 172 | 172 |
| lazy/plan.py | 126 | 126 |
| expr.py | 283 | 283 |
| frame.py | 277 | 277 |
| **22-file subtotal** | **3,458** | **3,409** |

The 563 excluded production lines are 49 sort-merge lines, 176 in `series.py`, 138 in `lazy/frame.py`, 148 in `lazy/explain.py`, 6 in `errors.py`, and 46 package export lines. Empty package initializers contribute zero. The 3,557 student convention also counts the 148-line plan printer. The 3,218 restricted student subtotal excludes that printer, the 126-line lazy plan, and the 65 lines in the atomic and path helpers. Early-final Appendix A includes the latter 191, yielding 3,409. The measured core exceeds the 3,000-line requirement by 409.

## Confirmed defects

Both Appendix B Python blocks were extracted verbatim to scratch `harness/test_h6.py` and `harness/test_h7.py`. From the graded archive, with the scratch uv cache:

```sh
env HYPOTHESIS_PROFILE=dev uv run --locked pytest -q -p no:cacheprovider \
  ../harness/test_h6.py ../harness/test_h7.py
env PYTHONPATH=tests uv run --locked python ../harness/probe.py
```

The Appendix B pytest run exited **1** with **17 failures in 0.41 s** (H6 14, H7 3, no collection/import/setup errors). The supplemental probe exited **0** on exact expected differences and clean controls. It enabled debug storage checks and compared logical and physical input snapshots on each operation. An initial supplemental probe run used a duplicate alias for a successful H7 control and correctly got `SchemaError: duplicate output name: 'x'`. Distinct aliases repaired the scratch harness and the full probe then passed. The copied Appendix B tests were unaffected.

### Bug 6

Each H6 row built the lazy query successfully. The eager reference and plain lazy plan agreed, then optimized collection raised the different error shown below. Post-cast eager reference means executing the failing eager prefix.

| Code | Exact outcome |
| --- | --- |
| N | `SchemaError: column name must be a string` |
| C | `ComputeError: String to Int64 at position 0: expected a decimal integer` |
| S(list) | `TypeError: cannot use 'list' as a set element (unhashable type: 'list')` |
| S(set) | `TypeError: cannot use 'set' as a set element (unhashable type: 'set')` |
| D(list) | `TypeError: cannot use 'list' as a dict key (unhashable type: 'list')` |

| Appendix B input | Expected and actual eager/plain | Actual optimized | Verdict |
| --- | --- | --- | --- |
| Valid frame, `drop-list` | N | S(list) | Defect |
| Valid frame, `drop-set` | N | S(set) | Defect |
| Valid frame, `rename-list-value` | N | D(list) | Defect |
| Valid frame, `drop-then-select` | N | S(list) | Defect |
| Valid frame, `rename-then-select` | N | D(list) | Defect |
| Valid frame, `unique-then-select` | N | S(list) | Defect |
| Valid frame, `drop-nulls-then-select` | N | S(list) | Defect |
| Failed cast, `drop` | C | S(list) | Defect |
| Failed cast, `rename` | C | D(list) | Defect |
| Failed cast, `unique` | C | S(list) | Defect |
| Failed cast, `drop-nulls` | C | S(list) | Defect |
| Failed cast, `select-str-enum` | C | N | Defect |
| Failed cast, `with-columns-str-enum` | C | N | Defect |
| Failed cast, `group-by-str-enum` | C | N | Defect |

The supplemental probe checked list, set and dict for each of `drop`, rename target, nested `unique` subset item and nested `drop_nulls` subset item, all with a projection suffix. All 12 valid-frame optimized cases replaced N with a `TypeError`, and all 12 post-cast optimized cases replaced C with a `TypeError`. The TypeError substitutes the actual `list`, `set` or `dict` name in the message format above, with a dict key for rename and a set element for the other operations. Nine prefix cases (three valid prefixes of select/filter/with-columns × drop-list/drop-set/rename-list) also diverged. These bounded probes do not replicate the instructor's broader 48-case run.

Passing controls in all applicable modes were the three StrEnum calls on a valid source (N), eight invalid hashable names/targets (N), the isolated failed cast (C), and a valid rename/drop/unique/drop_nulls pipeline yielding `[(1,), (2,)]`. Overall 47 Bug 6 scenario rows differed in the probe, including the 14 Appendix B rows and overlapping supplemental cases. Thirteen control rows agreed, and the input snapshots remained equal. The findings point to hashing in `Schemas._derive` and projection requirements, and name conversion in `Schemas.named_outputs` before eager validation runs.

### Bug 7

The appendix inputs use two values of `2**62` plus a String column. The following outcomes are exact.

| Code | Exact outcome |
| --- | --- |
| T | `SchemaError: sum requires a numeric operand, got String` |
| U | `ColumnNotFoundError: column not found: 'zz'` |
| O | `ComputeError: Int64 overflow` |
| C | `ComputeError: String to Int64 at position 0: expected a decimal integer` |

| Operation order | Expected | Actual eager/plain/optimized | Verdict |
| --- | --- | --- | --- |
| String cumulative sum inside max, then multiplication overflow (H7) | T | O in all modes | Defect |
| Reverse of type/overflow | T | O in all modes | Defect |
| Addition overflow, then unknown operand `zz` (H7) | U | O in all modes | Defect |
| Unknown operand `zz`, then addition overflow | U | U in all modes | Pass |
| Failed cast, then String cumulative sum inside max (H7) | T | C in all modes | Defect |
| Reverse of cast/type | T | C in all modes | Defect |
| String `sum` and operand multiplication overflow, both orders | T | O in all modes | Defect (2 orders) |
| Final overflow from summing Int64 column and String `sum`, both orders | T | T in all modes | Pass (2 orders) |
| Typed empty input with contextual type error and multiplication | T | T in all modes | Pass |
| Unknown operand alone | U | U in all modes | Pass |
| Multiplication overflow alone | O | O in all modes | Pass |
| Failed cast alone | C | C in all modes | Pass |
| Successful aggregate on Int64 and parseable strings | `[(0, 6, 5)]` | `[(0, 6, 5)]` in all modes | Pass |

Seven of ten grouped expression-order rows demonstrate Bug 7 across all three modes. The other three order rows and all five single-error/empty/positive controls passed. Eager `select` retained its left-to-right behavior in two separate control calls (O and T respectively). Inputs remained unchanged. `evaluate_grouped` evaluates row-local operands before some schema checks in `reduce_groups` and per-group evaluation. The passing final-overflow control distinguishes operand computation from overflow during aggregate finalization.
