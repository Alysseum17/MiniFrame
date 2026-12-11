# MiniFrame final mutation report

This is the definitive mutation testing record for the MiniFrame release candidate. It covers the
final confirmation campaign (P11D): every mutant of the canonical 26-module scope, run against the
final 4,557-test suite. It compares that campaign, mutant by mutant, with the first release
campaign (P11B), whose production code and mutants are identical. The earlier records stay
unchanged. P11B's execution and its triage of all 226 survivors are in the
[release mutation audit](release-mutation-audit.md) and its ledger
[release-mutation-survivors.csv](release-mutation-survivors.csv). The 23-module campaign at
`276fd03` is in the [historical audit](final-mutation-audit.md). The final per-ID outcomes are in
[final-mutation-outcomes.csv](final-mutation-outcomes.csv).

## 1. Executive summary

| Measure | Final value |
| --- | ---: |
| Mutants generated and executed | 6,843 / 6,843 |
| Killed (raw exit 1) | 5,793 |
| Survived (raw exit 0) | 218 |
| Timeout (raw exit −24) | 13 |
| Runner error (raw exit 255) | 819 |
| Strict score, killed / total | **84.66%** |
| Inclusive score, instructor method | **96.81%** |

- **Gaps closed.** The 8 genuine testing gaps found by the P11C survivor investigation are killed
  in the full final campaign.
- **No new survivors.** No mutant newly survives, and no surviving mutant is a known testing gap.
- **Changed outcomes.** Compared with P11B, 6,833 of 6,843 outcomes are unchanged; the 10 that
  changed are the 8 closed gaps and 2 cast mutants that moved from killed to timeout (§14).
- **Classification.** The 218 survivors keep the classifications established in P11C:
  - 63 equivalent;
  - 67 unreachable;
  - 15 outside the documented contract;
  - 14 type-only;
  - 59 mutation-tool limitations.
- **Defects.** The survivor investigation found no production defect. That is not proof that
  MiniFrame has no defects (§16).

## 2. Frozen identities

| Item | P11D final candidate | P11B |
| --- | --- | --- |
| Commit (branch `dev`) | `e4c8fe36e7a36e5f296eecaaac8e47a3246abc34` | `b1e6b655eefc172d3905d0a52a186a959b2499d6` |
| Root tree | `c62febed966dd47bd30b2d666aff9a07b4e0495b` | `aebadb49a25cae30c5981d56986dca8cdc455362` |
| Production tree `miniframe/` | `362802183dbf61bd88f4d65678c8ef1f95cd4d27` | identical |
| Test tree `tests/` | `546076a272a71d4ff46db80947fd081bb5c1c906` | `d55b25b7c7622c7c08bd4cf789edd6af6b0b25f0` |
| Workflow tree `.github/` | `2b50985f92ae2aaf45192780199b21dc4aa6b3fa` | identical |
| `pyproject.toml` sha256 | `54470f20…2d12e7e` | identical |
| `uv.lock` sha256 | `ef0ffb85…e90b` | identical |
| Tracked files | 107 | 105 |
| Default tests | 4,557 | 4,540 |

The two commits differ in exactly 11 tracked paths:

- **Tests (3 files, +49 lines, 17 new cases):** `tests/test_eval.py`, `tests/test_grouped_context.py`
  and `tests/test_lazy_optimizer.py`.
- **Documentation (8 paths):** `README.md`, five existing documents under `docs/`, and the new
  `docs/release-mutation-audit.md` and `docs/release-mutation-survivors.csv`.

No production, configuration, dependency or workflow file differs.

## 3. Toolchain and environment

| Component | Value |
| --- | --- |
| Python | CPython 3.14.10, separate `uv sync --locked --offline` environment per work copy (39 distributions, dist-info hash equal to P11B) |
| Tools | mutmut 3.8.1, pytest 9.2.0, Hypothesis 6.170.17, uv 0.13.12 |
| mutmut runner | `process_isolation = "forkserver"`, `forkserver_warmup = "none"`, default `timeout_multiplier` 15 and `timeout_constant` 1 |
| Hypothesis profile | `mutation`: 30 examples, `derandomize=True` (no example database), no deadline |
| Machine | Intel i5-13500H (4 performance + 8 efficiency cores, 16 threads), 32 GB RAM, CachyOS, Linux 7.3.7 |
| Workers | 12 (`mutmut run --max-children 12`) |

