# P10 independent adversarial audit

This document records the P10 audit of the MiniFrame release candidate: historical fault replay, fresh independent faults, randomized and differential campaigns, triage, and the resulting stabilization. Raw evidence (logs, JUnit XML, exact diffs, harness, scripts) is outside the repository in `~/miniframe-p10-audit/`. The [manifest](#evidence-manifest) lists it. No mutation tool was run.

## 1. Candidate identities

| | Identity |
| --- | --- |
| Starting candidate | `dev` at `0a8e570189806728d1c36383b7cacc80f8234ec7`, tree `86554430483f8f54acb998f170847e63754e68e5`, clean working tree |
| Replay snapshot | `git archive HEAD` of that commit (`pristine-0a8e570/`), production hash list `b8d9cbb6…db0`, test hash list `92ca21da…a692` |
| Final candidate | Starting commit plus three test changes and documentation. Production code (`miniframe/`), `pyproject.toml` and `uv.lock` are byte-identical to HEAD. |
| Environment | uv 0.13.12, CPython 3.14.10, pytest 9.2.0, Hypothesis 6.170.17, Polars 2.1.0, DuckDB 2.0.0, Linux 7.3.7 (16 CPUs), cloc 2.10. `uv.lock` sha256 `ef0ffb85…e90b` unchanged. |

Test changes in the final candidate:

- `tests/test_instruction_growth.py::test_contextual_group_instruction_growth[agg|over]` closes the gap shown by fresh fault P10-F15 (§7).
- `tests/conftest.py::unicode_ready`, a session fixture, builds Hypothesis's cached Unicode tables before any health check times a text draw (§9, counterexample C3).
- `tests/benchmarks/test_construction_growth.py::test_column_construction_runtime_growth[boolean|string]` is an opt-in wall-clock gate for native buffer growth in column construction. It closes the gap shown by P10-F25 and P10-F26 (§6.1) and, like the other benchmarks, is excluded from the default run.

Because only tests changed, every historical and fresh detection below was measured on the unchanged starting suite. Post-strengthening detections are reported separately (§14).

## 2. Independent hypotheses

Before reading any test, `00-independent-hypotheses.md` recorded 42 hypotheses from the design document, the MF1 format document and the production source. Each lists the obligation, the candidate fault, the trigger and an independently derived expected result. They fall into six groups:

- A01–A05: storage and bitmaps.
- B01–B10: exact numerics and reductions.
- C01–C09: grouping, windows and joins.
- D01–D06: optimizer.
- E01–E10: CSV, MF1 and atomic writes.
- F01–F02: native-cost faults.

Static review of the production modules found no confirmed defect.

An addendum, written after reading the historical catalogs and before reading the tests, removed 16 hypotheses that duplicate known faults:

| Hypothesis | Duplicate of |
| --- | --- |
| B01 | S49 |
| B05 | S10 / P08 F3 |
| B06 | MUT-03 |
| B07 | P08 F1 |
| B10 | MUT-04 |
| C02 | S38 |
| C03 | S41 |
| C04 | S13 |
| C05 | P05 F1 |
| D02 | S29 / D12 |
| D06 | S34 |
| E02 | S22 |
| E03 | P07 F7 |
| E06 | S01 |
| E08 | S27 |
| E10 | ≈ S24 |

Three hypotheses were kept and labelled as related but on different code paths:

- B04 shares the exact-sum contract with S39.
- C01 shares the `min_periods` contract with S14.
- C09 is the cost class of the P04 `reduce_groups` slowdown, but on the contextual path.

The 26 remaining hypotheses became fresh faults F01–F26. F27–F30 were added while writing the catalog, from docstrings and the design. By then only these test files had been opened:

- the harness setup files;
- the S01 smoke output;
- `tests/instruction_monitor.py` and `tests/test_instruction_growth.py`, read for the F15 probe.

None of F27–F30 targets those areas. Only F01–F26 are therefore pre-test faults; F27–F30 were designed after this limited test exposure. A draft F29 (rolling expiry off by one) was discarded as a variant of design fault D09.

## 3. Methodology

**Faulty code.** It exists only in disposable copies of the snapshot under the session scratch directory. The working tree never contained a fault.

**Isolation.**

- Each run uses a fresh copy, `PYTHONPATH=<copy>`, `PYTHONDONTWRITEBYTECODE=1` and `-p no:cacheprovider`.
- A guard plugin, `harness/p10_guard.py`, records `miniframe.__file__` and aborts with exit 99 unless the import resolves inside the copy.
- Copies have no `.hypothesis` directory, so every run uses an isolated, empty example database. The user's database was never read, cleared or written.

**Faults.**

- Exact historical diffs are applied with `git apply`.
- An adaptation is a list of exact substring edits, each of which must match exactly once.
- `harness/dryrun.py` compiled all 110 historical and 30 fresh faults before any run, with 0 failures.

**Commands and outcomes.**

- *Targeted:* `python -m pytest -q -p no:cacheprovider -p p10_guard -rfE --junitxml=… <selection>` with `HYPOTHESIS_PROFILE=mutation`, the deterministic 30-example profile. No mutation tool is involved.
- *Full-suite:* the same command on `tests`.
- A clean control on an unmodified copy runs once per selection and is cached by snapshot hash. A fault is DETECTED only if its clean control exits 0 and the faulted run exits 1 with test failures.
- The first failure messages of every detection were inspected. A detection whose failures are only `NameError`, `AttributeError`, `ImportError` or syntax errors is treated as an invalid injection.

**Activation.** Every fresh fault carries a probe that runs on both the clean and the faulted copy. A fault counts as activated when the two outputs differ.

## 4. Historical instructor replay (EF-084)

**Provenance.** The original midterm diffs for IDs 1–18 were extracted unchanged from the midterm report. The instructor's rewritten final versions of IDs 1–18 are **unavailable**: the final report supplies diffs only for 19–68 (Appendix C). Extracted files and report hashes are recorded in the evidence directory.

`git apply --check` against the snapshot gives:

| IDs | Exact apply | Adapted | Unavailable as exact final diff |
| --- | ---: | ---: | ---: |
| 1–18 (midterm diffs) | 2 (S01, S15) | 16 | 18 (final rewrites) |
| 19–68 (Appendix C) | 32 | 18 | 0 |

Adaptations preserve the original semantic or cost violation on the renamed or refactored code (P07 names, P08 typed reductions). Multi-path faults keep every path:

- S02 and S45 change both the hash join and the sort-merge oracle.
- S14 changes both rolling paths.
- S01 is applied exactly to both the reader and the writer.

Each adaptation's note is in `harness/catalog_historical.py`, and its applied diff is in the run directory.

| Catalog (distinct faults) | Provenance | Targeted | Full suite |
| --- | --- | --- | --- |
| Instructor 1–18 | 2 exact midterm diffs (S01, S15), 16 adapted midterm diffs; final rewrites unavailable | 18 detected | 18 detected |
| Instructor 19–68 | 32 exact Appendix C diffs, 18 adapted | 49 detected, 1 survived (S53, exact) | 49 detected, 1 survived (S53) |
| **IDs 1–68 total** | 34 exact, 34 adapted, 0 inapplicable, 0 not run | **67 detected, 1 survived** | **67 detected, 1 survived** |

S53 is detected by its explicit opt-in timing gate (below). No ID is equivalent, inapplicable, unavailable for replay, or timed out. The only invalid injection was S39 rev1, an error on the auditor's side that was repaired; it is not counted. Targeted selections used the documented test files of each area. The full-suite run used `tests` for every fault.

Two injection corrections are recorded and not hidden:

- **S39 rev1 was an invalid injection.** Its edit used `Float64` in `ops/groupby.py` without importing it, and 28 of its 30 targeted failures were `NameError`. Rev2 adds the import. Rev2 is detected for a semantic reason: the naive grouped float sum loses `1.0` next to an infinity, giving `[inf, 0.0]` instead of `[inf, 1.0]`. The rev1 result is not counted.
- **S58's first targeted selection** contained only the lazy test files and survived. The P03 catching file `tests/test_operator_contract.py` was added (rev2), and 106 `test_comparison_contract` cases then fail with `DID NOT RAISE SchemaError`. The full-suite run detects S58 independently of that selection.

### The six previously missed sabotages

| ID | Current-candidate verification |
| --- | --- |
| S53 | See [S53 timing](#s53-timing). It survives the default suite, because the timing test is opt-in and excluded by `addopts`. |
| S54 | `test_complexity.py::test_unique_normalized_key_growth[indices,frame,subset,series]` and `test_composite_unique_normalization_growth`: normalized-key comparisons are quadratic, (1000, 250,000) → (2000, 1,000,000). |
| S58 | Clean: plain and optimized `select('a')` over an unused `col('s') < 1` both raise `SchemaError: cannot compare String with Int64`. Faulted: plain raises it, but optimized returns `[(1,), (2,)]` because the unused comparison is pruned as total. A filter-only query is unaffected: `SchemaError` in both modes, since a filter cannot move above a failing projection. |
| S59 | `test_hash_join_instruction_growth[pairs]` 3.860×, `[frame]` 3.443× (bound 2.6). |
| S60 | `test_rolling_instruction_growth[sum-int]` 3.946×, `[mean-float]` 3.940×. |
| S61 | `test_group_instruction_growth[partition]` 3.174×, `[aggregation]` 2.914×. |

S54, S59, S60 and S61 are pure cost faults. Over 300 random frames (seed 54596061) the clean copy and each faulted copy produce byte-identical outputs for `unique`, `unique(subset)`, four join modes, rolling sum and mean, grouped sum and count, and `over` (SHA-256 `2f0c089e27ad7378`). Only the counters detect them.

### S53 timing

The opt-in gate is `tests/benchmarks/test_csv_growth.py::test_read_csv_runtime_growth`. It reads 40,000- and 160,000-row files, takes the best of three alternating samples after warming the file cache, validates every row outside the timed interval, and requires a ratio below 8.

- **Clean candidate.** The exact command `env HYPOTHESIS_PROFILE=dev uv run --locked pytest -q -s -o addopts=--import-mode=importlib …`, with `-p no:cacheprovider` added, was run in the repository on an otherwise idle machine (load average 0.95). The S53 copy was run alone afterwards with the same interpreter, flags and guard plugin.

| Copy | 40,000 rows (s) | 160,000 rows (s) | Best-of-three ratio | Result |
| --- | --- | --- | ---: | --- |
| Clean, repository | 0.193, 0.188, 0.210 | 0.751, 0.767, 0.775 | 4.000 | passed |
| Clean, copy | 0.200, 0.189, 0.199 | 0.759, 0.761, 0.763 | 4.018 | passed |
| S53 (exact diff) | 2.430, 2.381, 2.380 | 62.774, 39.307, 39.579 | **16.513** | failed, `CSV read growth 16.513 >= 8` |

S53 is therefore DETECTED by the explicit timing gate and SURVIVES the default suite, which excludes `tests/benchmarks`. Instruction counters do not see its native list concatenation.

## 5. Historical local catalogs

These catalogs come from `docs/injected-bugs.md`:

- 18 instructor faults (IDs 1–18, counted once above).
- 12 design faults D01–D12. D03 is not replayed separately, because on the current comparator it is the same edit as S47.
- 13 mutation-gap variants: MUT-01 (seven variants), MUT-02/03/04/08/09/10.
- 18 Patch 21 survivor-derived faults.

The design, gap and survivor faults are reconstructed semantic faults; the catalog lists no exact diffs for them. Their results are in the ledger below, rows D, G and MS. The 40 saved-mutant detections of the frozen mutation campaign remain historical evidence and were not re-executed.

### Per-fault ledger

`DET (n fail)` means DETECTED with n failing tests. Every clean control passed. Per-fault commands, controls, diffs and logs are in `runs/hist-{targeted,full}-k/`.

| ID | Provenance | Targeted | Full suite | First meaningful failure | Note |
| --- | --- | --- | --- | --- | --- |
| S01 | midterm diff, exact | DET (93 fail) | DET (93 fail) | `test_golden_file_reads_as_nullable_boolean`: miniframe.errors.CorruptedFileError: Header CRC mismatch |  |
| S02 | midterm diff, adapted | DET (20 fail) | DET (22 fail) | `test_nan_cartesian_product_and_signed_zero_coalescing`: AssertionError: assert 9 == 14 |  |
| S03 | midterm diff, adapted | DET (38 fail) | DET (57 fail) | `test_empty_and_all_null[1-DType.Int64]`: assert (0, 1, 0, None, None) == (0, 1, 1, None, None) |  |
| S04 | midterm diff, adapted | DET (5 fail) | DET (9 fail) | `test_unique_treats_nans_and_zero_signs_as_one_key`: assert [3, 5, 2, 4, 6] == [0, 1, 2, 4, 6] |  |
| S05 | midterm diff, adapted | DET (2 fail) | DETECTED (with errors) | `test_vstack_preserves_order_values_and_schema`: miniframe.errors.InvariantViolation: incorrect bitmap byte count |  |
| S06 | midterm diff, adapted | DET (3 fail) | DET (5 fail) | `test_join_rejects_key_dtype_mismatch[separate-keys]`: Failed: DID NOT RAISE SchemaError |  |
| S07 | midterm diff, adapted | DET (4 fail) | DET (4 fail) | `test_checksum_valid_storage_corruption[production-5-0-buffer`: Failed: DID NOT RAISE CorruptedFileError |  |
| S08 | midterm diff, adapted | DET (6 fail) | DET (7 fail) | `test_int64_sum_checks_only_the_final_total[92233720368547758`: Failed: DID NOT RAISE ComputeError |  |
| S09 | midterm diff, adapted | DET (31 fail) | DET (56 fail) | `test_trailing_frames[1-None-values2]`: assert [(1, 1.0), (N....0), (7, 1.0)] == [(1, 1.0), (N....0), (8, 1.0)] |  |
| S10 | midterm diff, adapted | DET (3 fail) | DET (12 fail) | `test_float_extremes[values1]`: AssertionError: assert [('NaN',), ('...('NaN',), ...] == [('NaN',), ('...('NaN',), ...] |  |
| S11 | midterm diff, adapted | DET (16 fail) | DET (16 fail) | `test_precision_and_nonfinite_values`: assert [nan, inf, None] == [0.0, inf, None] |  |
| S12 | midterm diff, adapted | DET (10 fail) | DET (17 fail) | `test_all_reductions_and_schema`: AssertionError: assert [('c', 8, 4.0...4, 4, 1, ...)] == [('c', 8, 4.0...4, 4, 1, ...)] |  |
| S13 | midterm diff, adapted | DET (20 fail) | DET (62 fail) | `test_stable_indices_and_null_placement[True-False-expected1]`: assert [0, 2, 4, 3, 1, 5] == [1, 5, 0, 2, 4, 3] |  |
| S14 | midterm diff, adapted | DET (19 fail) | DET (64 fail) | `test_trailing_frames[1-None-values1]`: assert [(0, 1.0), (0....0), (0, 1.0)] == [(None, 1.0),..., (None, 1.0)] |  |
| S15 | midterm diff, exact | DET (1 fail) | DET (3 fail) | `test_hash_join_key_comparison_growth`: AssertionError: [(1504, 503496), (3004, 2006996)] |  |
| S16 | midterm diff, adapted | DET (1 fail) | DET (2 fail) | `test_sort_rejects_invalid_keys_or_flags[unordered-key-set]`: Failed: DID NOT RAISE TypeError |  |
| S17 | midterm diff, adapted | DET (23 fail) | DET (24 fail) | `test_unique_rejects_invalid_subset[missing-subset]`: KeyError: 'missing' |  |
| S18 | midterm diff, adapted | DET (2 fail) | DET (18 fail) | `test_partitioned_window_validates_schema_even_without_groups`: miniframe.errors.InvariantViolation: expected Float64 dtype |  |
| S19 | final App. C diff, exact | DET (3 fail) | DET (3 fail) | `test_parser_matches_standard_csv_module`: ExceptionGroup: Hypothesis found 2 distinct failures. (2 sub-exceptions) |  |
| S20 | final App. C diff, exact | DET (6 fail) | DET (6 fail) | `test_exact_bytes_order_and_line_endings[\r]`: AssertionError: assert b'z,a,b\r2,x,...False\r-1,,\r' == b'z,a,b\r2,x,...false\r-1,,\r' |  |
| S21 | final App. C diff, exact | DET (1 fail) | DET (1 fail) | `test_inference_uses_late_values`: miniframe.errors.ComputeError: CSV column 'a', record 502: cannot convert to Int64: expect |  |
| S22 | final App. C diff, exact | DET (15 fail) | DET (16 fail) | `test_null_recognition_respects_quotes_and_exact_markers`: AssertionError: assert [('', ''), (N... (' na', 'x')] == [('', ''), (N... (' na', 'x')] |  |
| S23 | final App. C diff, exact | DET (40 fail) | DET (41 fail) | `test_state_machine[blank-record]`: AssertionError: assert [[('a', False)]] == [[('a', False...[('', False)]] |  |
| S24 | final App. C diff, exact | DET (5 fail) | DET (5 fail) | `test_encoding_failure_leaves_destination_unchanged[header-ne`: AssertionError: assert [PosixPath('/...ab70d6a.tmp')] == [] |  |
| S25 | final App. C diff, exact | DET (5 fail) | DET (5 fail) | `test_replacing_a_symbolic_link_creates_an_ordinary_file`: AssertionError: assert '0o600' == '0o644' |  |
| S27 | final App. C diff, exact | DET (2 fail) | DET (2 fail) | `test_dictionary_budget_spans_columns`: Failed: DID NOT RAISE CorruptedFileError |  |
| S28 | final App. C diff, exact | DET (1 fail) | DET (1 fail) | `test_decoder_leaves_successful_stream_open`: ValueError: I/O operation on closed file. |  |
| S29 | final App. C diff, exact | DET (8 fail) | DET (8 fail) | `test_predicates_stay_above_barriers[left-payload]`: assert False |  |
| S30 | final App. C diff, exact | DET (2 fail) | DET (2 fail) | `test_predicates_stay_above_barriers[replaced]`: assert False |  |
| S31 | final App. C diff, exact | DET (33 fail) | DET (34 fail) | `test_predicates_stay_above_barriers[join-arithmetic]`: assert False |  |
| S32 | final App. C diff, exact | DET (26 fail) | DET (212 fail) | `test_unused_columns_are_dropped_early[select-keeps-variable-`: assert ["SELECT ['a'...ring] rows=6'] == ["SELECT ['a'...ring] rows=6'] |  |
| S33 | final App. C diff, exact | DET (4 fail) | DET (4 fail) | `test_join_keeps_separate_keys_and_text_outputs`: assert "SELECT ['a']...tring] rows=4" == "SELECT ['a']...tring] rows=4" |  |
| S34 | final App. C diff, exact | DET (1 fail) | DET (1 fail) | `test_deep_plans_are_optimized_without_extra_recursion`: RecursionError: maximum recursion depth exceeded |  |
| S35 | final App. C diff, exact | DET (2 fail) | DET (2 fail) | `test_failed_left_input_precedes_invalid_right_branch_metadat`: miniframe.errors.SchemaError: column name must be a string |  |
| S37 | final App. C diff, exact | DET (5 fail) | DET (6 fail) | `test_composite_keys_and_representatives`: assert 1.0 == -1 |  |
| S38 | final App. C diff, exact | DET (5 fail) | DET (10 fail) | `test_float_extremes[values1]`: AssertionError: assert [('NaN',), (1...nf, 1.0), ...] == [('NaN',), (1...nf, 1.0), ...] |  |
| S40 | final App. C diff, exact | DET (9 fail) | DET (10 fail) | `test_float64_extremes`: assert False |  |
| S42 | final App. C diff, exact | DET (15 fail) | DET (31 fail) | `test_trailing_frames[3-0-values1]`: assert [(None, 1.0),..., (None, 1.0)] == [(0, 1.0), (0....0), (0, 1.0)] |  |
| S47 | final App. C diff, exact | DET (25 fail) | DET (69 fail) | `test_stable_indices_and_null_placement[False-False-expected0`: assert [5, 1, 3, 4, 2, 0] == [1, 5, 3, 0, 2, 4] |  |
| S48 | final App. C diff, exact | DET (7 fail) | DET (9 fail) | `test_ieee_values_and_ties[False-expected0]`: assert [1, 5, 6, 2, 4, 0, ...] == [1, 6, 5, 2, 4, 7, ...] |  |
| S49 | final App. C diff, exact | DET (12 fail) | DET (26 fail) | `test_numeric_precision_and_ieee[eq-eq]`: assert [True, True, ...e, False, ...] == [False, True,...e, False, ...] |  |
| S52 | final App. C diff, exact | DET (2 fail) | DET (5 fail) | `test_unique_treats_nans_and_zero_signs_as_one_key`: assert [0, 1, 2, 3, 4, 5, ...] == [0] |  |
| S53 | final App. C diff, exact | SURV | SURV |  |  |
| S55 | final App. C diff, exact | DET (1 fail) | DET (3 fail) | `test_hash_join_key_comparison_growth`: AssertionError: [(1504, 375753), (3004, 1501503)] |  |
| S56 | final App. C diff, exact | DET (22 fail) | DET (22 fail) | `test_constructors_reject_scalar_and_unordered_values[explici`: Failed: DID NOT RAISE TypeError |  |
| S57 | final App. C diff, exact | DET (33 fail) | DET (39 fail) | `test_null_scalar_and_validation[eq]`: Failed: DID NOT RAISE SchemaError |  |
| S59 | final App. C diff, exact | DET (2 fail) | DET (2 fail) | `test_hash_join_instruction_growth[pairs]`: AssertionError: hash join pairs: instructions 7527427 -> 29055427, growth 3.860 >= 2.6 |  |
| S62 | final App. C diff, exact | DET (1 fail) | DET (5 fail) | `test_partition_properties`: assert 1.0 == -1.0 |  |
| S64 | final App. C diff, exact | DET (80 fail) | DET (87 fail) | `test_invalid_get_and_take_indices[dense-DType.Int64-0--1--1-`: AssertionError:  |  |
| S66 | final App. C diff, exact | DET (4 fail) | DET (9 fail) | `test_sort_rejects_invalid_keys_or_flags[unordered-key-set]`: Failed: DID NOT RAISE TypeError |  |
| S26 | final App. C diff, adapted (apply fails) | DET (1 fail) | DET (1 fail) | `test_replacement_is_private_until_its_permissions_are_set`: AssertionError: assert [('0o644', '0o604')] == [('0o600', '0o604')] |  |
| S36 | final App. C diff, adapted (apply fails) | DET (2 fail) | DET (2 fail) | `test_evaluation_contexts_agree[row-local]`: AssertionError: assert [(<class 'int...ss 'int'>, 0)] == [(<class 'int...ss 'int'>, 0)] |  |
| S39 | final App. C diff, adapted (apply fails) | DET (2 fail) | DET (2 fail) | `test_precision_and_nonfinite_values`: assert [inf, 0.0] == [inf, 1.0] | rev2: adds Float64 import (rev1 INVALID: NameError) |
| S41 | final App. C diff, adapted (apply fails) | DET (10 fail) | DET (10 fail) | `test_tie_blocks[DType.Float64-values0-False-average]`: assert [(5.0, 1.0), ....0, 1.0), ...] == [(5.5, 1.0), ....0, 1.0), ...] |  |
| S43 | final App. C diff, adapted (apply fails) | DET (12 fail) | DET (12 fail) | `test_constructors_reject_scalar_and_unordered_values[inferre`: miniframe.errors.SchemaError: empty or all-null Series requires an explicit dtype |  |
| S44 | final App. C diff, adapted (apply fails) | DET (5 fail) | DET (5 fail) | `test_three_way_equivalence`: assert [(2, 0)] == [] |  |
| S45 | final App. C diff, adapted (apply fails) | DET (20 fail) | DET (22 fail) | `test_nan_cartesian_product_and_signed_zero_coalescing`: AssertionError: assert 9 == 14 |  |
| S46 | final App. C diff, adapted (apply fails) | DET (10 fail) | DET (43 fail) | `test_nan_is_the_largest_float_whatever_the_row_order[forward`: assert 6 == 5 |  |
| S50 | final App. C diff, adapted (apply fails) | DET (15 fail) | DET (22 fail) | `test_group_sum_checks_only_the_final_total[92233720368547758`: miniframe.errors.ComputeError: Int64 overflow |  |
| S51 | final App. C diff, adapted (apply fails) | DET (1 fail) | DET (1 fail) | `test_vstack_requires_identical_ordered_schema[different-colu`: Failed: DID NOT RAISE SchemaError |  |
| S54 | final App. C diff, adapted (apply fails) | DET (5 fail) | DET (5 fail) | `test_unique_normalized_key_growth[indices]`: AssertionError: unique indices: normalized-key equality comparisons exceed the per-row bou |  |
| S58 | final App. C diff, adapted (apply fails) | DET (106 fail) | DET (106 fail) | `test_comparison_contract[eq-Int64-Boolean]`: Failed: DID NOT RAISE SchemaError | rev2: selection + test_operator_contract.py (rev1 LAZY-only survived) |
| S60 | final App. C diff, adapted (apply fails) | DET (2 fail) | DET (2 fail) | `test_rolling_instruction_growth[sum-int]`: AssertionError: rolling sum: instructions 14553168 -> 57423522, growth 3.946 >= 2.6 |  |
| S61 | final App. C diff, adapted (apply fails) | DET (2 fail) | DET (2 fail) | `test_group_instruction_growth[partition]`: AssertionError: partition: instructions 1133591 -> 3598141, growth 3.174 >= 2.6 |  |
| S63 | final App. C diff, adapted (apply fails) | DET (1 fail) | DET (4 fail) | `test_inferred_dtype_matches_successful_projection[divide]`: AssertionError: assert <DType.Int64: 'Int64'> is <DType.Float64: 'Float64'> |  |
| S65 | final App. C diff, adapted (apply fails) | DET (99 fail) | DET (139 fail) | `test_context_errors_and_types`: miniframe.errors.InvariantViolation: expected Float64 dtype |  |
| S67 | final App. C diff, adapted (apply fails) | DET (4 fail) | DET (7 fail) | `test_vstack_requires_identical_ordered_schema[different-colu`: Failed: DID NOT RAISE SchemaError |  |
| S68 | final App. C diff, adapted (apply fails) | DET (59 fail) | DET (59 fail) | `test_h5_constructors_reject_unordered_or_text_values[DataFra`: Failed: DID NOT RAISE TypeError |  |
| D01 | design catalog, reconstructed | DET (3 fail) | DETECTED (with errors) | `test_lsb_first_layout_across_byte_boundaries`: AssertionError: assert b'\x85\x80\x00' == b'\x85\x81\x01' |  |
| D02 | design catalog, reconstructed | DET (13 fail) | DET (26 fail) | `test_binary_truth_tables[None-False-False-None]`: assert 1 == 0 |  |
| D04 | design catalog, reconstructed | DET (16 fail) | DET (30 fail) | `test_stable_indices_and_null_placement[True-False-expected1]`: assert [5, 1, 4, 2, 0, 3] == [1, 5, 0, 2, 4, 3] |  |
| D05 | design catalog, reconstructed | DET (14 fail) | DET (28 fail) | `test_exact_order_and_schema[inner-expected0]`: assert [(0, 0), (0, ...1, 1), (2, 2)] == [(0, 0), (0, ...1, 0), (1, 1)] |  |
| D06 | design catalog, reconstructed | DET (5 fail) | DET (8 fail) | `test_exact_order_and_schema[left-expected1]`: assert [(2, None), (3, None)] == [(0, 0), (0, ...e), (3, None)] |  |
| D07 | design catalog, reconstructed | DET (7 fail) | DET (55 fail) | `test_all_reductions_and_schema`: AssertionError: assert [('c', 8, 4.0...None, 1, ...)] == [('c', 8, 4.0...4, 4, 1, ...)] |  |
| D08 | design catalog, reconstructed | DET (11 fail) | DET (62 fail) | `test_welford_against_exact_rational_oracle[adjacent-max]`: assert False |  |
| D09 | design catalog, reconstructed | DET (21 fail) | DET (42 fail) | `test_trailing_frames[1-None-values2]`: assert [(1, 1.0), (N....0), (1, 1.0)] == [(1, 1.0), (N....0), (4, 1.0)] |  |
| D10 | design catalog, reconstructed | DET (7 fail) | DET (7 fail) | `test_header_structure[19-\x12\x00\x00\x00\x00\x00\x00\x00-Co`: Failed: DID NOT RAISE CorruptedFileError |  |
| D11 | design catalog, reconstructed | DET (9 fail) | DET (9 fail) | `test_every_prefix_and_byte_replacement`: Failed: DID NOT RAISE CorruptedFileError |  |
| D12 | design catalog, reconstructed | DET (8 fail) | DET (8 fail) | `test_predicates_stay_above_barriers[left-payload]`: assert False |  |
| G01-alias | gap catalog MUT-01, reconstructed | DET (6 fail) | DET (6 fail) | `test_aggregates_see_only_their_group[inner-aliases]`: assert [-1, -12] == [-1, -10] |  |
| G01-unary | gap catalog MUT-01, reconstructed | DET (7 fail) | DET (8 fail) | `test_aggregates_see_only_their_group[inner-aliases]`: assert [-1, -12] == [-1, -10] |  |
| G01-cast | gap catalog MUT-01, reconstructed | DET (4 fail) | DET (4 fail) | `test_aggregates_see_only_their_group[comparison-under-cast]`: assert [0, 2] == [1, 1] |  |
| G01-fill | gap catalog MUT-01, reconstructed | DET (2 fail) | DET (2 fail) | `test_aggregates_see_only_their_group[reduction-under-fill]`: assert [20, 20] == [2, 20] |  |
| G01-binary-left | gap catalog MUT-01, reconstructed | DET (7 fail) | DET (7 fail) | `test_aggregates_see_only_their_group[reduction-under-alias]`: assert [35, 53] == [5, 50] |  |
| G01-binary-right | gap catalog MUT-01, reconstructed | DET (14 fail) | DET (14 fail) | `test_aggregates_see_only_their_group[nested-mean]`: assert [-13.5, 13.5] == [0.0, 0.0] |  |
| G01-whole-frame | gap catalog MUT-01, reconstructed | DET (52 fail) | DET (87 fail) | `test_aggregates_see_only_their_group[nested-mean]`: assert [-13.5, 13.5] == [0.0, 0.0] |  |
| G02 | gap catalog MUT-02, reconstructed | DET (19 fail) | DET (38 fail) | `test_invalid_operands_fail_with_and_without_rows[mean-reduce`: miniframe.errors.InvariantViolation: expected Float64 dtype |  |
| G03 | gap catalog MUT-03, reconstructed | DET (11 fail) | DET (11 fail) | `test_grouped_variance_uses_extended_precision`: assert [2.4651903288260687e-32] == [2.465190328815662e-32] |  |
| G04 | gap catalog MUT-04, reconstructed | DET (7 fail) | DET (10 fail) | `test_extrema_keep_the_first_tied_zero[positive-first-min]`: assert -1.0 == 1.0 |  |
| G08 | gap catalog MUT-08, reconstructed | DET (4 fail) | DET (6 fail) | `test_missing_mf_file`: miniframe.errors.CorruptedFileError: None |  |
| G09 | gap catalog MUT-09, reconstructed | DET (2 fail) | DET (29 fail) | `test_aggregates_see_only_their_group[literal-window]`: TypeError: height must be an int |  |
| G10 | gap catalog MUT-10, reconstructed | DET (15 fail) | DET (17 fail) | `test_over_aliases_name_the_output[alias-before-over]`: AssertionError: assert ['k', 'a'] == ['k', 'a', 'peak'] |  |
| MS-mf-bitmap-2 | Patch 21 survivor, reconstructed | DET (2 fail) | DET (2 fail) | `test_bitmaps_that_fill_their_last_byte_roundtrip[one-byte]`: miniframe.errors.CorruptedFileError: Column 'b': nonzero bitmap padding |  |
| MS-mf-dictionary-14 | Patch 21 survivor, reconstructed | DET (1 fail) | DET (1 fail) | `test_malformed_bounded_dictionary[\x02\x00\x00\x00\x00\x00\x`: assert "Column 'x' d... entry length" == "Column 'x' d...d entry count" |  |
| MS-mf-dictionary-32 | Patch 21 survivor, reconstructed | DET (1 fail) | DET (1 fail) | `test_malformed_bounded_dictionary[\x01\x00\x00\x00\x05\x00\x`: assert "Column 'x' d...railing bytes" == "Column 'x' d... entry length" |  |
| MS-mf-decode-2 | Patch 21 survivor, reconstructed | DET (1 fail) | DET (1 fail) | `test_minimum_file_size_is_inclusive`: AssertionError: assert 'Truncated MF1 header' == 'Invalid MF1 file size' |  |
| MS-mf-decode-3 | Patch 21 survivor, reconstructed | DET (1 fail) | DET (1 fail) | `test_minimum_file_size_is_inclusive`: AssertionError: assert 'Truncated MF1 header' == 'Invalid MF1 file size' |  |
| MS-mf-decode-17 | Patch 21 survivor, reconstructed | DET (3 fail) | DET (3 fail) | `test_header_cannot_extend_into_its_checksum_or_trailer[into-`: AssertionError: assert 'Column name: invalid UTF-8' == 'Truncated MF1 header' |  |
| MS-mf-read-header-4 | Patch 21 survivor, reconstructed | DET (3 fail) | DET (3 fail) | `test_header_cannot_extend_into_its_checksum_or_trailer[into-`: AssertionError: assert 'Column name: invalid UTF-8' == 'Truncated MF1 header' |  |
| MS-atomic-replaced-mode-5 | Patch 21 survivor, reconstructed | DET (1 fail) | DET (1 fail) | `test_replacing_a_symbolic_link_creates_an_ordinary_file`: AssertionError: assert '0o777' == '0o644' |  |
| MS-atomic-create-temporary-23 | Patch 21 survivor, reconstructed | DET (1 fail) | DET (1 fail) | `test_exhausted_temporary_names_preserve_every_file`: AssertionError: assert (None, 'no us...orary_names0') == (17, 'no usab...orary_names0') |  |
| MS-atomic-create-temporary-25 | Patch 21 survivor, reconstructed | DET (1 fail) | DET (1 fail) | `test_exhausted_temporary_names_preserve_every_file`: AssertionError: assert (17, 'no usab...e name', None) == (17, 'no usab...orary_names0') |  |
| MS-atomic-create-temporary-26 | Patch 21 survivor, reconstructed | DET (1 fail) | DET (1 fail) | `test_exhausted_temporary_names_preserve_every_file`: AssertionError: assert ('no usable t...names0', None) == (17, 'no usab...orary_names0') |  |
| MS-atomic-create-temporary-28 | Patch 21 survivor, reconstructed | DET (1 fail) | DET (1 fail) | `test_exhausted_temporary_names_preserve_every_file`: AssertionError: assert (17, 'no usab...e name', None) == (17, 'no usab...orary_names0') |  |
| MS-atomic-create-temporary-29 | Patch 21 survivor, reconstructed | DET (1 fail) | DET (1 fail) | `test_exhausted_temporary_names_preserve_every_file`: AssertionError: assert (17, 'XXno us...orary_names0') == (17, 'no usab...orary_names0') |  |
| MS-atomic-create-temporary-31 | Patch 21 survivor, reconstructed | DET (1 fail) | DET (1 fail) | `test_exhausted_temporary_names_preserve_every_file`: AssertionError: assert (17, 'no usab...name', 'None') == (17, 'no usab...orary_names0') |  |
| MS-join-compare-15 | Patch 21 survivor, reconstructed | DET (1 fail) | DET (1 fail) | `test_nan_key_does_not_match_a_larger_number[sort-merge]`: assert [(0, 0), (1, 1)] == [(0, 2), (1, 1)] |  |
| MS-join-compare-17 | Patch 21 survivor, reconstructed | DET (4 fail) | DET (4 fail) | `test_nan_keys_order_above_numbers_within_composite_keys[sort`: assert [(0, 2), (0, ...2, 1), (3, 0)] == [(0, 2), (1, ...2, 1), (3, 0)] |  |
| MS-join-compare-21 | Patch 21 survivor, reconstructed | DET (4 fail) | DET (4 fail) | `test_nan_keys_order_above_numbers_within_composite_keys[sort`: assert [(1, 3), (3, 0)] == [(0, 2), (1, ...2, 1), (3, 0)] |  |
| MS-sort-flags-4 | Patch 21 survivor, reconstructed | DET (10 fail) | DET (14 fail) | `test_flag_validation[descending]`: AssertionError:  |  |

## 6. Fresh independent faults (EF-085)

All 30 fresh faults compiled. Every probe distinguished the clean copy from the faulted copy, so every fault was activated.

F25 and F26 add native (C-level) quadratic copying, which Python instruction counters cannot see. They were run separately on a quiet machine (§6.1).

The other 28 were run against the complete existing suite before any strengthening:

| Set | Initial (unchanged suite) | After strengthening |
| --- | --- | --- |
| 28 faults run against the full suite | 27 detected, 1 survived (F15) | F15 detected by the new contextual growth test; sibling F15b also detected |
| F25, F26 (native cost) | Both survived the full suite (4,538 passed) and the existing opt-in CSV gate (ratios 4.054 and 4.913) | Both detected by the new opt-in construction gate |

All 30 faults were activated. No detection relied on breakage errors. There were no invalid injections and no timeouts. The 27 initial detections are evidence about the original suite. The three later detections are evidence about the strengthened suite only.

| ID | Hypothesis | Independent expectation | Activated | Existing suite (initial) | First failure | Post-strengthening |
| --- | --- | --- | --- | --- | --- | --- |
| P10-F01 | Bitmap.slice drops the trailing byte when an unaligned range straddles bytes | Boolean [i%3==0 for i<16] sliced (5,8) -> [F,T,F,F,T,F,F,T] | yes | DET (3 fail) | `test_boolean_value_and_validity_layout`: assert 3 == 2 |  |
| P10-F02 | Bitmap inversion sets padding bits (mask over whole bytes) | Boolean [T,None,F].fill_null(True) -> values bytes b'\x03'; write_mf succeeds | yes | DET (132 fail) | `test_uniform_bitmaps[False-1]`: assert 8 == 1 |  |
| P10-F03 | vstack of Categorical concatenates codes without re-mapping to one dictionary | vstack cat ['a','b'] with cat ['b','c'] -> ['a','b','b','c'] | yes | DET (2 fail) | `test_vstack_preserves_order_values_and_schema`: AssertionError: assert False |  |
| P10-F04 | Float64 negation writes -0.0 into null slots (physical-only defect) | -(Float64 [1.0, None]) -> logical [-1.0, None]; null slot +0.0; write_mf succeeds | yes | DET (10 fail) | `test_empty_and_all_null[9-DType.Float64]`: miniframe.errors.InvariantViolation: negative zero at a null position |  |
| P10-F05 | Categorical slice ignores the offset of the code range | cat ['a','b','c'].slice(1,2) -> ['b','c']; tail(2) of frame -> ['b','c'] | yes | DET (8 fail) | `test_text_aggregates_after_slice[DType.Categorical]`: miniframe.errors.InvariantViolation: nonzero code at a null position |  |
| P10-F06 | Division by a negative zero ignores the divisor sign | [1.0, -1.0] / -0.0 -> [-inf, inf]; 1 / Int-series? n/a | yes | DET (7 fail) | `test_ieee_division`: assert inf == -inf |  |
| P10-F07 | String->Float64 cast accepts a nonzero literal that underflows to zero | Series(['1e-400']).cast(Float64) -> ComputeError (design 5.2) | yes | DET (5 fail) | `test_invalid_numeric_text[DType.Float64]`: Failed: DID NOT RAISE ComputeError |  |
| P10-F08 | Exact Float64 total forgets to rescale an incoming ratio to the common denominator | sum([0.25, 0.5]) -> 0.75 exactly | yes | DET (17 fail) | `test_exact_float_sum_deviates_from_polars`: AssertionError: assert 5e+299 == 1.5 |  |
| P10-F09 | Grouped last() keeps the first row (endpoint state ignores its direction) | group k=[1,1] v=[1,2] agg last -> [2] | yes | DET (13 fail) | `test_ordered_text_and_boolean[DType.String]`: AssertionError: assert [(2, '🙂', '🙂'..., '', 2, ...)] == [(2, '🙂', 'я'..., '', 2, ...)] |  |
| P10-F10 | Simultaneous +inf and -inf no longer give NaN | sum([inf, -inf]) -> nan; mean too | yes | DET (10 fail) | `test_opposite_infinities_sum_to_nan[sum]`: AssertionError: assert False |  |
| P10-F11 | Rolling extrema never decrement the valid count when a valid row leaves | rolling_min([1,2,None,None,3], 3, min_periods=2) -> [None,1,1,None,None] | yes | DET (16 fail) | `test_nullable_ordinary_windows_against_polars`: assert [(0, None, No... (0, None, 0)] == [(0, None, No..., None, None)] |  |
| P10-F12 | Hash join lists multiple right matches in reverse row order | left k=[1], right k=[1,1,1] v=[10,20,30] inner -> v [10,20,30] | yes | DET (30 fail) | `test_hash_join_key_comparison_growth`: assert [(0, 500), (0..., (4, 4), ...] == [(0, 0), (0, ..., (4, 4), ...] |  |
| P10-F13 | Full join leaves right-only keys null instead of coalescing them | full join left k=[1], right k=[2] -> k [1, 2] | yes | DET (22 fail) | `test_hash_join_instruction_growth[frame]`: assert [(0, 0, 0), (... 2, 500), ...] == [(0, 0, 0), (... 2, 500), ...] |  |
| P10-F14 | Right join also keeps unmatched left rows | right join left k=[1,2], right k=[2] -> k [2] | yes | DET (11 fail) | `test_exact_order_and_schema[right-expected2]`: assert [(0, 0), (0, ...3, None), ...] == [(0, 0), (0, ...2), (None, 3)] |  |
| P10-F15 | Contextual grouped reductions rescan the whole input for every group (O(n*g), output unchanged) | instruction growth for doubled n with g=n/10 stays near 2x; faulted near 4x | yes | SURV |  | DET (1 fail) |
| P10-F16 | Optimizer moves a filter below a projection that can fail on rows the filter removes | select(cast fails on row 2, a).filter(a<2): plain and optimized both ComputeError | yes | DET (19 fail) | `test_predicates_stay_above_barriers[cast]`: assert False |  |
| P10-F17 | Join projection pushdown drops left names that cause a right-side suffix | join(left{k,x}, right{k,x}).select('x_right') -> [(2,)] in both modes | yes | DET (4 fail) | `test_join_inputs_are_pruned_and_suffixes_are_stable`: assert "SELECT ['f_r...Int64] rows=4" == "SELECT ['f_r...Int64] rows=4" |  |
| P10-F18 | Constant folding turns an overflowing constant into a typed null | select((lit(2**62)*4)) -> ComputeError('Int64 overflow') in eager, plain and optimized | yes | DET (44 fail) | `test_pp6_generated_schemas_and_expression_contexts[with_colu`: AssertionError: assert DataFrame(shape=(0, 1), schema={'@result': Int64}) == (<class 'mini |  |
| P10-F19 | Top-level identity check ignores column order and removes a reordering select | lazy select('b','a') on {a,b} -> columns ['b','a'] | yes | DET (8 fail) | `test_transformations_match_eager[rows-mixed-pipeline]`: AssertionError: assert ((2, 3), [('k...xf8\x7f', 2)]) == ((2, 3), [('e...00\xf8\x7f')]) |  |
| P10-F20 | CSV writer does not quote a string spelled like the null marker | write ['NA', None] with null_value='NA', read back with same marker -> ['NA', None] | yes | DET (15 fail) | `test_null_marker_collisions[DType.Int64-0-cells0-expected0]`: assert 'v\n0\n0\n10\n' == 'v\n0\n"0"\n10\n' |  |
| P10-F21 | CSV inference accepts the nan/inf tokens that only an explicit Float64 schema allows | column ['nan','1.5'] without schema -> String | yes | DET (3 fail) | `test_inference[nonfinite-text]`: AssertionError: assert {'key': <DTyp...4: 'Float64'>} == {'key': <DTyp...ng: 'String'>} |  |
| P10-F22 | CSV writer emits the header without quoting | column named 'a,b' round-trips through write_csv/read_csv | yes | DET (26 fail) | `test_field_escaping_in_headers_and_values[a,b-"a,b"]`: assert b'a,b\n"a,b"\n' == b'"a,b"\n"a,b"\n' |  |
| P10-F23 | MF1 writer and reader both store validity inverted (consistent reader/writer fault) | golden bytes: validity bit 1 marks a present value (docs/mf1-format.md) | yes | DET (14 fail) | `test_golden_file_reads_as_nullable_boolean`: miniframe.errors.CorruptedFileError: Column 'b': nonzero value at a null position |  |
| P10-F24 | MF1 reader accepts a validity bitmap that marks every row valid | checksum-valid file with flag 1 and all-valid bitmap -> CorruptedFileError (mf1-format.md) | yes | DET (3 fail) | `test_schema_corruption[columns2-Column 'b': redundant validi`: Failed: DID NOT RAISE CorruptedFileError |  |
| P10-F25 | Bitmap.from_bools rebuilds its byte buffer on every new byte (C-level quadratic copy) | building Boolean columns of n and 4n rows takes ~4x time; faulted grows ~16x at large n | yes | SURV |  | opt-in gate: 1 failed, 1 passed in 201.04s (0:03:21), ratios {boolean: 17.385, string: 4.276} |
| P10-F26 | StringStorage.from_chunks rebuilds the UTF-8 buffer for every row (C-level quadratic copy) | building String columns of n and 4n rows takes ~4x time; faulted ~16x | yes | SURV |  | opt-in gate: 1 failed, 1 passed in 45.26s, ratios {boolean: 4.046, string: 13.46} |
| P10-F27 | Series.equals ignores null_equal=False | s=[None]: s.equals(s, null_equal=False) -> False (docstring/design 4.6) | yes | DET (12 fail) | `test_frames_with_nulls_differ_from_themselves_without_null_e`: AssertionError: assert not True |  |
| P10-F28 | Output names come from the last column reference instead of the first | select(col('a') + col('b')) -> column 'a' (design 4.5) | yes | DET (66 fail) | `test_output_names[expr3-right]`: AssertionError: assert 'left' == 'right' |  |
| P10-F29 | with_columns evaluates each expression against the columns produced so far | with_columns((a+1).alias('a'), (a*10).alias('b')) on a=[1] -> a=[2], b=[10] (all against the input) | yes | DET (7 fail) | `test_with_columns_reads_original_column_even_when_replaced`: assert [(2, 2, False... 4, False, 8)] == [(2, 2, False... 4, False, 6)] |  |
| P10-F30 | drop_nulls keeps a row when any subset column is valid instead of requiring all | a=[1,None,None], b=[1,1,None] drop_nulls() -> [(1,1)] | yes | DET (2 fail) | `test_row_operations_against_python`: assert (1, 4) == (0, 4) |  |
| P10-F15b | sibling of F15 in `_window_within_groups` (verification only) | partitioned window gathers only its group | — | — | | DET (1 fail) |

### 6.1 Native-cost survivors F25 and F26

The F25 and F26 faults make `Bitmap.from_bools` and `StringStorage.from_chunks` rebuild their buffer on every new byte or row. Every Column built from Python values uses these builders, for its validity bitmap, Boolean values and String data. Both faults are activated: probe growth ratios for fourfold input are 4 → 10 (F25) and 4 → 23 (F26).

Native copies do not show up in Python instruction counts. The existing opt-in CSV gate reads one-character labels at sizes where the quadratic term is negligible. Both survivors are therefore triage category **B**.

Following the P04 decision to guard native costs with opt-in wall-clock gates, `tests/benchmarks/test_column_construction_runtime_growth[boolean|string]` was added. It is outside the default run, like the other benchmarks. Run it explicitly with `env HYPOTHESIS_PROFILE=dev uv run --locked pytest -q -s -o addopts=--import-mode=importlib tests/benchmarks/test_construction_growth.py`.

- Inputs are 2,000,000 → 8,000,000 Boolean values and 40,000 → 160,000 strings, with 20% nulls.
- Each size takes the best of three alternating samples, with full value validation outside the timed interval.
- The bound is the established 8 for fourfold input.

| Copy | Boolean ratio | String ratio | Result |
| --- | ---: | ---: | --- |
| Clean | 4.026 | 3.787 | 2 passed (40.1 s) |
| P10-F25 | **17.385** | 4.276 | `[boolean]` failed |
| P10-F26 | 4.046 | **13.460** | `[string]` failed |

### Initial survivor P10-F15 and the new regression

The F15 fault makes contextual grouped reductions (`_reduce_within_groups`) gather each group by scanning all rows. The output is unchanged and only the cost grows, to O(n·g).

The existing growth test uses `(v + 1).sum()`, a row-local operand that takes the fast path. No permanent counter covered the contextual `agg` path or its sibling, the partitioned-window path `_window_within_groups`, so the unchanged suite passed 4,538 of 4,538 with the fault active. This is triage category **B**.

The new test is `test_contextual_group_instruction_growth[agg|over]`. It uses n = 1,000 and 2,000 with groups of two rows. Exact outputs are computed by plain Python loops outside the counted interval, the input snapshot is checked, and the bound is the module's existing 2.6.

| Copy | `agg` growth | `over` growth | Result |
| --- | ---: | ---: | --- |
| Clean | 1.999 | 1.999 | 2 passed |
| P10-F15 (`_reduce_within_groups`) | **3.262** | 1.999 | `[agg]` fails |
| P10-F15b (`_window_within_groups`, verification-only sibling) | 1.999 | **3.295** | `[over]` fails |

## 7. Randomized and differential campaigns (EF-086)

These drivers are independent of `tests/strategies.py` and of production helpers. Each records its seed. Every counted comparison is an actual execution.

| Campaign (driver) | Seeds | Actual executions | Oracle | Outcome |
| --- | --- | --- | --- | --- |
| Exact numerics (`numeric_audit.py`) | 20261210, 7771 | 8,000 cases: 36,320 Float64 sum/mean (Series, select, agg); 9,452 var/std; 44,802 rolling sum/mean windows; 22,401 cum_sum prefixes; 19,644 Int64 sum/cum/rolling (627 genuine overflows, 1,002 in-range cancellations of ±2^62) | `fractions.Fraction` and Python `int`; final-bound rule; signed zero only for exact-zero totals | All agree. var/std: 4 of 9,452 differ by 1 ULP, which the design permits (Welford in 50 digits makes no correct-rounding claim). |
| MF1 (`mf1_audit.py`) | 1012026, 31337 | 6,000 random frames (1,242 zero-width, 1,851 zero-row, 2,889 with unaligned bitmaps, 2,026 Categorical); 62 checksum-valid structural corruptions | Encoder written from `docs/mf1-format.md` | 6,000/6,000 byte-identical and round-trip exact. 62/62 raise `CorruptedFileError`, with a peak allocation of at most 4 KB, including 2^23-row and 0xFFFFFFFF dictionary-count claims. |
| Lazy (`lazy_audit.py`) | 20261210, 424242 | 8,000 random pipelines of 1–6 steps over 14 operation kinds: 2,398 filters, 2,058 group_by, 1,667 joins, 197 raising pipelines | Eager vs plain vs optimized; Polars `LazyFrame` with fixed `maintain_order`/`coalesce` policy | 8,000/8,000 mode agreement, with identical errors. Polars agreed on 2,610 comparable pipelines (793 grouped). 2 divergences were triaged as C1 and C2. |
| Partitioned windows (`window_duckdb_audit.py`) | 4321, 86086 | 4,000 frames × 13 window operations = 52,000 comparisons: cum_*, rolling_* with `min_periods`, five rank methods, shift, over-aggregates | DuckDB SQL window functions | All agree. |
| CSV (`csv_audit.py`) | 5150, 99991 | 6,000 files, 14,831 rows; 404 strings equal to the null marker; 13 inference cases per seed | Round trip with full schema; Python `csv` (strict); DuckDB `read_csv` | 6,000/6,000 round trips; `csv` alignment on every record; DuckDB 6,000/6,000 (112 by the blank-line rule C5); 26/26 inference |
| Stateful (`stateful_audit.py`) | 8080, 60606 | 6,000 sequences, 36,143 steps over 14 operations, including MF1 and CSV persistence mid-sequence; 413 specified overflows | Pure-Python row model written from the design | All steps agree. No earlier frame was mutated. |
| Property suites, unchanged generators | `--hypothesis-seed` 86001, 86002, 86003, `ci` profile, empty isolated database | 8 files (P05 contextual oracles with the P09.1 Polars lazy policy, PP4/PP6, lazy pushdown and optimizer, metamorphic, DataFrame oracles, stateful): 67 property nodes × 500 = 33,500 generated examples per seed, 100,500 in total | Existing Polars, DuckDB and Python models | Starting candidate: seeds 86001/86002 failed the C3 health check, seed 86003 passed (690). Final candidate: 690/690 passed under all three seeds. |
| Contextual reach (`tests/contextual_reach.py`) | 86001–86004 | 2,000 sampled trees, depth 1–6, all six families and every reduction, window and row-local kind | Python model only | Reach recorded in `runs/contextual-reach-86001.log` |

**Sensitivity checks.** Single relevant faults were injected into copies to show what each driver can catch:

- The lazy driver catches F12, F13, F19 and F30, and catches S13 and D04 at the recorded 4,000-case size.
- The DuckDB window driver catches F11, S09, S14 and D09.
- Known blind spots:
  - The window driver is Int64-only, so S41 (NaN ranks) is out of its domain and S38 (last tie) is value-equivalent there.
  - The lazy driver excludes right joins from Polars, and all three MiniFrame modes share the join kernel (F14).
  - The lazy driver never generates overlapping non-key names (F17).

  These faults are covered by the permanent suite verdicts in §6.

## 8. Regression, architecture and matrix reviews

**H1–H7.** A fresh probe script (`audit/h_review.py`) runs 49 checks, all passing, each with a hand-derived expectation:

- Nested reductions and windows in `agg` and `over` over interleaved, all-null, singleton, empty and expression-key groups.
- Int64 sum over four permutations of ±2^62 with genuine final overflow.
- Umask (027 → 0o640), kept replacement mode 0o604, symlink replacement and no leftover temporary files for both writers.
- Boolean order across Series, sort, comparison, groups, `cum_max` and `rolling_min`.
- Set-like and text constructor rejection.
- Eager/plain/optimized parity for invalid drop, rename, unique and drop_nulls names, and earlier cast errors.
- `agg` schema-before-data in both orders.

The first run had six failures, and all six were the auditor's expectations, corrected against cited clauses:

- Aggregates broadcast in `select` (§4.5).
- Mappings are accepted as their keys (§4.4).
- `select` is left to right (§4.6, the Bug 7 example).
- `over` requires a root aggregation or window.
- `%` is not an operator.

The named regression tests (`test_h1_*` to `test_h5_*`, the H6/H7 matrices) pass in both final suites.

**PP1–PP6.** In the replay, the properties caught these faults, among others:

- PP1 metamorphic contexts: 11 faults, including all G01 variants, S36, S37 and S46.
- PP2/PP3 reduction contract: 11, including G02, G03, G04, S08, S40, S50 and S65.
- PP5 writer fault injection: S25.
- PP6 generated schemas and contexts: 10, including D10–D12, S17, S29, S31–S33 and S57.

PP4 and the P05 contextual oracles lie outside most targeted selections. Their effect is visible in the full-suite runs: fresh F18 fails 44 `test_pp6_*` and contextual cases.

**EF-010 to EF-014.**

- **EF-010.** `Partition`, the row-local fast path and per-group evaluation are explicit in `eval.evaluate_grouped`. G01 and PP1 detections show they are protected. The contextual path is now also covered by a cost guard.
- **EF-011.** One `ReductionSpec` registry serves every context:
  - Series (`_reduce_column`);
  - `select` (`eval.py:153`);
  - `agg` and `over` (`ops/groupby.py:77`);
  - cumulative and rolling windows (`ops/window.py:84/96`);
  - both schema inferencers (`expr_schema.py:151`, `lazy/schema.py:102`).
- **EF-012.** Typed accessors raise `InvariantViolation`, and tests run with `DEBUG_INVARIANTS=True`. `mf_format.py` has no `except` clause: corruption comes only from explicit checks, and filesystem errors propagate unwrapped (G08 detected).
- **EF-013.** Scope is unchanged. The campaigns above exercise CSV, partitioned windows, lazy execution and the deviation register.
- **EF-014.** All 18 midterm IDs are detected (ledger).

**EF-028 negative matrix.** `audit/negative_audit.py` runs 46 invalid calls across frames, lazy plans, joins, windows, casts, CSV/MF1 and paths. Each has:

- the documented class, and the exact message prefix where the contract fixes one;
- inputs unchanged under an independent physical snapshot (validity, value buffers, offsets/data, codes/dictionary);
- equal eager, plain and optimized outcomes for every lazy entry point.

All 46 pass. Eight first-run expectations were corrected from the pinned contracts:

- sort flags → `ShapeError`;
- `on` with `left_on` → `SchemaError`;
- list drop names → `SchemaError`;
- forbidden casts → `ComputeError`;
- Categorical sort and join are supported;
- `'\r'` is a valid line ending;
- `/tmp` is an environment case (the parent directory is not writable).

**EF-083 oracles and formats.** MF1 bytes match an encoder written from `docs/mf1-format.md` for 6,000 frames. CSV round trip, Python `csv` and DuckDB agree on 6,000 files. Two new external-oracle discrepancies were triaged as oracle-side (§9, C1–C2).

## 9. Counterexamples and triage

| # | Finding | Minimized counterexample | Category | Decision |
| --- | --- | --- | --- | --- |
| C1 | Polars 2.1.0 gives -0.0 for `lit(0.0) - col` on columns of two or more rows | `pl.DataFrame({'b': [0.0, 0.0]}).select(pl.lit(0.0) - pl.col('b'))` → `[-0.0, -0.0]`. IEEE and MiniFrame give `+0.0`; a one-row column gives `+0.0` in Polars. | C | MiniFrame is correct. The audit driver records the divergence; the permanent Polars comparisons are unaffected (their generators produce no such case). |
| C2 | Polars compares Int64 with Float64 after a cast | `2**62` as Float64 vs `2**62 + 1` as Int64 | C | Already documented exact-comparison deviation (`test_oracle_deviations.py`, the 2^53 case). |
| C3 | `test_pp6_generated_schemas_and_expression_contexts[select]` fails `FailedHealthCheck: too_slow` under seeds 86001 and 86002 when run first in a process with an empty Hypothesis cache | Removing only `.hypothesis/unicode_data/` reproduces it (one draw takes 1.7–2.9 s). A warm cache passes. The cost is `hypothesis.strategies._internal.strings.from_characters_args` building the Unicode charmap inside a timed draw. CI caches only `.hypothesis/examples`, so CI always starts cold and depends on test order. | B (test infrastructure) | Session fixture `unicode_ready` validates `st.text()` once before any test. It changes no budget, profile or assertion. Cold-cache reruns of both seeds pass 7/7. |
| C3b | Fresh faults F15, F25, F26 survive the unchanged suite (§6) | Activated cost-only faults with unchanged outputs | B | New contextual instruction-growth test and new opt-in construction timing gate. All three faults are now detected; clean runs pass. |
| C4 | DuckDB 2.0.0 returns zero rows when `new_line='\r\n'` is combined with `strict_mode=true` | Any CRLF file | C | Audit driver only. The option was dropped and DuckDB detects the line ending. |
| C5 | DuckDB skips blank lines | A one-column file with an empty null marker writes null rows as blank lines | C | MiniFrame reads them as nulls, as documented. The driver classifies this case (112 files). |
| C6 | Auditor model and expectation errors | A `tail(n > height)` model slice, a forced `+0.0` on an underflowed mean, a reseal helper reading a corrupted header, `select` on empty frames, ints in a Float64 column | — | All in audit scripts and all corrected. None was a MiniFrame defect. |

No confirmed production defect (category A) was found. The only unresolved items are in §10.

## 10. Remaining limitations

- The exact instructor final rewrites of IDs 1–18 are unavailable. IDs 1–18 are replayed from the original midterm diffs (2 exact, 16 adapted).
- Design, gap and survivor faults are reconstructed from catalog descriptions, not from stored diffs.
- F27–F30 were designed after limited test exposure (§2).
- The timing gates for S53, F25 and F26 are opt-in wall-clock checks measured on one idle machine. They are not part of the default or CI runs, which is the established P04 policy for native costs.
- The four P09 remote and instrumented items (EF-072, EF-073, EF-075, EF-077) stay PARTIAL. No remote CI was triggered and no mutation tool was run.

## 11. Acceptance

Final gates were each run once on the final candidate after the last code change. Only documentation changed afterwards, and no test reads these documents.

| Gate | Command | Result |
| --- | --- | --- |
| Lint | `uv run --locked ruff check .` | exit 0 |
| Format | `uv run --locked ruff format --check .` | exit 0, 96 files |
| Types | `uv run --locked mypy miniframe tests` | exit 0, 86 files |
| Dev suite | `env HYPOTHESIS_PROFILE=dev uv run --locked pytest -q` | **4,540 passed**, 0 failed or skipped, 124.5 s |
| CI coverage | `env HYPOTHESIS_PROFILE=ci uv run --locked pytest --cov=miniframe --cov-branch` | **4,540 passed**, 521.4 s. Statements 3,500/3,512 = 99.66%, branches 1,329/1,344 = 98.88%, combined 99.44% (P09.1: 99.66 / 98.88 / 99.44, unchanged; 90% gate reached) |
| Whitespace | `git diff --check` | exit 0 |
| P07 accessor smoke | `pytest --benchmark-disable "tests/benchmarks/test_runtime_benchmarks.py::test_scaling[hash_join-2048]" "…[merge_join-2048]"` | 2 passed |

The 4,540 tests are the P09.1 count of 4,538 plus the two `test_contextual_group_instruction_growth` cases. The construction gate is opt-in.

**LOC** (cloc 2.10, Appendix A). Production is byte-identical to HEAD, so the counts equal P09:

| Measure | Lines |
| --- | ---: |
| Original classified paths, sort-merge excluded | 3,583 |
| Sort-merge exclusion | 49 |
| `expr_schema.py` | 141 |
| Expanded algorithmic core | 3,724 |
| All production code | 4,306 |
| Tests (incl. benchmarks) | 19,868 → 19,906 |

**P11C correction.** 19,906 adds only the 38 new code lines in `conftest.py` and `test_instruction_growth.py`. It omits the new 35-line opt-in benchmark `tests/benchmarks/test_construction_growth.py`, although the row includes benchmarks. The correct count at `b1e6b65` is 19,941 (cloc 2.10; 19,543 outside `tests/benchmarks/`). See the [release mutation audit](release-mutation-audit.md).

**Release review.** No release-blocking inconsistency was found:

- 26 `__all__` names resolve. The 32 modules have no module-level import cycle and each imports in a fresh interpreter.
- No TODO, FIXME or stub markers. The only comment tokens are four pre-existing `# type: ignore[override]` pragmas.
- README commands collect their benchmark files.
- `pyproject.toml`, `uv.lock` and `[tool.mutmut]` are unchanged.

**Disposition.** The candidate is ready for human review and freeze:

- No confirmed production defect.
- Every testing gap found by the audit is closed and verified red under its fault and green on clean code.
- The only open items are the four P09 remote and instrumented verifications, which are outside P10.

## Evidence manifest

Directory `~/miniframe-p10-audit/`:

- `00-independent-hypotheses.md`: pre-test manifest and de-duplication addendum.
- `01-environment.txt`: environment record.
- `02-apply-check.txt`: `git apply --check` results.
- `extract_diffs.py` and `diffs/`: extracted historical diffs, unchanged.
- `pristine-0a8e570/`, `candidate-r1/`, `candidate-r2/`: source snapshots.
- `harness/`:
  - `replay.py`, `p10_guard.py`, `dryrun.py`, `run_shards.sh`, `analyze.py`, `gen_ledger.py`;
  - `catalog_historical.py`, `catalog_fresh.py`, `catalog_f15_verify.py`.
- `audit/`: `numeric_audit.py`, `mf1_audit.py`, `lazy_audit.py`, `csv_audit.py`, `stateful_audit.py`, `window_duckdb_audit.py`, `h_review.py`, `negative_audit.py`.
- `runs/`:
  - per-fault `results.json`, `controls.json`, `<id>.diff`, `<id>.log`, `<id>.xml`;
  - campaign logs and triage notes;
  - `s58/`, `perf-sabotage-messages.txt`, `loc.txt`, the S53 timing log.
