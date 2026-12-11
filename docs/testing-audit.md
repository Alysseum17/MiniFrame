# MiniFrame quality audit

## Current CI and mutation configuration

This section describes the configuration after P09. Nothing in it is a new measurement of mutation
results.

**Hypothesis profiles.**

| Profile | Examples | Generation | `print_blob` | Example database |
| --- | ---: | --- | --- | --- |
| `dev` | 100 | random | on | `.hypothesis/examples` under the working directory, set explicitly |
| `ci` | 500 | random | on | `.hypothesis/examples` under the working directory, set explicitly |
| `mutation` | 30 | `derandomize=True`, no deadline | on | none |

In Hypothesis 6.170.17, `derandomize=True` turns the example database off, so a mutation-profile run
never reads or writes `.hypothesis/examples`. Probes that loaded `tests/conftest.py` under each
`HYPOTHESIS_PROFILE` value confirmed all of these settings.

The database is passed explicitly because Hypothesis 6.170.17 loads its built-in `ci` settings,
with `database=None`, whenever `CI` or `GITHUB_ACTIONS=true` is set, and an unparented project
profile inherits them. Without the explicit database, GitHub Actions runs never wrote
`.hypothesis/examples`. Under those variables `dev` and `ci` also inherit `deadline=None` and a
suppressed `too_slow` health check; that predates the correction and is unchanged.

**CI example database.** `.github/workflows/ci.yml` sets `HYPOTHESIS_PROFILE: ci` for the whole job.
After the lint, format and mypy steps, it runs three steps around pytest:

1. **Key.** A step computes this prefix:
   ```text
   hypothesis-v1-<job>-<profile>-<runner OS>-<runner arch>-<python implementation>-<major.minor>-<hashFiles('uv.lock')>-
   ```
2. **Restore.** `actions/cache/restore` at commit `55cc834` (v6.1.0) restores `.hypothesis/examples`
   before pytest. Its key is the prefix followed by `<run_id>-<run_attempt>`, and its restore key is
   the prefix alone. A later run therefore receives the newest database saved under the same
   prefix, on any commit.
3. **Save.** `actions/cache/save` at the same commit stores the directory under the restore step's
   `cache-primary-key` output. The condition is
   `always() && (steps.tests.outcome == 'success' || steps.tests.outcome == 'failure')`.

The save condition has these effects:

- **Failure.** A run whose pytest step failed still saves the counterexamples it found.
- **Skip or cancellation.** No save is attempted when pytest was skipped by an earlier failure or
  cancelled.
- **Job result.** The save action turns every error into a warning, so it can neither fail a passing
  job nor pass a failing one.
- **Missing database.** A missing directory logs a warning and saves nothing.

Cache keys are immutable. A rerun therefore increments `run_attempt` and saves under a new key.

**Cache scope.**

- **Push runs** save in their branch's scope.
- **`pull_request` runs** save in the pull request's merge-ref scope. They can read caches from the
  base and default branches, but no other branch or pull request reads theirs.
- **Fork pull requests** may be denied cache writes. The action reports that as a warning.

The workflow keeps `contents: read` and does not use `pull_request_target`. The cache is a
convenience, not an integrity mechanism. A failure found in CI must still become a committed
`@example` or regression test.

**Local evidence for the database premise.** The experiment used the `ci` profile and a temporary
working directory, so the user's database was untouched.

1. A property failing for `x >= 1000` failed and shrank to `x=1000`. It printed
   `@reproduce_failure('6.170.17', b'AEID6A==')` and wrote 19 files to an empty database.
2. A copy of that database in a fresh directory, run with only the `explicit` and `reuse` phases,
   failed on `x=1000`.
3. The same restricted run without a database executed no example, and Hypothesis reported a skip.
4. The blob decorator with `database=None` reproduced `x=1000`.