## 4. Methodology and campaign isolation

The campaign root is `~/.local/state/miniframe/mutation/e4c8fe36e7a36e5f296eecaaac8e47a3246abc34/`
(mode 700). The P11B root was never used as a writable target.

**Infrastructure.** The seven scripts were copied byte for byte from P11B, and their sha256 values
match the P11A manifest. They are the launcher `run-campaigns`, `mfcampaign.py`, `status`, `stop`,
`generate_mutants.py`, `full_clean.py` and `replay_worker.py`.

**Copies.** `git archive e4c8fe3` produced five copies: a frozen reference, a preflight copy and one
work copy for each campaign. No P11B statistics, verdicts, checkpoints or completion records were
copied, and each campaign's `mutmut run` collected its own full test statistics at launch.

**Partition.** The partition is P11B's module partition, unchanged:

| Campaign | Modules | Mutants |
| --- | ---: | ---: |
| A | 7 | 1,664 |
| B | 9 | 2,297 |
| C | 10 | 2,882 |

The three ID lists are byte-identical to P11B's. Every module belongs to exactly one campaign, and
`only_mutate` was never narrowed inside a copy.

**Launcher.** The launcher holds a `flock`. For each campaign, in order A, B, C, it:

1. checks the frozen identity (107 files, 39 distributions);
2. checks the inventory against the canonical one;
3. runs a single `mutmut run` on exactly the campaign's assigned IDs;
4. records every outcome in a ledger.

It then aggregates read-only.

**Preflight.** The preflight ran in the preflight copy; no smoke mutant was executed.

| Check | Result |
| --- | --- |
| Ordinary `mutation`-profile run | 4,557 passed in 74.8 s |
| Statistics refresh | 4,557 tests mapped to 447 functions; no mutated function without a test; all 17 new tests mapped |
| Full instrumented clean run (`MUTANT_UNDER_TEST=""`) | 4,557 passed, 0 failed, errored or skipped |

**Execution.** A human launched the campaign in tmux on 2026-12-11. Times are Europe/Kyiv, from the
orchestration log.

| Campaign | Start | End | Duration | `mutmut run` exit |
| --- | --- | --- | ---: | ---: |
| A | 11:36:44 | 12:32:01 | 55 min 17 s | 0 |
| B | 12:32:04 | 13:26:22 | 54 min 18 s | 0 |
| C | 13:26:25 | 14:13:02 | 46 min 37 s | 0 |
| Aggregation | 14:13:03 | 14:28:52 | 15 min 49 s | — |

Mutation execution took 2 h 36 min 18 s, and the launcher ran 2 h 52 min 10 s from 11:36:42 to
its success message at 14:28:52. Each campaign completed in one attempt, with no retries and no
interruptions.

## 5. Inventory and reconciliation

The inventory regenerated at `e4c8fe3` has 6,843 unique IDs from all 26 configured modules. It is
identical to P11B's in IDs, order, per-module counts, mutated module files and diff spans.
`compare-inventory` reported "inventory identical: 6843 IDs" at the start of each campaign.

P11D reconciled the raw mutmut metadata (`campaign-*/work/mutants/**/*.py.meta`) independently of
the exports. All 16 checks passed:

- every copy's metadata keys equal the inventory;
- every assigned ID has a raw exit code, and no unassigned ID has one (13,686 `null` placeholders
  are not counted);
- each campaign ledger equals the raw codes;
- the partition is disjoint, and its union is the inventory;
- the exported per-mutant results equal the raw codes;
- the raw distribution is exactly 1 → 5,793, 0 → 218, −24 → 13, 255 → 819.

Every other category (no tests, skipped, suspicious, type-check filtered, segfault, interrupted,
unknown, unchecked) is 0. The exported archive `~/MiniFrame-release-confirmation-results.tar.gz`
(sha256 `2808b4aa…f488`) is byte-identical to the local `results/` and `manifest.json`.

## 6. Final results

