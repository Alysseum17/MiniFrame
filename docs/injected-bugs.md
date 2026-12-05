# Fault injection

## Final replay on the frozen source

All four existing catalogs were replayed against the production code at
`276fd03afa3acf9b798d9e0be604035a2350ebc1`, using the frozen tests and the `mutation`
Hypothesis profile. Each edit was required to apply exactly once in a separate writable copy.
The same selection passed on the clean copy before injection. The mutated package imported
successfully, and the selected pytest tests reported a failure for every fault.

| Catalog | Detected | Clean controls |
|---|---:|---|
| Instructor sabotages | 18 of 18 | All passed |
| Design faults | 12 of 12 | All passed |
| Historical mutation-gap variants | 13 of 13 | All passed |
| Patch 21 survivor-derived faults | 18 of 18 | All passed |

Six fault edits were adapted to the current source. S13 made null placement depend on descending
order inside `_precedes`. S14 counted positions rather than valid values in both rolling paths.
S16 removed the current eager sort sequence guard. S18 kept the Boolean check but bypassed the
registry dtype guard for other inputs. D03 chose the right merge run on ties through the Boolean
sort predicate. D09 removed deque expiry at the current `window_size` boundary. The original
scenarios and the original expected failures were retained.

The [final mutation audit](final-mutation-audit.md#focused-detections) records the separate
40 saved-mutant replays against the strengthened submission tests.

## Fault replay on the Patch 23 source

Patch 23 replayed every catalog on the Patch 23 source (`8e9e347` plus the Patch 23 working tree, whose production changes are docstrings only). The catalogs were not replayed after Patch 23.1 replaced the sort comparator; the changed `ops/sort.py` was checked by a targeted mutmut run instead (testing-audit). The Patch 21 harness applied each fault to a disposable copy, ran a clean control of the same test selection first and restored the pristine sources between faults. The fault edits were mapped to the Patch 22 names (`check_sequence`, `distinct_indices`, `Extreme`, `child_expressions`, `window_size`, `min_periods`). Every edit applied exactly once and every control passed.

| Catalog | Detected on the Patch 23 source |
|---|---|
| Instructor sabotages 1–18 | 18 of 18 |
| Project design faults 1–12 | 12 of 12 |
| Historical mutation-gap faults (MUT-01 to MUT-04, MUT-08 to MUT-10, 13 variants) | 13 of 13 |
| Faults derived from Patch 21 genuine survivors (MF1, atomic write, join comparator, sort flags) | 18 of 18 |

Patch 23 also checked that its new tests detect their target faults. An MF1 decoder doing work in proportion to a claimed row count passed the memory bound. It used 1.44 s of process CPU time, which the new test measures after the decoder returns and requires to stay below 0.25 s. A production-mode-only `null_count` fault failed the new debug-versus-production comparison.

The sections below keep the earlier results with the source they ran against.

## Stage 1 fault injection (commit `c74832d`, historical)

All twelve faults were experimentally detected, the twelfth after LazyFrame was implemented. The settings below describe the first eleven runs. Each row below had a passing control on the original code and a failing pytest assertion after changing a single behavior in an isolated source copy. Each run used a fresh Python process, the local source tree, the mutation Hypothesis profile and `pytest -xq`. The runner restored the source after each experiment. No injected implementation is included in the package.

| # | Temporary change | Detecting test in `tests/` | Observed failure |
|---|---|---|---|
| 1 | Address the preceding bit for positive indices divisible by eight | `test_bitmap.py::test_lsb_first_layout_across_byte_boundaries` | Packed bytes became `85 80 00`, expected `85 81 01`. |
| 2 | Require left validity before a false right operand can determine AND | `test_logic.py::test_binary_truth_tables[None-False-False-None]` | The null count became 1 for a result that must be valid False. |
| 3 | Choose the right merge run on ties by changing the comparison from `<= 0` to `< 0` | `test_sort.py::test_stable_indices_and_null_placement` | Tied row IDs 1 and 5 changed order. |
| 4 | Implement descending order by reversing an ascending permutation, adjusting null placement | `test_sort.py::test_stable_indices_and_null_placement` | Ties reversed even though nulls were placed at the requested end. |
| 5 | Include null components in hash keys | `test_join.py::test_exact_order_and_schema` | Inner join emitted the extra pair (2, 2). |
| 6 | Skip each left row with more than one right match in a left join | `test_join.py::test_exact_order_and_schema` | Only the unmatched rows (2, None) and (3, None) remained. All four matched pairs disappeared. |
| 7 | Remove groups with any null key component from the output | `test_groupby.py::test_composite_keys_and_representatives` | The ordered result differed from the complete expected frame. |
| 8 | Accumulate squared old-mean deltas in Welford's second moment | `test_aggregate.py::test_welford_against_exact_rational_oracle` | Sample variance was about 8.51 × 10³⁷, expected 0.5. |
| 9 | Leave expired front indices in the rolling extrema deque | `test_window.py::test_text_extrema_expire_in_logical_order` | At row 6, the expired value “a” replaced the expected “猫”. |
| 10 | Remove the absolute-offset check while retaining length limits | `test_mf_format.py::test_header_structure` | The reader accepted a checksum-valid descriptor with offset 18 inside the header. |
| 11 | Bypass the per-buffer CRC check | `test_mf_format.py::test_checksums_footer_and_extra_bytes` | The reader accepted a flipped Boolean value bit that still satisfied every physical invariant. |
| 12 | Push a right-side predicate across a left join in a lazy plan | `test_lazy_pushdown.py::test_left_join_keeps_right_predicates_above` | Run later, in Patch 15, under the dev profile: six of the six selected tests failed, and the optimized result became (1, None), (2, 20), (3, None), expected (2, 20). |

These targeted experiments use separate faults from the generated mutmut population. They contribute zero observations to the reported mutation score.

## Patch 20 complexity fault checks

Each fault ran in a separate disposable source copy. The combined control passed all eight selected test items. The counters printed below ran after the complete result assertions at both sizes.

| Temporary change | Deterministic test and measured comparisons | Outcome in the isolated copy |
|---|---|---|
| Instructor sabotage 15. Precompute the normalized right keys once, compute each left key once, and scan the right keys in their original order for each matchable left key. Keep the existing pair-ordering routine. | `test_hash_join_key_comparison_growth` counted 1,000 and 2,000 on the control and 503,496 and 2,006,996 on the fault, for 1,000 × 504 and 2,000 × 1,004 input rows. Both runs returned the exact 1,005 and 2,005 expected pairs. | The work assertion failed. All four `test_exact_order_and_schema` cases passed. |
| Read every rolling-extrema input once and rescan each eligible trailing window with the original strict `_Extreme.dominates` comparison. | `test_rolling_extrema_comparison_growth[min-repeated]` counted 348 and 697 on the control and 27,764 and 111,622 on the fault. All output values and zero signs agreed with the reference before the comparison bound ran. | The work assertion failed. Both text-extrema expiry cases passed. |

The isolated copies were discarded. These checks are separate from the full sabotage and mutation campaigns.

## Patch 21 sabotage verification

Patch 21 repeated both catalogs on the `ccc3d25` source. The first pass used the `ccc3d25` tests. Scenario 7 and the historical gap faults ran again after the Patch 21 test additions. The later `tests/test_column.py` assertions only strengthen existing checks. Each fault ran alone in a disposable copy of the repository with its own environment. Before every fault the runner restored `miniframe/` from a pristine copy, required each edited fragment to occur exactly once, imported the package, ran the selected test files under `HYPOTHESIS_PROFILE=mutation`, and checked that the same selection passed on the restored source. A fault counts as detected only when an assertion or an expected exception check fails. An import error or a malformed edit does not count. The production tree was never edited, and no fault implementation is kept.

### Instructor catalog

**18 of 18 detected**, compared with 15 of 18 at the midterm. Seventeen were detected by the tests at `ccc3d25`. Scenario 7 was the exception until Patch 21 added a production-mode regression. Where Patch 02 or later patches had removed the original code, the fault reproduces the same semantic violation in the shared implementation named here.

| # | Injected behavior and current location | Selected tests (control) | Fault result and first failing tests |
|---|---|---|---|
| 1 | Writer and reader both exclude the 14-byte prefix from the header CRC (`io/mf_format._prepare`, `_read_header.take`). | test_mf_format (191 passed) | 60 failed: `test_golden_nullable_boolean`, `test_schema_descriptors_and_physical_bytes` (golden bytes differ). |
| 2 | NaN keys never match, in `_hash_key` and the sort-merge key filter (`ops/join`). | test_join, test_dataframe_oracles, test_lazy_frame (261 passed) | 10 failed: `test_nan_cartesian_product_and_signed_zero_coalescing`, `test_three_way_equivalence`. |
| 3 | The shared distinct-count state skips null (`kernels/aggregate._Distinct.update`), so Series and group-by `n_unique` both change. | test_aggregate, test_groupby, test_grouped_context, test_series (361 passed) | 30 failed: `test_aggregate.py::test_empty_and_all_null[1-DType.Int64]` and related cases. |
| 4 | `_distinct_indices` keeps the last row of each key (`kernels/aggregate`, used by `DataFrame.unique`). | test_frame, test_dataframe_oracles (262 passed) | 4 failed: `test_float_and_categorical_keys`, `test_row_operations_against_python`. |
| 5 | `Bitmap.concat` appends bytes instead of shifting bits (`bitmap`). | test_bitmap, test_column, test_frame (519 passed) | 2 failed: `test_vstack_preserves_order_values_and_schema`, `test_row_operations_against_python`. |
| 6 | Original fault: the key dtype check runs only for `on=`, not for `left_on`/`right_on` (`ops/join.join_layout`). | test_join (75 passed) | 2 failed: `test_join_rejects_key_dtype_mismatch[separate-keys]`, `[separate-composite-second-key]`. |
| 7 | The MF1 reader builds Categorical columns with `verify=False` (`io/mf_format._decode`). | test_mf_format (213 passed) | At `ccc3d25`: not detected, because `conftest.py` enables `DEBUG_INVARIANTS` and the constructor rechecked the column. After Patch 21: 4 failed, the production-mode `test_checksum_valid_storage_corruption` cases for two out-of-range codes, a nonzero code at a null position and a duplicate dictionary entry. |
| 8 | Series Int64 `sum` returns the raw total and skips the overflow check in `finish` (`kernels/aggregate` Series path). | test_aggregate, test_series (146 passed) | 4 failed: `test_int64_intermediate_overflow[9223372036854775807-1]`, `[-9223372036854775808--1]`. |
| 9 | Cumulative windows restart their state after every null (`ops/window`). | test_window, test_partitioned_window (245 passed) | 31 failed: `test_trailing_frames[1-None-values2]`, `[1-None-values3]`. |
| 10 | The reversible Float64 total never removes NaN or ±inf counts (`kernels/aggregate._FloatTotal`). | test_window, test_partitioned_window (245 passed) | 3 failed: `test_float_extremes[values1]`, `test_properties[DType.Float64]`. |
| 11 | Group-by `var` and `std` use the naive sum-of-squares formula in Float64 (`ops/groupby.reduce_groups`). | test_groupby, test_grouped_context, test_reduction_contract (352 passed) | 15 failed: `test_precision_and_nonfinite_values`, `test_partition_properties`. |
| 12 | Group-by `sum` of an all-null group returns null instead of 0 (`ops/groupby.reduce_groups`). | Same selection (352 passed) | 10 failed: `test_all_reductions_and_schema`, `test_key_and_operand_evaluation`. |
| 13 | Null placement follows the direction instead of `nulls_last` (`ops/sort._compare_rows`). | test_sort, test_frame (284 passed) | 20 failed: `test_stable_indices_and_null_placement[True-False-expected1]`, `[True-True-expected3]`. |
| 14 | `min_periods` compares with the rows in the window, not the valid values (`ops/window`, both the total and extrema paths). | test_window, test_partitioned_window (245 passed) | 19 failed: `test_trailing_frames[1-None-values1]`, `[1-None-values2]`. |
| 15 | `hash_join_pairs` scans every right key for each left key while keeping the ordering routine (`ops/join`). | `test_complexity.py::test_hash_join_key_comparison_growth` and test_join (76 passed) | 1 failed: the work bound. The control counted 1,000 and 2,000 comparisons. The fault counted 503,496 and 2,006,996 and still returned the exact 1,005 and 2,005 ordered pairs. All 75 join tests passed under the fault, including `test_exact_order_and_schema`. |
| 16 | `DataFrame.sort` skips the `_sequence` check, so a set of keys is accepted (`frame`). | test_frame (257 passed) | 1 failed: `test_sort_rejects_invalid_keys_or_flags[unordered-key-set]`. |
| 17 | `DataFrame.unique` reads `subset` names directly instead of through `_subset` (`frame`). | `test_unique_rejects_invalid_subset[missing-subset]` and `[string-subset]` (2 passed) | Both failed separately: the missing-column case raised `KeyError: 'missing'` instead of `ColumnNotFoundError`, and the bare-string case did not raise `TypeError`. |
| 18 | The rolling dtype check is narrowed to Boolean, so String and Categorical reach the registry (`ops/window`). | test_window, test_partitioned_window (245 passed) | 2 failed: `test_partitioned_window_validates_schema_even_without_groups[invalid-rolling-dtype-empty]`, `[…-populated]`. |

### Project design faults

**12 of 12 detected** on the current code, including fault 12 against the current optimizer. Faults 1–11 repeat the rows above in the current implementation. Fault 12 edits `_join_sources` in `lazy/optimizer.py`, so production code moves right-side predicates below a left join. It is not a hand-built incorrect plan.

| # | Selected tests (control) | Fault result and first failing tests |
|---|---|---|
| 1 | test_bitmap (47 passed) | 3 failed: `test_lsb_first_layout_across_byte_boundaries`, `test_packed_input_ownership`. |
| 2 | test_logic (35 passed) | 13 failed: `test_binary_truth_tables[None-False-False-None]`, `test_packed_boundaries_and_buffer_ownership[7]`. |
| 3 | test_sort (27 passed) | 22 failed: `test_stable_indices_and_null_placement[False-False-expected0]`. |
| 4 | test_sort (27 passed) | 16 failed: `test_stable_indices_and_null_placement[True-False-expected1]`. |
| 5 | test_join (75 passed) | 14 failed: `test_exact_order_and_schema[inner-expected0]`, `[left-expected1]`. |
| 6 | test_join (75 passed) | 5 failed: `test_exact_order_and_schema[left-expected1]`, `test_key_only_and_empty[a6-b6-left]`. |
| 7 | test_groupby (29 passed) | 7 failed: `test_all_reductions_and_schema`, `test_key_and_operand_evaluation`. |
| 8 | test_aggregate (53 passed) | 11 failed: `test_welford_against_exact_rational_oracle[adjacent-max]`, `[adjacent-min]`. |
| 9 | test_window (178 passed) | 21 failed: `test_trailing_frames[1-None-values2]`, `[1-None-values3]`. |
| 10 | test_mf_format (191 passed) | 6 failed: `test_header_structure[19-…-Column 'b': invalid buffer bounds]`. |
| 11 | test_mf_format (191 passed) | 6 failed: `test_every_prefix_and_byte_replacement`, `test_corrupted_golden_file_checks[values-crc]`. |
| 12 | test_lazy_pushdown, test_lazy_optimizer (332 passed) | 8 failed: all four `test_left_join_keeps_right_predicates_above` cases, `test_predicates_stay_above_barriers[left-payload]` and `[left-null]` (the null-accepting counterexample), `test_pushing_into_the_right_of_a_left_join_would_be_wrong` and `test_generated_join_pushdown_matches_eager`. |

### Historical mutation-gap faults

Where refactoring removed the original mutant, the same violation was injected at the current location.

| Gap | Injected behavior and location | Fault result |
|---|---|---|
| MUT-01 | `eval.evaluate_grouped` treats reductions under an alias, unary, cast, fill, binary left or binary right operand as row-local (six faults), or evaluates grouped operands over the whole frame. | alias 6, unary 7, cast 4, fill 2, binary left 7, binary right 14 and whole frame 52 failed, including `test_aggregates_see_only_their_group[reduction-under-alias]`, `[reduction-under-negation]`, `[reduction-under-cast]`, `[reduction-under-fill]`, `[reduction-as-left-operand]` and `[reduction-as-right-operand]`. |
| MUT-02 | The registry accepts Boolean `mean`, `var` and `std`. | 19 failed: `test_invalid_operands_fail_with_and_without_rows[mean-reduced-empty]` and related cases. |
| MUT-03 | `_Welford` uses a 28-digit context instead of 50 digits. | 11 failed: `test_grouped_variance_uses_extended_precision`, `test_moments_own_precision_across_contexts[adjacent-floats-series-var]`. |
| MUT-04 | Extrema keep the last tied value. | 7 failed: `test_extrema_keep_the_first_tied_zero[positive-first-min]`, `[positive-first-max]`. |
| MUT-08 | `read_mf` wraps `OSError` in a new exception. | 4 failed: `test_missing_mf_file`, `test_read_permission_error_propagates`. |
| MUT-09 | Cumulative evaluation of a literal ignores the frame height. | 2 failed: `test_aggregates_see_only_their_group[literal-window]`, `test_evaluation_contexts_agree[cross-row]`. |
| MUT-10 | `over` drops the outer alias. | 15 failed: `test_over_aliases_name_the_output[alias-before-over]`, `[repeated-alias]`. |

Every control passed. These manual faults contribute no observations to the generated mutation scores.