These steps show that a restored database replays the failure. They ran without `CI` set, so they
missed the CI default described above. The remote evidence is in
[Remote Hypothesis cache verification](#remote-hypothesis-cache-verification).

**Reproducing a CI failure.**

1. Find the failing test node in the log.
2. Rerun it locally with `HYPOTHESIS_PROFILE=ci`, or apply the printed versioned
   `@reproduce_failure` blob under the locked Hypothesis version.
3. Minimize the failure and understand it.
4. Add a permanent `@example` or regression test.
5. Fix the defect.
6. Remove the temporary blob decorator.

**Mutation configuration.** `[tool.mutmut] only_mutate` in `pyproject.toml` is the canonical scope:
the 25 instructor modules plus `miniframe/expr_schema.py`, 26 of the package's 32 Python files.
The 6 excluded files, `miniframe/__init__.py`, `miniframe/io/__init__.py`, `miniframe/kernels/__init__.py`, `miniframe/lazy/__init__.py`, `miniframe/ops/__init__.py` and `miniframe/errors.py`, contain no function
bodies. `tests/test_mutation_configuration.py`
checks the list against the package.

`tests/conftest.py` raises the recursion limit to 4,000 when mutmut's `MUTANT_UNDER_TEST` variable is
present. `type_check_command` stays unset.

No mutation command ran in P09. P11 then ran, with authorization, the real statistics run, the
instrumented clean control (4,540 passed), a smoke run and the full 26-module campaign at
`b1e6b65`: 6,843 mutants, 84.57% strict and 96.70% inclusive. The results, the triage of all 226
survivors and the final verification are in the [release mutation audit](release-mutation-audit.md);
the procedure is in the [mutation runbook](mutation-runbook.md).

P11D then ran one confirmation campaign with the same infrastructure, scope and mutants against the
release candidate `e4c8fe3` and its 4,557 tests. This is the current result: 5,793 killed, 218
survived, 13 timeouts and 819 runner errors (exit 255); 84.66% strict and 96.81% inclusive. All
eight testing gaps found at `b1e6b65` are killed, and no mutant newly survives. Two `to_float`
mutants changed from killed to timeout; the bounded diagnosis is in the
[final mutation report](final-mutation-report.md), which also has the per-mutant comparison.

That campaign predates the example-database correction in `tests/conftest.py`. The correction
changes no production code, mutation configuration or test case, and the effective `mutation`
profile settings, including `database=None`, are identical before and after it, so the results
stand.

### Remote Hypothesis cache verification

All runs used the unchanged workflow. Every cache key begins with this prefix, written `<prefix>`
below:

```text
hypothesis-v1-checks-ci-Linux-X64-cpython-3.14-b487ace80849153303b46f272ac485be9c0aed81c558d6c8946b21460b3dece7-
```

**Final `main` CI.** [Run 48790339809](https://github.com/Alysseum17/MiniFrame/actions/runs/48790339809) on `089c710`, the merge of pull request #5, passed
with 4,557 tests and 99.44% combined coverage. Restore: `Cache not found` for
`<prefix>48790339809-1`. Save: `Path Validation Error`, because `.hypothesis/examples` did not
exist. That was the `database=None` CI default, not only a first-run miss.

**Experiment.** The temporary branch `verify/hypothesis-cache` at `a923e56` is `089c710` plus the
`conftest.py` correction and `tests/test_remote_hypothesis_cache_probe.py`. The probe asserts
`x < 1000` for integers from 0 to 1,000,000. When `GITHUB_RUN_ATTEMPT` is above 1 it runs only
`Phase.reuse`. Its source and database key are the same in every attempt. It prints its attempt,
phases, database and each value.

| Local control (`CI=true`, `GITHUB_ACTIONS=true`, `ci` profile) | Result |
| --- | --- |
| All phases, empty database | Failed after 43 calls, shrank to `x=1000`, blob `AEID6A==`, 23 files |
| Reuse only, that database | Failed, two calls, both `x=1000` |
| Reuse only, empty database | Skipped: "Hypothesis has been told to run no test cases"; no files |

**Attempt 1.** [Run 48806567044, attempt 1](https://github.com/Alysseum17/MiniFrame/actions/runs/48806567044/attempts/1):

- Restore: `Cache not found` for `<prefix>48806567044-1`.
- Pytest: `1 failed, 4557 passed`. The only failure is the probe, which ran all phases with
  `database=DirectoryBasedExampleDatabase(PosixPath('.hypothesis/examples'))`, made 40 calls and
  shrank to `x=1000` (`AssertionError: intentional probe failure: x=1000`, blob `AEID6A==`).
- Save: it ran after the failed pytest step and logged
  `Cache saved with key: <prefix>48806567044-1`.
- Persistence: `gh cache list` shows that key as cache id 11973472321, 1,256 bytes, ref
  `refs/heads/verify/hypothesis-cache`.

**Attempt 2.** [Run 48806567044, attempt 2](https://github.com/Alysseum17/MiniFrame/actions/runs/48806567044/attempts/2), started with `gh run rerun` on the same commit:

- Restore: primary key `<prefix>48806567044-2` missed, and the prefix restore key returned
  `Cache restored from key: <prefix>48806567044-1` (1,256 B).
- Pytest: `1 failed, 4557 passed`. The probe ran `phases=['reuse']` only and made two calls, both
  `x=1000` (the replay and Hypothesis's final reproduction), so no example was generated. It failed
  with the same assertion and blob.
- Save: `Cache saved with key: <prefix>48806567044-2`.

The local control shows that a reuse-only run without a restored database skips the probe. The
attempt 2 failure therefore came from the counterexample saved by attempt 1.

**Limitations.**

- Caches are branch-scoped. The temporary branch's entries are not visible to `dev` or `main`, so
  their first run after the correction starts from an empty database.
- A successful run may leave `.hypothesis/examples` absent, for example when no property failed.
  The save step then logs the missing-path warning and saves nothing, which is expected.
- The probe was never added to `dev` or `main`.

**`main` with the correction.** Pull request #6 merged the correction into `main` as `770f902`.
[Run 48812298987](https://github.com/Alysseum17/MiniFrame/actions/runs/48812298987) on that
commit passed with 4,557 tests and 99.44% combined coverage. Restore: `Cache not found` for
`<prefix>48812298987-1`, as expected for the first `main` run after the correction. Save: the
missing-path warning, because no property failed. `tests/conftest.py` and the workflow there are
identical to `a923e56`.

## Final frozen mutation campaign

This is the historical 23-module campaign at `276fd03`. The release campaign at `b1e6b65` is
described in the [release mutation audit](release-mutation-audit.md), and the final confirmation
campaign at `e4c8fe3` in the [final mutation report](final-mutation-report.md). The anchor keeps its
name for existing links.

The completed full campaign ran against `276fd03afa3acf9b798d9e0be604035a2350ebc1` on `dev`. Its persistent root is
`~/.local/state/miniframe/mutation/276fd03afa3acf9b798d9e0be604035a2350ebc1/`.
The original aggregates, per-mutant results and actual saved diffs are in `results/report.md`,
`results/combined.json`, `results/survivors.json` and `results/{A,B,C}/`. Attempt metadata,
checkpoints and logs remain in `metadata/` and `logs/`.

The audit checked the commit and Git blob inventory, copied source and test blobs, configuration
checksums, runtime versions, completed metadata, CLI result listings, native CI JSON,
per-mutant rows, generated function indexes, checkpoints, survivor diffs and exported log copies.
The three scopes below contain 23 distinct files and 5,905 unique mutant IDs. Every ID has a
recorded final verdict. Untested, uncovered, skipped, interrupted, suspicious, segfault and
type-check results all have zero entries.

### Environment and scope

All campaigns used CPython 3.14.10, mutmut 3.8.1, pytest 9.2.0 and Hypothesis 6.170.17.
They used the `mutation` profile with 30 examples, deterministic generation and no
Hypothesis deadline. The pytest selection was `tests/` with opt-in benchmarks excluded.
Mutmut ran sequential campaigns with a forkserver, no warmup and at most 12 workers.
The successful preflight ran 3,015 clean tests. Campaign C's first attempt ended during stats
collection when instrumentation exhausted Python's 1,000-frame recursion budget in
`test_deep_plans_are_optimized_without_extra_recursion`. The uninstrumented control passed.
C's isolated mutmut entry point sets 4,000 for `run`, inherited by forked processes.
C resumed the same 1,310 mutant IDs. Neither the frozen source, the frozen tests nor the
recorded mutation configuration changed.

Strict score is pytest failures divided by all generated mutants. The instructor-methodology
figure follows the existing reporting convention of dividing pytest failures plus all
mutmut-labelled timeouts by generated mutants. That second figure includes exit 255.
The evidence below distinguishes these outcomes from verified pytest failures. Process
durations include generation and control tests and exclude downtime and export. C's 629.8 s
includes 45.3 s for the failed attempt and 584.5 s for the successful resume.

| Scope | Total | Killed | Survived | mutmut timeouts | Exit 255 subset | Strict | Instructor method | Process time (s) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 1853 | 1660 | 64 | 129 | 121 | 89.58% | 96.55% | 1344.4 |
| B | 2742 | 2049 | 74 | 619 | 615 | 74.73% | 97.30% | 3896.0 |
| C | 1310 | 1231 | 79 | 0 | 0 | 93.97% | 93.97% | 629.8 |
| A+B | 4595 | 3709 | 138 | 748 | 736 | 80.72% | 97.00% | 5240.4 |
| A+B+C | 5905 | 4940 | 217 | 748 | 736 | 83.66% | 96.33% | 5870.2 |

### Module totals and exact campaign scopes

| Scope | Module | Total | Killed | Survived | mutmut timeouts | Exit 255 subset | Strict | Instructor method |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A | `miniframe/bitmap.py` | 205 | 98 | 1 | 106 | 106 | 47.80% | 99.51% |
| A | `miniframe/kernels/logic.py` | 49 | 49 | 0 | 0 | 0 | 100.00% | 100.00% |
| A | `miniframe/kernels/compare.py` | 119 | 118 | 1 | 0 | 0 | 99.16% | 99.16% |
| A | `miniframe/ops/sort.py` | 157 | 151 | 5 | 1 | 0 | 96.18% | 96.82% |
| A | `miniframe/ops/join.py` | 376 | 353 | 18 | 5 | 0 | 93.88% | 95.21% |
| A | `miniframe/ops/groupby.py` | 85 | 73 | 12 | 0 | 0 | 85.88% | 85.88% |
| A | `miniframe/ops/window.py` | 231 | 212 | 2 | 17 | 15 | 91.77% | 99.13% |
| A | `miniframe/io/_atomic.py` | 83 | 73 | 10 | 0 | 0 | 87.95% | 87.95% |
| A | `miniframe/io/mf_format.py` | 548 | 533 | 15 | 0 | 0 | 97.26% | 97.26% |
| B | `miniframe/column.py` | 706 | 342 | 10 | 354 | 354 | 48.44% | 98.58% |
| B | `miniframe/dtype.py` | 19 | 1 | 0 | 18 | 18 | 5.26% | 100.00% |
| B | `miniframe/kernels/arithmetic.py` | 217 | 207 | 7 | 3 | 0 | 95.39% | 96.77% |
| B | `miniframe/kernels/cast.py` | 112 | 109 | 3 | 0 | 0 | 97.32% | 97.32% |
| B | `miniframe/kernels/aggregate.py` | 346 | 317 | 29 | 0 | 0 | 91.62% | 91.62% |
| B | `miniframe/eval.py` | 453 | 426 | 16 | 11 | 10 | 94.04% | 96.47% |
| B | `miniframe/expr.py` | 501 | 333 | 8 | 160 | 160 | 66.47% | 98.40% |
| B | `miniframe/frame.py` | 388 | 314 | 1 | 73 | 73 | 80.93% | 99.74% |
| C | `miniframe/io/_path.py` | 10 | 10 | 0 | 0 | 0 | 100.00% | 100.00% |
| C | `miniframe/io/csv_io.py` | 340 | 326 | 14 | 0 | 0 | 95.88% | 95.88% |
| C | `miniframe/lazy/explain.py` | 164 | 154 | 10 | 0 | 0 | 93.90% | 93.90% |
| C | `miniframe/lazy/optimizer.py` | 472 | 446 | 26 | 0 | 0 | 94.49% | 94.49% |
| C | `miniframe/lazy/plan.py` | 59 | 59 | 0 | 0 | 0 | 100.00% | 100.00% |
| C | `miniframe/lazy/schema.py` | 265 | 236 | 29 | 0 | 0 | 89.06% | 89.06% |

### Timeout and runner evidence

The frozen raw counts are 4,940 exit 1, 217 exit 0, 12 exit −24 and 736 exit 255.
The installed mutmut 3.8.1 maps both −24 (SIGXCPU) and 255 to `timeout`.
The forkserver catches an exception escaping its test runner and calls `os._exit(-1)`,
which the parent reads as 255. In this installed runner, pytest exit 4 raises
`BadTestExecutionCommandsException`. A mutation can trigger that path by breaking a
test module during collection when mutmut requests one of its test nodes. A runner
configuration error can also trigger it. Worker standard output and error are redirected
to the null device. The forkserver delivers the status without the measured child
duration and the parent stores 0.0 for every per-mutant duration. These logs therefore
cannot establish the individual cause of every historical 255 or distinguish a CPU
resource-limit signal from the wall-clock watchdog, which also sends SIGXCPU.

Selected nodes for the window bounds, scalar dtype and DataFrame constructor mutants
also reproduced the installed runner's command exception. Each identical node returned
0 through that runner on the instrumented original.

| Frozen verdict | Focused isolated checks | Evidence |
| --- | --- | --- |
| −24, nine nontermination candidates | Sort `x_argsort__mutmut_115`; join `x__run_end__mutmut_2`, `16`, `17` and `x_sort_merge_join_pairs__mutmut_23`, `28`; window `x_rank__mutmut_31`, `32`; eval `x_broadcast_scalar__mutmut_27` | Each concrete input passed on the original function and reached SIGXCPU with the saved mutant active under a two-second CPU cap. The diffs stall loop progress or remove the bound from `repeat`. |
| −24, three remaining signals | `miniframe.kernels.arithmetic.x_multiply__mutmut_4`, `5`, `6` | Each removes a required call argument and failed the existing arithmetic selection with TypeError. Its clean control passed. These replays support genuine assertion-path detection via pytest failures. They do not establish why the original worker received SIGXCPU. |
| 255, eight body failures | Bitmap `xǁBitmapǁslice__mutmut_1` and `xǁBitmapǁfrom_bools__mutmut_1`; column `x__build_storage__mutmut_1`, `x__check_bitmap__mutmut_1`; dtype `xǁDTypeǁaccepts__mutmut_1`; expr `xǁExprǁ__eq____mutmut_4`; eval `x_evaluate_expr__mutmut_1`; frame `xǁDataFrameǁ_slice_end__mutmut_1` | With collection allowed to continue, existing test bodies failed and their selections passed on the instrumented original. The expression case also broke collection for a lazy test module. |
| 255, four collection-only failures in the selected replay | Window `x_resolve_min_periods__mutmut_2`; dtype `x_scalar_dtype__mutmut_1`; expr `xǁExprǁover__mutmut_1`; frame `xǁDataFrameǁ__init____mutmut_1` | Test-module construction failed with the mutant active. The same modules collected and ran on the instrumented original. These outcomes establish collection breakage in the replay. |

The remaining 724 exit-255 records were not replayed. No automatic kill credit was assigned to
them or to the four collection-only samples in the strict score. The instructor-methodology
figure is a mechanical comparison with the convention above. The frozen verdicts were kept
as exported, without substituting the new observations into the historical totals.

### Historical A+B comparison

Patch 21 ran at `ccc3d25f09fe13711d856af6c9eb5eeffc3ade9a`. The A and B module paths
match exactly. Both workflows used the same mutation profile, Python and mutmut versions,
forkserver and test selection. Patch 21 used three workers for A and the first part of B, then
12 for the rest of B. Refactors changed the generated mutations, including replacement of the
sort comparator and removal of the custom dtype hash. Changed workloads, tests and worker count
limit comparisons of elapsed time and aggregate kill rate.

| Scope | Patch 21 total | Final total | Patch 21 strict | Final strict | Patch 21 instructor method | Final instructor method |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 1,894 | 1,853 | 88.54% | 89.58% | 95.56% | 96.55% |
| B | 2,741 | 2,742 | 73.66% | 74.73% | 96.68% | 97.30% |
| A+B | 4,635 | 4,595 | 79.74% | 80.72% | 96.22% | 97.00% |

The earlier prose rounds Patch 21 A's instructor figure to 95.57%. Recomputing from the
preserved numerator 1,810 and denominator 1,894 gives 95.56% to two decimal places.
The new full A+B+C total includes six newly measured modules, so it has no Patch 21 counterpart.

### Focused follow-up and submission validation

[The survivor ledger](final-mutation-audit.md) records all 217 IDs and their evidence.
The review found 40 consequential test gaps, 130 equivalent mutants, 15 non-contractual
changes and 32 unreachable mutants. Focused tests detected all 40 gaps against the saved
instrumented functions with passing controls. The frozen production code was kept intact.
The four existing fault catalogs were replayed on that production source with passing controls
and detected all 61 scenarios. [Fault replay details](injected-bugs.md#final-replay-on-the-frozen-source)

| Validation | Result |
| --- | --- |
| `uv run ruff check .` | Passed |
| `uv run ruff format --check .` | Passed, 79 files already formatted |
| `uv run mypy miniframe tests` | Passed, 73 checked source files |
| `uv run pytest -q` | 3,032 passed in 169.57 s |
| `HYPOTHESIS_PROFILE=ci uv run --locked pytest --cov=miniframe --cov-branch` | 3,032 passed in 703.82 s. Statements 3,240/3,253 (99.60%), branches 1,247/1,264 (98.66%), 99.34% combined. The 90% gate passed. |
| Focused mutation verification | 40 of 40 detected, each with a passing control |
| `git diff --check` | Passed |

The validation used the existing locked environment via uv 0.13.12 in offline and no-sync mode.

The coverage run uses the established 90% gate. A fresh cloc 2.10 count gives 3,218 core lines
with the instructor's judgment files and 3,557 with all judgment files. Scale benchmark
measurements are from Patch 23.1. The follow-up used focused mutant replays.

## Historical audit (Patch 23 and 23.1)

This section describes the Patch 23.1 source: commit `8e9e347` plus the uncommitted Patch 23 and Patch 23.1 changes. Production changes are the contract docstrings of Patch 23 and the Boolean sort predicate of Patch 23.1 (STY-11). The later sections keep earlier results and name the commit each one ran against. They are not results for the final source unless this section says so.

### Commands and the source they ran on

Rows marked "Patch 23 source" ran before Patch 23.1 replaced the sort comparator. Every other row ran on the final Patch 23.1 source.

Linux x86-64 (Intel Core i5-13500H, 16 logical CPUs, 31 GiB RAM, kernel 7.3.7), CPython 3.14.10, uv 0.13.8 locally. CI pins uv 0.13.9. Remote CI was not run.

| Command | Result |
|---|---|
| `uv run ruff check .` and `uv run ruff format --check .` | Passed, 78 files already formatted |
| `uv run mypy miniframe tests` | Success: no issues found in 73 source files |
| `HYPOTHESIS_PROFILE=ci uv run --locked pytest --cov=miniframe --cov-branch` | 3,015 passed in 581.17 s. Coverage 99.34%, so the `fail_under = 90` gate passed |
| `uv run pytest -q`, default dev profile, after all changes | 3,015 passed in 129.18 s |
| Targeted mutmut run of `ops/sort.py` (Patch 23.1) | 157 mutants: 151 killed, 1 timeout, 5 equivalent survivors, in 284 s |
| `uv run pytest tests/benchmarks/test_runtime_benchmarks.py` | 23 passed in 6.47 s |
| `uv run pytest -s tests/benchmarks/test_scale_benchmarks.py` | 55 passed in 1,395 s. The 19 join and group-by cases, rerun with strengthened oracles: 19 passed in 922.5 s |
| `cloc --quiet --by-file miniframe` with the Appendix A classification | 3,557 core lines; 3,218 without the new judgment files |
| H1 to H5 and PP1 to PP6, ci profile (Patch 23 source) | 245 passed |
| PP6 expression fuzz, 2,300 examples per context (Patch 23 source) | 7 passed in 206.38 s, 16,100 trees |
| Fault replay of all four catalogs (Patch 23 source) | 61 of 61 detected, every control passed |
| `git diff --check` | Passed |

### Coverage

Statement coverage is **3,240/3,253 (99.60%)** and branch coverage is **1,247/1,264 (98.66%)**, 99.34% combined. The project configures no exclusions. coverage.py's default rules skip 20 lines of type-only declarations: the `@overload` stubs in `column.py`, the `...` protocol bodies in `kernels/aggregate.py` and the `if TYPE_CHECKING:` import in `frame.py`.

Patch 23 added two tests for consequential gaps. The debug-versus-production comparison covers the production branch of `Column` construction (`column.py` 224), which the suite missed because `conftest.py` enables invariant checks. The lazy join test with an invalid input covers the schema error path in `lazy/schema.py` 194. The 13 missed lines and 17 missed arcs left are not reachable through the public API on supported platforms:

| Location | Why it is not covered |
|---|---|
| `column.py` 38, 41 | Import-time platform checks for a 4-byte `array('i')`, 8-byte `q`/`d` and little-endian order. They raise only on unsupported platforms. |
| `dtype.py` 41→exit, 56→exit; `lazy/explain.py` 155→exit; `lazy/optimizer.py` 277→exit; `lazy/plan.py` 164→exit; `lazy/schema.py` 178→exit | Exhaustive `match` statements over closed sets of members or plan nodes. The fall-through arc exists only for a member that does not exist. |
| `eval.py` 224; `ops/groupby.py` 61, 65, 69 | Defensive shape checks on partitioned window results. Patch 21 found the mutants here unreachable, because every window operation returns one value per input row. |
| `expr.py` 399–400 | `with_children` on an expression without operands. Every caller passes only expressions that have operands. |
| `io/_atomic.py` 51 | A `FileNotFoundError` whose errno is not ENOENT. The operating system does not raise one. |
| `lazy/explain.py` 93–94, 102 | Fallback formatting for expression and argument types that the builders never place in a plan. |
| `lazy/optimizer.py` 208 | A projection with an unknown input schema or duplicate outputs. A predicate moves only when its input schema is known, so this check is defensive. Probes with a missing column and with duplicate outputs below a filter did not reach it. |

Subprocess tests run MiniFrame without coverage tracing, so their lines are not counted.

### Mutation and fault evidence

The full mutmut campaigns ran in Patch 21 on `ccc3d25`, before the Patch 21 test additions and the Patch 22 refactoring. As of Patch 23.1, a rerun was pending. The completed rerun appears in the [frozen campaign section](#final-frozen-mutation-campaign). The [Patch 21 section](#patch-21-full-mutation-campaigns) gives the details.

| Measure | Campaign A, 9 configured modules | Campaign B, 8 further modules | Combined |
|---|---:|---:|---:|
| Generated and executed mutants | 1,894 | 2,741 | 4,635 |
| Strict score: pytest failures / generated | 88.54% | 73.66% | 79.74% |
| Instructor-comparable: failures and all mutmut timeouts / generated | 95.57% | 96.68% | 96.22% |
| Survivors | 84 | 91 | 175 |

The design 10.7 target of 80% over the nine configured modules is met by Campaign A on `ccc3d25` under both scores. Of the 175 survivors, 33 were genuine and the tests added in Patch 21 killed all 33 in a focused mutmut rerun. 114 were equivalent, 4 non-contractual and 24 on test-only or unreachable paths. Runner errors (exit 255) were checked directly: 751 of 754 failed real tests, and 3 `DType.__hash__` mutants broke the import. The strict scores are therefore lower bounds on the test strength, not a regression.

**Targeted run on the final sort module (Patch 23.1).** After the comparator change, mutmut 3.8.1 mutated all of `ops/sort.py` in a disposable copy, with `HYPOTHESIS_PROFILE=mutation`, 8 workers and the 11 test files that sort (`test_sort`, `test_complexity`, `test_frame`, `test_dataframe_oracles`, `test_metamorphic`, `test_stateful_frame`, `test_window`, `test_series`, `test_lazy_frame`, `test_regressions`, `test_join`). It took 284 s. Of 157 mutants, 151 were killed, 1 timed out and 5 survived: a strict score of 96.18%, or 96.82% counting the timeout. All 24 mutants of the new `_precedes` predicate were killed. At the midterm, 9 of 38 mutants of `_compare_rows` survived, 8 of them only changing the magnitude of the returned integer. The 5 survivors are in `argsort` and are equivalent. Three relax `zip(strict=True)` over flag tuples that `_flags` has already checked, one changes the initial filler of the merge buffer, which is overwritten before it is read, and `width <= length` adds a final pass that copies the merged run unchanged. The timeout is `width = 2`, which never terminates.

On the Patch 23 source, before the Patch 23.1 sort change, the fault catalogs were replayed instead of the mutant population. 18 of 18 instructor sabotages, 12 of 12 design faults, 13 of 13 historical gap faults and 18 of 18 faults derived from genuine survivors were detected, each with a passing control ([injected-bugs](injected-bugs.md#fault-replay-on-the-patch-23-source)).

### Expression fuzzing

The PP6 generated-schema expression property ran with 2,300 examples for each of its seven contexts, 16,100 generated trees in total, in 206 s on the Patch 23 source. All passed. The instructor's campaign used 16,000 trees and found uncontrolled exceptions only in positional Series access, which API-01, API-02 and DEC-11 fixed. The run used a temporary profile outside the repository that differs from `ci` in `max_examples=2300` and `deadline=None`.

### MF1 resource checks

`test_tiny_files_with_extreme_claims_have_bounded_allocation` traces five tiny MF1 files whose headers claim extreme sizes and requires a peak allocation below 1 MiB. `test_tiny_files_with_extreme_claims_are_rejected_using_little_cpu_time` reads the same files and, after each read returns, requires the elapsed process CPU time to be below 0.25 s. Measured times are 0.04–0.11 ms. The check measures time after the call returns. It does not enforce a timeout, so a decoder that never returned would hang the test instead of failing it. A decoder that looped over the claimed offsets used 1.44 s and failed the check.

### Benchmarks

Both benchmark modules are opt-in: `tests/benchmarks/` is excluded from the default run.

**Small-input module.** `uv run pytest tests/benchmarks/test_runtime_benchmarks.py` passed 23 tests in 6.47 s. Medians of nine rounds, with the invariant checks of `tests/conftest.py` on:

| Operation | 2,048 rows, ms | 4,096 rows, ms | 2n/n |
|---|---:|---:|---:|
| Stable frame sort | 21.66 | 70.85 | 3.27 |
| Hash join pairs | 12.20 | 21.31 | 1.75 |
| Sort-merge join pairs (test oracle) | 42.11 | 134.47 | 3.19 |
| GroupBy, eight groups | 9.34 | 18.70 | 2.00 |
| GroupBy, n/2 groups | 20.24 | 36.74 | 1.82 |
| Rolling minimum, width 16 | 13.30 | 26.88 | 2.02 |
| Rolling minimum, width 256 | 13.34 | 27.41 | 2.06 |
| Rolling sum, width 256 | 7.34 | 15.07 | 2.05 |
| Naive sum of each 256-row slice | 5.98 | 12.43 | 2.08 |
| MF1 read | 1.25 | 2.45 | 1.95 |
| MF1 write | 1.21 | 2.50 | 2.07 |

Single wall-clock runs on this machine are noisy. Two more runs of the sort and join cases gave sort ratios of 2.11 and 2.02 and sort-merge ratios of 3.80 and 2.16, so the first-run sort ratio of 3.27 was not reproducible. The deterministic work counts in `tests/test_complexity.py`, which run with every suite, are the regression evidence for the complexity bounds.

**Scale module (design 11.1).** `uv run pytest -s tests/benchmarks/test_scale_benchmarks.py` passed 55 tests in 1,395 s. Each test checks its result against an independent Python oracle before it reports. The join and group-by oracles were then strengthened to compare complete pair lists, joined rows and all five aggregates, and only those 19 cases were rerun: 19 passed in 922.5 s. Their tables below come from the rerun; the other scenarios come from the first run. Every timing is one wall-clock call in production mode (invariant checks off, as for library users). Peak memory is a separate traced call with `tracemalloc`, which sees Python allocations only, not the process's resident size. The table below gives every scenario of design 11.1 at the documented sizes.

**Sort** (`DataFrame.sort`, keys of 10⁶, 10³ and 10² distinct values, output compared with Python's stable `sorted`):

| Keys | Nulls | 10³ | 10⁴ | 10⁵ | 5·10⁵ | 10⁶ | 10⁶ / 5·10⁵ |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 0% | 0.017 s | 0.238 s | 1.384 s | 10.615 s | 20.317 s | 1.91 |
| 1 | 30% | 0.016 s | 0.156 s | 1.777 s | 7.964 s | 18.449 s | 2.32 |
| 3 | 0% | 0.021 s | 0.166 s | 2.482 s | 12.222 s | 26.736 s | 2.19 |
| 3 | 30% | 0.028 s | 0.165 s | 2.179 s | 14.456 s | 28.963 s | 2.00 |

**Join pairs** (inner; left keys 0..n−1, a share of them matched exactly once on the right; the pair list must equal the expected left-major list exactly):

| n per side | Algorithm | Selectivity | Pairs | Time | Peak traced |
|---:|---|---:|---:|---:|---:|
| 100,000 | hash | 1% | 1,000 | 0.62 s | 24.9 MiB |
| 100,000 | hash | 50% | 50,000 | 0.88 s | 29.6 MiB |
| 100,000 | hash | 100% | 100,000 | 0.55 s | 34.6 MiB |
| 100,000 | sort-merge | 1% | 1,000 | 3.02 s | 8.5 MiB |
| 100,000 | sort-merge | 50% | 50,000 | 3.69 s | 16.3 MiB |
| 100,000 | sort-merge | 100% | 100,000 | 4.28 s | 24.3 MiB |
| 1,000,000 | hash | 1% | 10,000 | 5.21 s | 239.3 MiB |
| 1,000,000 | hash | 50% | 500,000 | 5.64 s | 288.0 MiB |
| 1,000,000 | hash | 100% | 1,000,000 | 6.13 s | 337.8 MiB |
| 1,000,000 | sort-merge | 1% | 10,000 | 26.61 s | 85.4 MiB |
| 1,000,000 | sort-merge | 50% | 500,000 | 32.00 s | 164.2 MiB |
| 1,000,000 | sort-merge | 100% | 1,000,000 | 26.27 s | 244.5 MiB |

**Join skew** (every key equal on both sides, so the output is n² pairs):

| n per side | Algorithm | Pairs | Time | Peak traced |
|---:|---|---:|---:|---:|
| 500 | hash | 250,000 | 13.2 ms | 17.1 MiB |
| 500 | sort-merge | 250,000 | 19.6 ms | 17.1 MiB |
| 1,000 | hash | 1,000,000 | 54.8 ms | 69.0 MiB |
| 1,000 | sort-merge | 1,000,000 | 124.8 ms | 69.1 MiB |

A full `DataFrame.join` of two 10⁶-row frames with 50% selectivity took 7.03 s with a traced peak of 288.1 MiB. Its schema and every joined row must equal the expected rows.

**GroupBy** (10⁶ rows; one aggregate is `sum`, five are `sum`, `mean`, `min`, `max`, `count`; every output row, including all five aggregates, must equal a Python model of each group):

| Groups | Aggregates | Time | Peak traced |
|---:|---:|---:|---:|
| 10 | 1 | 3.11 s | 61.8 MiB |
| 10 | 5 | 13.76 s | 61.8 MiB |
| 1,000 | 1 | 6.00 s | 62.2 MiB |
| 1,000 | 5 | 15.85 s | 62.2 MiB |
| 100,000 | 1 | 7.09 s | 92.3 MiB |
| 100,000 | 5 | 15.68 s | 92.7 MiB |

**Rolling windows** (10⁶ rows, `min_periods=1`; the naive scan applies the C builtins `min` or `sum` to each window slice, and its results must be equal):

| Window | Operation | MiniFrame | Naive O(n·k) scan |
|---:|---|---:|---:|
| 10 | min | 9.49 s | 0.53 s |
| 10 | sum | 6.47 s | 0.66 s |
| 1,000 | min | 9.45 s | 21.24 s |
| 1,000 | sum | 5.79 s | 10.67 s |

**Filter and arithmetic** (10⁶ rows):

| Operation | Rows kept | Time |
|---|---:|---:|
| Filter, selectivity 1% | 10,028 | 1.85 s |
| Filter, selectivity 50% | 500,295 | 5.07 s |
| Filter, selectivity 99% | 989,927 | 7.12 s |
| `col("a") * 2 + col("b")`, Int64 and nullable Float64 | 1,000,000 | 1.73 s |

**Files** (10⁶ rows of nullable Int64, Float64 and String; the file read back must equal the frame):

| Format | File size | Write | Write peak traced | Read | Read peak traced |
|---|---:|---:|---:|---:|---:|
| MF1 | 28.6 MiB | 1.45 s | 376 KiB | 1.88 s | 43.7 MiB |
| CSV | 40.2 MiB | 10.30 s | 131 KiB | 23.64 s | 284.1 MiB |

**Column memory** (10⁶ values; MiniFrame buffers plus the validity bitmap against a Python list and its distinct objects, from `sys.getsizeof`):

| DType | Column, bytes per value | List, bytes per value | List / column |
|---|---:|---:|---:|
| Int64 | 8.31 | 40.44 | 4.87 |
| String | 20.49 | 64.34 | 3.14 |

Observations:

- Sort grows by 1.9–2.3 from 5·10⁵ to 10⁶ rows, consistent with O(n log n) (expected ratio about 2.1). At 10⁶ rows three keys cost 1.3 to 1.6 times one key, and 30% nulls change the time by less than 10% in either direction.
- Hash join time depends little on selectivity and grows 6 to 11 times from 10⁵ to 10⁶ rows. The sort-merge oracle is 4 to 8 times slower but traces less memory, because it builds no hash index. With all keys equal, both algorithms are output-bound: four times the pairs took about four times as long for hash and six times as long for sort-merge.
- GroupBy takes 3.1 to 7.1 s for one aggregate, rising with the number of groups, and five aggregates cost 2.2 to 4.4 times one. Traced memory grows from 62 to 93 MiB between 10 and 10⁵ groups.
- The rolling minimum and sum cost the same for windows of 10 and 1,000, as the monotonic deque and the exact running sum require. The naive scan in C is faster for a window of 10 but slows by 16 to 40 times at a window of 1,000.
- Filter time grows with the share of rows kept, because the kept rows are gathered.
- Writers stream to the file: traced peaks stay below 400 KiB for 10⁶ rows. MF1 reads 10⁶ rows in 1.9 s, and CSV, which parses and infers types from text, in 23.6 s.
- An Int64 column takes 8.3 bytes per value, and a list of distinct Python ints 4.9 times as much. For strings the list needs 3.1 times as much.

No resource limit was reached. All scenarios ran at the documented sizes. The skew case is limited to 1,000 rows per side because its output is quadratic: 10⁶ pairs at that size.

### Algorithmic core size

The instructor's Appendix A method is reproducible with cloc alone. `cloc --quiet --by-file miniframe` (cloc 2.10, docstrings counted as comments) gives the code lines of each file. Under that method a file is counted in full or not at all. The only partial file is `ops/join.py`, where the sort-merge part is a test oracle. Count it with:

```sh
sed -n '/^def _sorted_valid_rows/,/^def _names/{/^def _names/!p}' miniframe/ops/join.py | cloc --quiet --stdin-name=sort_merge.py -
```

| File under miniframe | cloc code | Core | Counted | Reason |
|---|---:|---|---:|---|
| bitmap.py | 111 | yes | 111 | Appendix A |
| column.py | 365 | yes | 365 | Appendix A |
| dtype.py | 47 | yes | 47 | Appendix A, by component |
| eval.py | 232 | yes | 232 | Appendix A |
| kernels/aggregate.py | 265 | yes | 265 | Appendix A |
| kernels/arithmetic.py | 86 | yes | 86 | Appendix A |
| kernels/cast.py | 69 | yes | 69 | Appendix A |
| kernels/compare.py | 65 | yes | 65 | Appendix A |
| kernels/logic.py | 27 | yes | 27 | Appendix A |
| ops/groupby.py | 64 | yes | 64 | Appendix A |
| ops/join.py | 210 | yes, without the sort-merge part | 161 | hash join; the 49 sort-merge lines are a test oracle (Appendix A) |
| ops/sort.py | 81 | yes | 81 | Appendix A |
| ops/window.py | 109 | yes | 109 | Appendix A |
| io/mf_format.py | 280 | yes | 280 | Appendix A |
| io/csv_io.py | 244 | yes | 244 | design 3.4 counts CSV (DOC-06) |
| lazy/optimizer.py | 280 | yes | 280 | constant folding, filter merging, predicate and projection pushdown |
| lazy/schema.py | 172 | yes | 172 | schema inference that decides which rewrites are safe |
| expr.py | 283 | judgment, counted | 283 | Appendix A counts it |
| frame.py | 277 | judgment, counted | 277 | Appendix A counts it |
| lazy/plan.py | 126 | judgment, counted | 126 | plan nodes read by the optimizer, as `expr.py` is read by the evaluator |
| lazy/explain.py | 148 | judgment, counted | 148 | plan and expression printing |
| io/_atomic.py | 56 | judgment, counted | 56 | atomic replacement, moved out of `mf_format.py`, which Appendix A counts |
| io/_path.py | 9 | judgment, counted | 9 | path argument check shared by the readers and writers |
| series.py | 176 | no | 0 | Appendix A: facade |
| lazy/frame.py | 138 | no | 0 | LazyFrame query-builder facade, like `series.py` |
| errors.py | 6 | no | 0 | exception declarations |
| __init__.py | 41 | no | 0 | exports |
| io/__init__.py | 3 | no | 0 | exports |
| lazy/__init__.py | 2 | no | 0 | exports |
| kernels/__init__.py | 0 | no | 0 | empty |
| ops/__init__.py | 0 | no | 0 | empty |
| **Total** | **3,972** | | **3,557** | |

- Core files without any judgment: **2,658**.
- With `expr.py` and `frame.py`, the two judgment files that Appendix A counts to reach the instructor's 2,326: **3,218**.
- With every judgment file, including the four added since the midterm: **3,557** of 3,972 package code lines.

Under the instructor's method, the 3,000-line requirement is therefore met even if none of the new judgment files counts. At `c74832d` the same rules give exactly the instructor's 2,326.

Patch 23 also applied a stricter heuristic of its own. It is **not** an instructor requirement. It counts only lines inside function bodies and leaves out imports, declarations, wrapped signatures, functions of a single statement and leading argument guards. Measured on the final source with the script Patch 23 used, which is no longer in the repository, it gives 2,142.

The package has 5,286 physical lines in 31 files (960 blank, 354 comment and docstring lines, 3,972 code lines). The tests have 14,827 cloc code lines in 42 files.

### Test readability (Patch 23.1)

Eighteen multi-behavior example tests were split into 55 focused test functions without dropping an assertion (RDB-01). Test bodies no longer reach through `Series._column` or `DataFrame._columns`. They use `column_of`, `assert_separate_buffers`, `assert_frame_consistent` and `frame_snapshot` from the shared helpers. The remaining private accesses check physical storage, the MF1 decoder, optimizer plans or instrumentation (RDB-06).

### Remaining limitations

- As of Patch 23.1, the only full mutation scores were from `ccc3d25`. The Patch 23 fault replay and Patch 23.1 sort run preceded the frozen campaign above.
- The MF1 CPU-time check catches slow decoding but not a decoder that never returns.
- Benchmark timings are single runs on one laptop CPU and vary between runs. Peak memory is traced Python allocation, not resident memory.

## Engine and tests (Stage 1, commit `c74832d`, historical)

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

## Execution (Stage 1, commit `c74832d`, historical)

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
- The local `.hypothesis/examples` database is ignored by Git. At Patch 17, CI database caching was left out. P09 added it (see [Current CI and mutation configuration](#current-ci-and-mutation-configuration)). Committed regressions still replay on fresh runners and after any cache expiry.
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

## Coverage and source audit (Stage 1, commit `c74832d`, historical)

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

## Mutation evidence (Stage 1 sample, then Patch 21 on `ccc3d25`)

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

## Performance observations (Stage 1, historical)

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

See [Remaining limitations](#remaining-limitations) in the final audit. The Stage 1 list of missing CSV support, missing docstrings and an unexecuted mutation population no longer applies: CSV reading and writing, LazyFrame and the public contract docstrings are implemented, and Patch 21 executed the full mutation population.