| Campaign | Total | Killed | Survived | Timeout | Exit 255 |
| --- | ---: | ---: | ---: | ---: | ---: |
| A | 1,664 | 1,207 | 33 | 6 | 418 |
| B | 2,297 | 1,978 | 115 | 1 | 203 |
| C | 2,882 | 2,608 | 70 | 6 | 198 |
| **Total** | **6,843** | **5,793** | **218** | **13** | **819** |

| Module | Campaign | Total | Killed | Survived | Timeout | Exit 255 | Change from P11B |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| bitmap.py | C | 205 | 98 | 1 | 0 | 106 | |
| column.py | A | 706 | 331 | 10 | 0 | 365 | |
| dtype.py | A | 19 | 1 | 0 | 0 | 18 | |
| eval.py | B | 461 | 439 | 11 | 1 | 10 | |
| expr.py | B | 502 | 336 | 4 | 0 | 162 | |
| expr_schema.py | C | 265 | 258 | 7 | 0 | 0 | 7 survivors killed |
| frame.py | C | 392 | 314 | 1 | 0 | 77 | |
| series.py | A | 310 | 270 | 4 | 2 | 34 | |
| io/_atomic.py | B | 110 | 106 | 4 | 0 | 0 | |
| io/_path.py | A | 10 | 10 | 0 | 0 | 0 | |
| io/csv_io.py | C | 340 | 326 | 14 | 0 | 0 | |
| io/mf_format.py | C | 548 | 533 | 15 | 0 | 0 | |
| kernels/aggregate.py | B | 374 | 289 | 77 | 0 | 8 | |
| kernels/arithmetic.py | B | 236 | 229 | 7 | 0 | 0 | |
| kernels/cast.py | C | 124 | 118 | 4 | 2 | 0 | 2 kills became timeouts |
| kernels/compare.py | C | 123 | 122 | 1 | 0 | 0 | |
| kernels/logic.py | A | 49 | 49 | 0 | 0 | 0 | |
| lazy/explain.py | B | 184 | 177 | 7 | 0 | 0 | |
| lazy/frame.py | A | 194 | 192 | 1 | 0 | 1 | 1 survivor killed |
| lazy/optimizer.py | C | 501 | 480 | 21 | 0 | 0 | |
| lazy/plan.py | B | 67 | 66 | 1 | 0 | 0 | |
| lazy/schema.py | B | 277 | 273 | 4 | 0 | 0 | |
| ops/groupby.py | B | 86 | 63 | 0 | 0 | 23 | |
| ops/join.py | A | 376 | 354 | 18 | 4 | 0 | |
| ops/sort.py | C | 157 | 151 | 5 | 1 | 0 | |
| ops/window.py | C | 227 | 208 | 1 | 3 | 15 | |

## 7. Scores

| Score | Definition | Value |
| --- | --- | ---: |
| Strict | killed / total | 5,793 / 6,843 = **84.66%** |
| Inclusive (instructor method) | (killed + timeout + exit 255) / total | 6,625 / 6,843 = **96.81%** |

The strict score counts only mutants that mutmut reports as killed by a failing test.

The inclusive score follows the instructor's method and also counts timeouts and exit-255 runner
errors. It is **not** a demonstrated semantic kill rate:

- An exit 255 means mutmut's test run aborted. It is not a failing assertion (§13).
- A timeout means the run exceeded mutmut's time budget. It does not prove nontermination (§14).

mutmut 3.8.1 itself labels exit 255 as `timeout`; this report keeps them apart.

## 8. Historical comparison

Earlier campaigns measured different code and different mutant populations, so only P11B and P11D
can be compared directly. The 25-module rows use exactly the instructor's module list, that is,
the 26 modules without `expr_schema.py`.

| Campaign | Source | Modules | Mutants | Tests | Killed | Survived | Timeout | Exit 255 | Strict | Inclusive |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Student, frozen | `276fd03` | 23 | 5,905 | — | 4,940 | 217 | 748 in total, 736 of them exit 255 | | 83.66% | 96.33% |
| Instructor | graded snapshot | 25 | 6,393 | — | 5,431 | 184 | 9 (SIGXCPU) | 769 | 84.95% | 97.12% |
| P11B | `b1e6b65` | 26 | 6,843 | 4,540 | 5,787 | 226 | 11 | 819 | 84.57% | 96.70% |
| **P11D** | `e4c8fe3` | 26 | 6,843 | 4,557 | 5,793 | 218 | 13 | 819 | **84.66%** | **96.81%** |
| P11B, 25 modules | `b1e6b65` | 25 | 6,578 | 4,540 | 5,536 | 212 | 11 | 819 | 84.16% | 96.78% |
| **P11D, 25 modules** | `e4c8fe3` | 25 | 6,578 | 4,557 | 5,535 | 211 | 13 | 819 | **84.14%** | **96.79%** |

The student campaign used a smaller module scope, so its scores are not comparable with the others.

**P11D against the instructor's campaign.** On the same 25-module list, P11D scores 84.14% strict
and 96.79% inclusive, against the instructor's 84.95% and 97.12%. This is not a controlled
comparison:
- the source changed after grading;
- the mutant populations differ (6,578 against 6,393 mutants);
- the instructor's exit-255 and timeout outcomes were not triaged in the same way.

So P11D is **not** shown to be better than the instructor's campaign, and its slightly lower
scores do not show a regression either.

**P11B against P11D.** These two are directly comparable: same production code, same mutants, same
scope. Only the test suite and run-to-run timing differ (§9).

## 9. P11B-to-P11D transitions

The comparison joins both campaigns' raw ledgers and exports by ID. All 6,843 IDs match, each
mutant has the same campaign and module in both, and all 1,048 common non-killed diffs are
byte-identical apart from the status word.

| P11B outcome | P11D outcome | Count |
| --- | --- | ---: |
| Killed | Killed | 5,785 |
| Survived | Survived | 218 |
| Timeout | Timeout | 11 |
| Exit 255 | Exit 255 | 819 |
| Survived | Killed | 8 |
| Killed | Timeout | 2 |
| any other transition | | 0 |
| **Total** | | **6,843** |

That is 6,833 unchanged and 10 changed. No mutant changed to survived, and no exit-255 outcome
changed. The external review of both exported archives reached the same table.

## 10. The eight closed testing gaps

| Mutant | P11B | P11D |
| --- | --- | --- |
| `miniframe.expr_schema.x__binary_type__mutmut_19` | survived | killed |
| `miniframe.expr_schema.x__binary_type__mutmut_22` | survived | killed |
| `miniframe.expr_schema.x__binary_type__mutmut_71` | survived | killed |
| `miniframe.expr_schema.x__binary_type__mutmut_89` | survived | killed |
| `miniframe.expr_schema.x__binary_type__mutmut_92` | survived | killed |
| `miniframe.expr_schema.x_grouped_operand_types__mutmut_39` | survived | killed |
| `miniframe.expr_schema.x_grouped_operand_types__mutmut_113` | survived | killed |
| `miniframe.lazy.frame.xǁLazyFrameǁcollect__mutmut_1` | survived | killed |

The new tests cover three contracts:

- **Grouped and eager typing agree.** Grouped and eager evaluation must report the same kernel
  diagnostic for known-null operands (`_binary_type` 19, 22, 71, 89, 92; `grouped_operand_types`
  113).
- **Forbidden casts fail early.** A forbidden cast inside a binary operand must raise the
  documented `ComputeError`, with and without rows (`grouped_operand_types` 39).
- **`collect()` optimizes by default** (`LazyFrame.collect` 1).

Each gap is now confirmed closed at three independent levels:

1. **Manual targeted fault activation** (P11C): the new test node IDs fail with the mutant active
   and pass clean, 8 of 8.
2. **Targeted mutmut execution** (P11C): `mutmut run` on exactly these IDs, with the strengthened
   tests, recorded raw exit 1 for all 8.
3. **The full final campaign** (P11D): all 8 recorded raw exit 1 in an unrestricted run against all
   4,557 tests. mutmut's own statistics mapped the new tests to `_binary_type` (8),
   `grouped_operand_types` (12) and `LazyFrame.collect` (1).

## 11. Final survivor classification

The 218 survivors are a subset of P11B's 226, with identical IDs and diffs, so their P11C
classifications are reused. This campaign did not reclassify them.

| Category (P11C ledger letter) | P11B | P11D |
| --- | ---: | ---: |
| A. Genuine testing gap | 8 | **0** (all killed) |
| B. Confirmed production defect | 0 | 0 |
| C. Equivalent under the supported contract | 63 | 63 |
| D. Unreachable under established invariants | 67 | 67 |
| E. Outside the documented contract | 15 | 15 |
| F. Type-only difference | 14 | 14 |
| G. mutmut test-relevance limitation | 59 | 59 |
| H. Unresolved | 0 | 0 |
| **Total** | **226** | **218** |

Each survivor's diff, rationale and evidence is in
[release-mutation-survivors.csv](release-mutation-survivors.csv), which this report leaves
unchanged. [final-mutation-outcomes.csv](final-mutation-outcomes.csv) lists 239 rows, each with
both raw outcomes and its classification:

- the 218 final survivors;
- the 13 final timeouts;
- the 8 closed gaps.

## 12. The import-time relevance limitation

All 59 category-G survivors are in four factories of `kernels/aggregate.py`: `_total_spec` (33),
`_extreme_spec` (11), `_moments` (8) and `_logical` (7). These factories build the reduction
registry when the module is imported.

**They are activated.** With `forkserver_warmup = none`, the worker sets the mutant before pytest
imports MiniFrame. The mutated factory code therefore runs during import. P11C recorded this for
six representatives, and two exit-255 mutants of the same factories fail inside `conftest.py`
imports.

**mutmut selects the wrong test for them.** mutmut attributes trampoline hits to a test at that
test's teardown. Hits made during collection and import are attributed to the first test executed:

- P11B and P11D map each factory only to
  `tests/test_aggregate.py::test_kernels_require_columns[aggregate_sum]`;
- that test passes a non-Column and never reaches a reduction;
- so mutmut runs the mutant against a test that cannot observe it.

**Existing tests detect them.** When the relevant tests are selected deliberately, the existing
semantic tests fail for all 59 (P11C manual activation, clean control 272 passed).

These mutants are therefore neither unactivated nor equivalent. They are a limitation of the tool's
test selection, and their recorded outcome remains "survived" because manual activation is not a
mutmut verdict.

## 13. Exit-255 evidence and its limits

The same 819 IDs have exit 255 in both campaigns: 710 in `column.py`, `expr.py`, `bitmap.py` and
`frame.py`, and the rest spread over seven modules.

In a forkserver worker, any exception escaping `PytestRunner.run_tests` becomes exit 255. That
includes pytest's exit 4, which signals a collection or usage error. P11C replayed 35 of these
mutants in isolated copies, each with a clean control:

| Finding | Count |
| --- | ---: |
| Mutation-induced collection error | 33 |
| Mutation-induced `conftest.py` import error | 2 |
| Test-body failure, tool failure, mutant not activated, clean control failed | 0 |

The other 784 were not replayed individually, in P11C or in P11D. Their module concentration makes
the same mechanism plausible but unverified. The P11D exit-255 outcomes were not replayed again.

Exit 255 therefore counts only toward the inclusive score. It is not described as a kill.

## 14. Timeouts: original findings and two new diagnostics

**The 11 original timeouts.** In P11C each of the 11 P11B timeouts was diffed and run as a bounded
minimal witness under `timeout` and `prlimit`, with a clean control:

- 7 are confirmed nontermination on production paths (`series._infer_column` 20, 21;
  `eval.broadcast_scalar` 27; `ops.sort.argsort` 115; `ops.window.rank` 24, 31, 32);
- 4 are confirmed nontermination in the test-only sort-merge oracle (`ops.join._run_end` 2, 16;
  `sort_merge_join_pairs` 23, 28).

The same 11 IDs time out again in P11D, with identical production code and diffs. **Only these 11
are confirmed nontermination.**

**The two new timeouts.** Two mutants of `kernels.cast.to_float` changed from killed to timeout.

| | `x_to_float__mutmut_9` | `x_to_float__mutmut_10` |
| --- | --- | --- |
| Diff | `_FLOAT.fullmatch(value)` → `_FLOAT.fullmatch(None)` | `if match is None:` → `if match is not None:` |
| Effect | every string input raises `TypeError` | valid decimals are rejected; some invalid strings are accepted or reach `match[1]` on `None` |
| P11B outcome | killed (raw 1) | killed (raw 1) |
| P11D outcome | timeout (raw −24) | timeout (raw −24) |
| Diagnostic replay | 92 mapped tests run in full: 70 failed, 22 passed, 160.0 s | 39 failed, 53 passed, 159.1 s |
| Failing tests under 5 s each | 67 of 70 | 36 of 39 |
| Slowest failure | `test_pp4_typed_trees_match_independent_row_model[fill]`, 93.6 s | the same test, 94.0 s |

**How mutmut times out.** Raw −24 means mutmut terminated the worker with SIGXCPU. mutmut 3.8.1
derives a mutant's budget from the summed clean durations of the tests mapped to the mutated
function, measured in that run's statistics:

- CPU limit = ⌈(estimate + 1) × 15 × 2⌉ s;
- wall limit = half the CPU limit, enforced by a background thread.

The worker runs `pytest -x` and stops at the first failing test.

**Diagnostic replay.** The replay was bounded: one run per mutant plus a clean control, in a
disposable copy of the campaign C work directory, under `timeout 1500` and
`prlimit --cpu=1800 --as=8 GB`. It ran without `-x`, so every test's outcome and duration could be
recorded. The clean control passed all 92 tests (7.1 s of test time).

**What changed between the campaigns.**

| Candidate cause | Evidence | Verdict |
| --- | --- | --- |
| Nontermination | every one of the 92 tests terminated under both mutants; most failures take well under a second | ruled out |
| Test relevance | both campaigns map the identical 92 tests to `to_float` | ruled out |
| Timeout budget | estimate 8.10 s → 8.46 s, so the wall limit rose from 136.5 s to 142.0 s | ruled out: P11D's budget was larger |
| Changed test content | the slow tests' files (`test_expression_properties.py`, `test_stateful_frame.py`) are unchanged between the commits; `derandomize=True` fixes their examples | ruled out |
| Hypothesis failure discovery and shrinking | the three slow failures (94 s, 33 s, 26 s) are Hypothesis tests that pass in under 1 s clean; `[fill]` reports 4 distinct failures to shrink | contributing; demonstrated |
| Test order | mutmut passes each mutant's tests as `list(set)`, and the launcher does not pin `PYTHONHASHSEED`. The order is therefore random for each run, shared by all mutants of one function within a run, and not logged | contributing; plausible, not demonstrable |
| Resource contention | 12 concurrent workers on 16 threads of a hybrid CPU, against 2 processes in the replay | contributing; plausible, not measured |

**Reading the evidence.** With `-x`, the time to a kill is the time of the passing tests run before
the first failure plus that failure's duration. At replay speed no order can exceed the budget:
- the worst case is about 97 s;
- a simulation of 100,000 random orders gives a median kill time near 0 s and no order over 136.5 s
  or 142 s.

A P11D timeout therefore needs two things at once:

1. **An unlucky order.** The `[fill]` property must run before every other failing test. The chance
   is 1 in 70 for mutant 9, and because mutant 10's failing tests are a subset of mutant 9's and
   the order is shared, the same order also gives it to mutant 10.
2. **A slowdown.** The campaign must run that shrink at least about 1.5× slower than the replay
   did.

This explains both changes with a single random event, but it is not proven.

**Remaining uncertainty.**

- **Order not recorded.** The order P11D actually used cannot be recovered.
- **Slowdown not measured.** The slowdown under campaign load was not measured.
- **Sibling mutants not replayed.** Sibling mutants 8 and 11 were killed in the same run and so
  shared that order. They were outside the authorized diagnostic scope and were not replayed, so
  it is unknown how `[fill]` behaves under them.

**Conclusion.** Both mutants are detectable: the existing suite fails on them in dozens of fast
tests. They are not nontermination. Their frozen P11D outcome stays "timeout"; it counts toward the
inclusive score and not toward the strict score.

## 15. Reproducibility and evidence preservation

**Commands.** These are the exact commands used, all in the campaign root. Any rerun needs human
authorization (see the [mutation runbook](mutation-runbook.md)).

```sh
cd ~/.local/state/miniframe/mutation/e4c8fe36e7a36e5f296eecaaac8e47a3246abc34
bash scripts/run-campaigns --workers 12   # A -> B -> C, then aggregation; resumable
bash scripts/status                       # read-only progress
tar -czf ~/MiniFrame-release-confirmation-results.tar.gz results manifest.json
```

The P11D analysis workspace is `~/.local/state/miniframe/p11d-report/e4c8fe36e7a36e5f296eecaaac8e47a3246abc34/`:

| File | Purpose | sha256 |
| --- | --- | --- |
| `scripts/transitions.py`, `evidence/transitions.log` | per-ID comparison | log `15206dd2…3e2d` |
| `evidence/p11b-to-p11d-nonkilled-and-changed.csv` | 1,058 non-killed or changed IDs | `b1daa52b…67fe` |
| `scripts/reconcile_meta.py`, `evidence/p11d-meta-reconciliation.json` | 16 raw-metadata checks | `839da46a…b3f7` |
| `scripts/diag_run.sh`, `scripts/diag_analyse.py`, `diag/out/` | §14 replay and JUnit records | m9 `a2242136…eb`, m10 `16f0c7f5…0e`, clean `e9b729e8…3b` |
| `evidence/to_float-timeout-diagnosis.json` | §14 analysis | `322a2a62…70f7` |
| `scripts/build_outcomes_csv.py` | generates `final-mutation-outcomes.csv` | |
| `evidence/N-sha256-before.txt`, `N-sha256-after.txt` | 37,752 files of the P11D root, identical | `7f7bbbf0…dbb1` |

| Integrity check | Result |
| --- | --- |
| P11D campaign root | unchanged by this report: hash lists before and after the diagnostics are identical |
| P11B root | its 37,359-file hash list equals the P11C end-of-phase list |
| P11C workspace | unchanged |
| Historical `276fd03` root and `~/miniframe-p10-audit/` | no file newer than the P11B launch |
| Archives | `~/MiniFrame-final-mutation-results.tar.gz` (P11B) and `~/MiniFrame-release-confirmation-results.tar.gz` (P11D) are kept |
| Leftover processes | none from the diagnostics |

The 702 MB disposable copy `diag/work-C` can be deleted after review.

## 16. Conclusions and release limitations

**Conclusions.** The final suite of 4,557 tests kills 5,793 of 6,843 mutants (84.66% strict;
96.81% by the instructor's inclusive method).

- **Gaps.** All eight testing gaps identified by the survivor investigation are closed and confirmed
  by a complete, unrestricted campaign.
- **Survivors.** No surviving mutant is a known testing gap, and no production defect was found
  among the survivors. Every remaining survivor has a recorded reason: equivalence,
  unreachability, a noncontractual or type-only difference, or the documented mutmut relevance
  limitation.
- **Changed outcomes.** Only 10 outcomes changed, and both kinds of change are explained above.

**Limitations.**

- **Absence of defects is not proven.** A mutation score, a survivor classification and zero
  remaining gaps do not prove the absence of defects. They show only that this mutant population
  is detected or accounted for.
- **Exit 255.** 784 of the 819 exit-255 outcomes are individually unverified. The inclusive score
  is not a semantic kill rate.
- **The two new timeouts.** Their exact cause is not established (§14). mutmut does not log the
  test order or pin the hash seed, so timeouts of slow-to-shrink property tests are
  order-dependent from run to run.
- **Category G.** The 59 category-G mutants depend on mutmut's attribution of import-time hits. A
  tool or configuration change could alter their raw outcome without any change to MiniFrame.
- **Comparisons with earlier campaigns.** Only P11B can be compared with P11D. Comparisons with
  earlier campaigns cover different code and mutants.
- **Platform.** Linux with CPython 3.14 only.

**Outstanding release obligations.** These are for the human release owner and are not part of the
mutation evidence:

- **EF-072, EF-073 (PARTIAL).** No GitHub Actions run of the current workflow exists, because local
  `dev` (`e4c8fe3` plus this documentation) has not been pushed. Remote `dev` is still `6ea04c1`.
- **EF-093 (open).** Open until the final candidate is reviewed, committed, pushed and merged to
  `main`, and CI passes on the submitted `main` commit.

The checklist in the [release mutation audit](release-mutation-audit.md#9-human-release-checklist)
still applies. No further mutation campaign is planned.
