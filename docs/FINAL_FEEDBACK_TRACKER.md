# MiniFrame early-final feedback tracker

The English `EARLY_FINAL_FEEDBACK.md` is the primary report. References use its sections, table rows, and test or sabotage IDs. Patch ownership follows `MINIFRAME_FINAL_PATCH_PLAN.md`. The [P00 baseline](final-baseline.md) records source identity, local commands and outcomes, historical metrics, and reproduction details. The [midterm tracker](FEEDBACK_TRACKER.md) remains the historical record for its 182 items.

Priorities follow the remediation plan. **Critical** covers the two confirmed defects. **High** covers regression detection and test infrastructure. **Medium** covers API choices and maintenance. **Gate** covers baseline and release verification. **DONE** requires recorded evidence. **PARTIAL** means evidence exists with verification still due. **DECISION REQUIRED** means a proposed design or public contract requires a recorded disposition. **TODO** covers pending implementation or verification. An instructor verdict establishes history at `2364f59`. A local observation is labeled P00 and uses the identical tree at `6ea04c1`. All open rows await a remediation commit. Record it with the verifying evidence when the row closes.

## Baseline and historical guarantees

| ID | Report reference | Category | Priority | Owner | Status | Required action and acceptance | Evidence, files and dependencies | Commit |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| EF-001 | §§1, 4, 8, Appendix A | Provenance | Gate | P00 | DONE | Establish graded and current identities, exact file differences, environment and locked gate results. | [P00 commands](final-baseline.md#locked-baseline-commands) and [provenance](final-baseline.md#provenance-and-environment). | `2364f59`, `6ea04c1` |
| EF-002 | §§4–5, Appendix A | LOC | Gate | P00 | DONE | Count production and tests separately and sum exactly the 22 classified files, removing the 49-line sort-merge implementation and helpers. Explain historical classification differences. | [Per-file P00 cloc and reconciliation](final-baseline.md#algorithmic-core-count). | `2364f59`, `6ea04c1` |
| EF-003 | §§8, 12, 15, Appendix B H6/H7 | Reproduction | Gate | P00 | DONE | Execute supplied cases in isolation, inspect exact exceptions and clean controls, and leave baseline code and tests untouched. | [P00 reproduction](final-baseline.md#confirmed-defects). Fixes tracked in EF-016–EF-028. | `2364f59`, `6ea04c1` |
| EF-004 | §§1–17, Appendices A–D | Inventory | Gate | P00 | DONE | Trace every section and appendix to a disposition, patch and acceptance check, with 68 distinct sabotage records and source availability. | [Report coverage](#report-coverage) and [sabotage ledger](#instructor-sabotage-ledger). | Audit baseline `2364f59`. Tracker pending commit |
| EF-005 | §§1–3, 16, Bug 1/H1 | Correctness | High | P10 | DONE | Preserve group-local nested reductions and windows inside `agg` and `over`. Recheck interleaved, empty, all-null, singleton and expression-key cases against independent expectations. | Instructor fixed. `test_groupby.py::test_h1_nested_reduction_inside_agg_is_computed_per_group`, `test_window.py::test_h1_window_inside_over_restarts_in_each_group`. Depends on EF-010, EF-026. **P10:** Fresh `audit/h_review.py` H1 checks (interleaved, all-null, singleton, empty and expression-key groups; nested reductions and windows in `agg`/`over`; lazy parity) pass; named `test_h1_*` pass in final dev and CI runs. Historical G01 variants, G09/G10 and S12/S36/S37/S46 detected (PP1). [P10 audit](final-adversarial-audit.md). | Baseline `2364f59`. P10 pending human-reviewed commit |
| EF-006 | §§1–3, 16, Bug 2/H3 | Correctness | High | P10 | DONE | Preserve new-file umask and mode of replaced regular files in both writers, with symlink and temporary-file privacy controls. | Instructor fixed. `atomic_write`, `test_mf_format.py::test_h3_written_file_gets_ordinary_permissions`, `test_csv_writer.py`. See S24–26, EF-048–EF-050. **P10:** Fresh H3 checks for both writers (umask 027 → 0o640, kept replacement mode 0o604, symlink path replaced and target untouched, no temporaries) pass. S24, S25, S26 and the six `MS-atomic-*` faults detected in targeted and full replay. [P10 audit](final-adversarial-audit.md). | Baseline `2364f59`. P10 pending human-reviewed commit |
| EF-007 | §§1–3, 16, Bug 3/H2 | Correctness | High | P10 | DONE | Preserve order-independent final Int64 sum bounds and unchecked partial totals where specified. Recheck permutations, contextual reductions and genuine final overflow. | Instructor fixed. `test_reduction_contract.py::test_h2_integer_sum_does_not_depend_on_row_order`, `test_groupby.py::test_group_sum_checks_only_the_final_total`. See S08, S50, EF-011, EF-069. **P10:** Fresh H2 checks (four permutations of ±2^62 in Series/select/agg/over, contextual cancellation, genuine final overflow) pass. The numeric campaign compared 19,644 Int64 results (627 genuine overflows, 1,002 in-range cancellations) with Python `int`. S08, S50 and G-faults detected. [P10 audit](final-adversarial-audit.md). | Baseline `2364f59`. P10 pending human-reviewed commit |
| EF-008 | §§1–3, 16, Bug 4/H4 | Correctness | High | P10 | DONE | Preserve Boolean comparisons and extrema across Series, expressions, sort, groups and windows, including incompatible numeric operands and nulls. | Instructor fixed. `test_window.py::test_h4_boolean_extrema_follow_the_sort_order`, `test_h4_boolean_comparison_follows_the_sort_order`. See S57, S65, EF-011, EF-029. **P10:** Fresh H4 checks across Series, sort, comparison, groups, `cum_max` and `rolling_min`, plus the Boolean/Int64 rejection, pass. S57 (58 targeted failures) and S65 detected. [P10 audit](final-adversarial-audit.md). | Baseline `2364f59`. P10 pending human-reviewed commit |
| EF-009 | §§1–3, 12, 16, Bug 5/H5 | Correctness | High | P10 | DONE | Preserve Series and DataFrame rejection of text scalars and unordered containers, including empty inputs, set-like types and explicit dtype/schema. | Instructor fixed. `test_frame.py::test_h5_constructors_reject_unordered_or_text_values`. See S43, S56, S66, S68, EF-046–EF-047. **P10:** Fresh H5 checks reject str, bytes, set, frozenset and empty set-like inputs with explicit dtype or schema, with mappings accepted as ordered keys (design §4.4). S43, S56, S66 and S68 detected. [P10 audit](final-adversarial-audit.md). | Baseline `2364f59`. P10 pending human-reviewed commit |
| EF-010 | §§2–3, 6, 15, Cluster A | Architecture | High | P10 | DONE | Retain explicit `Partition`, row-local fast path and per-group evaluation of contextual expressions, with group identity and scatter order preserved. | Instructor fixed with EF-023–EF-027 outstanding. `evaluate_grouped`, `Partition`, `test_grouped_context.py::test_evaluation_contexts_agree`, independent models in EF-037. **P10:** `Partition`, the row-local fast path and per-group evaluation are unchanged. Fresh fault P10-F15 (contextual path rescans every row per group, outputs unchanged) **survived** the original suite. New `test_instruction_growth.py::test_contextual_group_instruction_growth[agg|over]` detects F15 (3.262×) and its window sibling F15b (3.295×); clean 1.999×. No production change. [P10 audit](final-adversarial-audit.md). | Baseline `2364f59`. P10 pending human-reviewed commit |
| EF-011 | §§2–3, 5–6, Cluster B | Architecture | High | P10 | DONE | Keep shared `ReductionSpec` semantics for result dtype, legality, empty input, NaN, ties and overflow in Series, select, agg, over, cumulative, rolling and lazy inference. | Instructor fixed. `kernels/aggregate.py`, `test_reduction_contract.py` PP2/PP3. Verify with EF-029, EF-069–EF-070. **P10:** One `ReductionSpec` registry serves Series, select, agg/over, cumulative/rolling and both schema inferencers (call sites in the audit §8). S03, S08, S11, S12, S18, S39 (rev2), S40, S50, S65 and G02–G04 detected. The exact numeric campaign (36,320 Float64 and 9,452 moment comparisons) agrees with `Fraction`. [P10 audit](final-adversarial-audit.md). | Baseline `2364f59`. P10 pending human-reviewed commit |
| EF-012 | §§2, 6–7, Cluster C | Architecture | High | P10 | DONE | Preserve typed storage access, invariant checks in tests, and correct distinction between corrupt MF1, filesystem errors and unrelated internal exceptions. | Instructor fixed. `column.py`, `io/mf_format.py`, `test_column.py`, `test_checksum_valid_storage_corruption`. See EF-058, EF-064, S07. **P10:** Typed accessors raise `InvariantViolation`, and tests run with `DEBUG_INVARIANTS`. `mf_format.py` has no `except` clause. 62 checksum-valid structural corruptions raised `CorruptedFileError` with peak allocation ≤ 4 KB. S07, G08, D10, D11 and the MF1 survivor faults detected. [P10 audit](final-adversarial-audit.md). | Baseline `2364f59`. P10 pending human-reviewed commit |
| EF-013 | §§2–3, 5, 8–10, 16 | Scope | Gate | P10 | DONE | Preserve CSV, partitioned windows and lazy scope, PP1–PP6, independent format checks and the tested deviations register. Check current contracts and documented benchmark/POSIX exclusions. | Instructor scope accepted. `design-doc.md` §§3, 7.3, 8.7, 10–12. `test_oracle_deviations.py`, `test_dataframe_oracles.py`, `test_csv_io.py`, `test_partitioned_window.py`, `test_lazy_pushdown.py`. See EF-028, EF-072–EF-077. **P10:** Scope unchanged. CSV, partitioned windows (52,000 DuckDB window comparisons), lazy execution (8,000 pipelines, Polars) and the deviation register were exercised. One new Polars zero-sign quirk was found and recorded as oracle-side (C1). Benchmark/POSIX exclusions unchanged. [P10 audit](final-adversarial-audit.md). | Baseline `2364f59`. P10 pending human-reviewed commit |
| EF-014 | §§2–3, 13, midterm mutant groups 1–10 | Regression | High | P10 | DONE | Preserve tests for midterm gaps. Match extant changes or exercise the historical semantic fault through redesigned paths. Document inapplicable IDs and why. | Instructor fixed. `final-mutation-audit.md` and `injected-bugs.md` historical gap catalog. Depends on EF-084. **P10:** All 18 midterm IDs detected in targeted and full replay: S01/S15 exact midterm diffs, 16 adapted. The instructor's final rewrites of IDs 1–18 are unavailable, as disclosed. [P10 audit](final-adversarial-audit.md). | Historical `ccc3d25`, `276fd03`. Graded `2364f59`. P10 pending human-reviewed commit |
| EF-015 | §§3, 8, 11, suppressions/early returns | Test quality | Medium | P07 | DONE | Review targeted ignores, no-match exception checks and early returns. Preserve deliberate wrong-type inputs, frozen-dataclass tests, and guards with real assertions. Correct any path that avoids its intended check. | Current counts: 4 production ignores (`Expr.__eq__/__ne__`, `Series.__eq__/__ne__` `[override]`, required for operator-returning comparisons), 62 test ignores (45 `arg-type` and 15 others for deliberately invalid runtime input or frozen-dataclass assignment), 2 lint suppressions (`E711`/`E712` for intentional `== None`/`== True` expression syntax). `warn_unused_ignores = true` proves none is redundant. One ignore hid a test typing gap (`test_with_children_reuses_unchanged_nodes`), removed by narrowing with `Binary`. One new deliberate ignore covers the `physical_column` assignment, so the test total stays 62. Nine test early returns were reviewed. Eight return after a complete assertion of an alternative outcome. `test_arbitrary_bytes_give_a_frame_or_documented_error` returned on `ComputeError` with no check: it now requires the exact `invalid UTF-8 at byte N` message for undecodable input and a documented message family otherwise. All five outcome branches are reached (scratch reach count), and manual fault F7 is detected. [P07 evidence](#p07-verification) | Pending human-reviewed commit |
## Correctness and lazy optimizer safety

For H6, compare class, message, phase and input snapshot. For H7, validate schema before aggregate computation in both expression orders, with the same eager and lazy outcomes. The [P00 case tables](final-baseline.md#confirmed-defects) distinguish failures from passing controls.

| ID | Report reference | Category | Priority | Owner | Status | Required action and acceptance | Evidence, files and dependencies | Commit |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| EF-016 | §§12, 15, H6 drop | Correctness | Critical | P01 | DONE | Defer invalid drop names through schema derivation and projection requirements. Test list, set, dict with and without suffix projection and select/filter/with-columns prefixes. | Schema and requirement code reject invalid Drop metadata before hashing. `test_unhashable_column_names_are_checked_at_collection`, `test_invalid_names_are_deferred_after_valid_prefixes`, `test_invalid_drop_keeps_safe_prefix_optimized_and_sibling_unchanged`. Drop schema and union faults detected. [P01 records](#p01-verification). | Pending human-reviewed commit |
| EF-017 | §§12, 15, H6 rename | Correctness | Critical | P01 | DONE | Defer invalid rename targets before they enter dictionary/set operations. Test reachable list, set, dict values, prefixes and projection suffixes, plus invalid mapping keys that Python permits. | Schema derivation and requirement analysis hash only validated rename names. Execution checks malformed source keys in eager order before rebuilding the mapping. `test_rename_validates_mapping_keys_at_collection`, `test_rename_does_not_rehash_an_invalid_mapping_key`. All three rename faults detected. [P01 records](#p01-verification). | Pending human-reviewed commit |
| EF-018 | §§12, 15, H6 unique | Correctness | Critical | P01 | DONE | Preserve eager error for invalid nested subset names in `unique` under projection pruning. Test a bad subset item of each unhashable kind. | Unique requires the entire input for an invalid subset. `test_unhashable_column_names_are_checked_at_collection[unique-before-projection]` and `test_later_projection_preserves_invalid_name_elements` passed. Subset-union fault detected. [P01 records](#p01-verification). | Pending human-reviewed commit |
| EF-019 | §§12, 15, H6 drop_nulls | Correctness | Critical | P01 | DONE | Preserve eager error for invalid nested subset names in `drop_nulls`, including after a later projection and with applicable prefixes. | DropNulls uses the same guarded subset requirement. `test_unhashable_column_names_are_checked_at_collection[drop-nulls-before-projection]` and `test_later_projection_preserves_invalid_name_elements` passed. Subset-union fault detected. [P01 records](#p01-verification). | Pending human-reviewed commit |
| EF-020 | §§1, 8, 12, 15, H6 failed cast | Error precedence | Critical | P01 | DONE | Preserve earlier cast errors through invalid drop, rename, unique and drop_nulls. Extend to earlier overflow and empty or typed frames where applicable. Verify build/explain behavior and exact first-error parity. | Invalid metadata stays deferred behind earlier failed casts, overflow and lookup errors. `test_invalid_column_names_do_not_hide_a_failed_cast`, `test_invalid_name_metadata_preserves_first_error`, and binary branch controls passed. Conversion and hashing faults displaced the intended earlier errors. [P01 records](#p01-verification). | Pending human-reviewed commit |
| EF-021 | §§6, 12, 15, H6 StrEnum | Error precedence | Critical | P01 | DONE | Make name handling conservative for `select`, `with_columns` and `group_by().agg()`. Each preserves earlier cast failure and agrees on a valid input without upstream failure. Add custom str subclass and applicable other name-taking methods. | Output derivation and dependencies reject subclasses before conversion or hashing. WithColumns preserves an invalid operation and sort retains its full input. `test_string_subclass_operands_are_deferred` passed. Conversion, dependency hashing and wrong-prune faults detected. Name policy remains EF-052. [P01 records](#p01-verification). | Pending human-reviewed commit |
| EF-022 | §§6, 8–10, 12, 15, H6 negative matrix | Regression | Critical | P01 | DONE | Cover remaining wrong-name forms, unknown/duplicate names and all reachable public lazy entry points. Keep documented builder-time structural checks and collect-time name errors. Prove valid folding, merging and pushdown continue. | Structural checks, mixed/unknown/duplicate names, join keys, explain hooks and branch immutability verified. `test_generated_name_metadata_plans_match_eager` passed in dev and CI profiles. Explain-hook fault detected. Valid optimizer tests and cache control passed. See EF-028, EF-032. [P01 records](#p01-verification). | Pending human-reviewed commit |
| EF-023 | §§1, 8, 12, 15, H7 type/overflow | Error precedence | Critical | P02 | DONE | Report the numeric-operand schema error for contextual String `cum_sum().max()` or row-local String `sum()` before operand multiplication overflow, in both expression orders. | Strict traversal checks cumulative and ordinary sum types before multiplication. Both orders and three execution modes passed in `test_group_schema_errors_precede_operand_computation`. Late, local-only and unchecked-sum faults failed. [P02 records](#p02-verification). | Pending human-reviewed commit |
| EF-024 | §§12, 15, H7 missing/overflow | Error precedence | Critical | P02 | DONE | Report `ColumnNotFoundError` for the unknown operand before data-dependent addition overflow in either order, including nested sibling failures. | Every reference is checked while traversing the operand tree. Both orders and sibling subtrees passed in `test_group_schema_errors_precede_operand_computation` and `test_group_schema_error_in_sibling_subtree`. First-only, missing-name and omitted-branch faults failed. [P02 records](#p02-verification). | Pending human-reviewed commit |
| EF-025 | §§12, 15, H7 type/cast | Error precedence | Critical | P02 | DONE | Report schema/type failure before a data-dependent String-to-Int64 cast failure in either order. Preserve cast errors on valid schema and forbidden-cast error categories. | The schema pass checks cast legality independently of parsing values. A forbidden cast retains ComputeError after independent schema errors. Cast/type orders and `test_forbidden_group_cast_preserves_compute_error` passed. Local-only and forbidden-cast faults failed. [P02 records](#p02-verification). | Pending human-reviewed commit |
| EF-026 | §§6, 8, 12, 15, H7 design cause | Correctness | Critical | P02 | DONE | Validate all aggregate roots, names, duplicates, nested-over legality and recursive dtype rules before data-dependent aggregate operands. Verify data-independent metadata checks, same-priority ordering, key semantics, typed empties, and valid nested/windows across group shapes. | Recursive validation, nesting, deterministic traversal and all node families are implemented. `test_group_operand_metadata_matches_execution`, sibling and generated tests passed. Rank and nested-over faults failed. The approved scalar diagnostic is identical for null and non-null String reductions in all three grouped modes. A separate 40-case probe covers Boolean, Categorical, select and over. [P02 records](#p02-verification). | Pending human-reviewed commit |
| EF-027 | §15, H7 throwaway change | Performance | Critical | P02 | DONE | Preserve one evaluation of each real key/row-local operand and avoid validation by zero-row data execution. Keep valid scalar contexts and final reduction overflow controls. | The metadata phase accepts only dtypes and trees. `test_invalid_group_schemas_do_not_access_operands`, `test_key_and_operand_evaluation`, the zero-row control and linear update counters passed. Substituting empty evaluation raised false Int64 overflow on nonempty groups. [P02 records](#p02-verification). | Pending human-reviewed commit |
| EF-028 | §§8, 11–12, API negative matrix | Regression | High | P10 | DONE | Preserve the 26 previously missing negative cells and new CSV, lazy and non-row-local group/over coverage. Check class/message and unchanged logical rows, schema and physical storage on supplied inputs. | Instructor named tests, S64–S68. P00 confirmed snapshots for the H6/H7 probe. `tests/helpers.py::assert_fails`, `frame_snapshot`, `test_regressions.py`. See EF-016–EF-027, EF-066. **P10:** Fresh `audit/negative_audit.py`: 46 invalid calls with documented class and message prefix, inputs unchanged under an independent physical snapshot, and eager/plain/optimized parity. All pass. S64–S68 detected. [P10 audit](final-adversarial-audit.md). | Baseline `2364f59`. P10 pending human-reviewed commit |
| EF-029 | §§9, 14, 17, Appendix B S58 | Type consistency | High | P03 | DONE | Compare all six comparisons across 25 ordered pairs of Int64, Float64, Boolean, String and Categorical, with independent legality and String/Categorical compatibility. Include scalar orientation, typed nulls, empty and populated frames. | `test_comparison_contract` runs all 150 ordered cases, with scalar, typed-null, empty and IEEE evidence in the companion tests. S58 reproduced error loss in optimized select pruning. [P03 records](#p03-verification). | Pending human-reviewed commit |
| EF-030 | §§6, 9, 14, 17, operator matrix | Type consistency | High | P03 | DONE | Extend independent kernel/schema agreement to arithmetic, Boolean logic, unary operators, cast, fill, all reductions and windows where applicable. Treat unknown inference distinctly from invalid expressions and verify non-None totality claims on adversarial values. | Independent arithmetic, Kleene, unary, cast, fill, reduction and window contracts cover known result dtypes and adverse totality checks. Grouped and folded metadata agree on audited fixtures. [P03 records](#p03-verification). | Pending human-reviewed commit |
| EF-031 | §§9, 14, 17, S58 projection seam | Optimizer | High | P03 | DONE | Preserve failing expressions through unused select/with-columns outputs, filter barriers and reordered operations. Compare successful schema, order, values and exact first errors across eager, plain and optimized. Keep variable-width and zero-column cases. | Exact eager, plain and optimized outcomes cover unused outputs, first errors, filter barriers, zero columns and variable-width materialization. Safe comparison pruning and movement remain exercised. [P03 records](#p03-verification). | Pending human-reviewed commit |
| EF-032 | §9, `test_safe_filters_are_combined` | Oracle independence | High | P03 | DONE | Derive expected merged plan structure independently of production folding while preserving hand-checked rows. Show intended positive merge and negative barrier detection. | All 18 positive cases in `test_safe_filters_are_combined` use authored merged predicates, preserve their expected rows and verify plan shape. The isolated OR merge was detected. [P03 records](#p03-verification). | Pending human-reviewed commit |

## Cost and independent test coverage

| ID | Report reference | Category | Priority | Owner | Status | Required action and acceptance | Evidence, files and dependencies | Commit |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| EF-033 | §§2, 9, 14, 16–17, S59–61 | Complexity | High | P04 | DONE | Measure whole-path CPython instructions at growing sizes. Include generator/comprehension work, growing join input, window and group cardinality, correct outputs, monitoring cleanup and coverage compatibility. Verify S59–61 fail the bound and S55 remains a positive control. See EF-094–EF-096 for separate cost gates. | `test_instruction_growth.py` checks join, partition, grouped aggregation, rolling, stable sort, unique and CSV at two sizes. The 22 counts matched with CPython monitoring and branch coverage active. [P04 evidence](#p04-verification). | Pending human-reviewed commit |
| EF-094 | §§9, 14, 17, S59 post-lookup rescan | Complexity | High | P04 | DONE | Scale both join inputs while keeping output linear in input size. Demonstrate the added full right rescan fails the whole-call work bound with unchanged left-major pair order. | Both inputs double and ordered output grows from 2,000 to 4,000 pairs. S59 raised instruction growth to 3.860× for pairs and 3.443× for public join while the original key counter passed. [Replay](#instructor-replay). | Pending human-reviewed commit |
| EF-095 | §§9, 14, 17, S60 per-row window rescan | Complexity | High | P04 | DONE | Scale the rolling window with n and test exact emitted sums. Demonstrate the scan fails the whole-path bound despite unchanged accumulator update counts. | Width grows from 250 to 500 with n. S60 preserved the expected rolling sums and four old update-count cases while raising the instruction ratio to 3.907×. [Replay](#instructor-replay). | Pending human-reviewed commit |
| EF-096 | §§9, 14, 17, S61 per-row groups rescan | Complexity | High | P04 | DONE | Scale the distinct group count with n and check group order and membership. Demonstrate the added group scan fails the work bound while key comparison checks still pass. | Groups grow from 100 to 200. S61 preserved partition membership, first rows and grouped values. Instruction growth was 3.174× for partition and 2.835× for grouped aggregation while both narrow counters passed. [Replay](#instructor-replay). | Pending human-reviewed commit |
| EF-034 | §§9, 14, 16–17, C-level blind spots | Complexity | High | P04 | DONE | Document what line/instruction events miss and retain lower-level counters where useful. Show distinct methods detect C-level list copying and membership with the same results. | The six replays separate Python scans, native membership and native copying. S53 and S54 stayed near 2× in the supplementary instruction gates and failed their dedicated checks. [P04 evidence](#p04-verification). | Pending human-reviewed commit |
| EF-035 | §§1, 9, 14, 17, Appendix B S53 | Complexity | High | P04 | DONE | Add opt-in CSV runtime growth check with fixed width, independent result checks, files prepared outside timing, repeated samples and recorded conditions. Show clean linear-like vs S53 quadratic-like growth. | The opt-in 40,000/160,000-row CSV gate passed at 4.119×. Paired clean/faulted ratios were 3.585× and 16.944× with independently verified whole outputs. [Raw samples and command](#opt-in-csv-timing). | Pending human-reviewed commit |
| EF-036 | §§1, 9, 14, 16–17, Appendix B S54 | Complexity | High | P04 | DONE | Count normalized key comparisons as distinct cardinality grows. Preserve first-row order and null/NaN/zero semantics for applicable unique/count paths. Define expected O(nk) key work and materialization costs, then show S54 fails. | Normalized single-key comparisons grew from 500 to 1,000 on clean unique and separate n_unique paths. S54 raised unique comparisons to 250,000 and 1,000,000 with correct output. Composite normalization also verified. [Replay](#instructor-replay). | Pending human-reviewed commit |
| EF-037 | §§2, 9–10, 17, `tree_cases` and grouped oracle | Oracle independence | High | P05 | DONE | Add independently translated contextual generated expressions for aggregate, shift, cumulative, rolling, rank, over and nested compositions. Check interleaved keys, nulls, empties and shape against Polars or a standalone context model. Preserve PP1 as a separate equivalence check. | `tests/contextual.py` generates typed neutral trees from a test-side contract table and translates them to MiniFrame and to Polars. `tests/contextual_reference.py` evaluates them per context with plain group lists and sliced windows. `test_contextual_oracles.py` checks select, with_columns and agg in eager, plain and optimized modes, the six report forms and 11 nested forms. `tree_cases`, PP4 and PP1 are unchanged. All eight independent faults were detected by the new module. F2, F3, F4 and F6 passed PP1 in all three runs, and F5 passed PP1 in one of three runs. F1, F7 and F8 failed PP1. [P05 evidence](#p05-verification). | Pending human-reviewed commit |
| EF-038 | §§2, 10, generator reach | Randomized testing | High | P05 | DONE | Measure context/operator, depth, dtype, group/key and effective window reach on diagnostic seeds. Preserve normal randomness, shrinking and rare-case examples. | `tests/contextual_reach.py` samples the property's own strategy 2,000 times on seeds 20261209–20261212. The initial gaps were fixed structurally. In the final diagnostic a window drops a row in 45.6% of the 160 rolling trees, over appears in 24.2% of trees and 47.0% of trees reach Polars with a contextual node. The dev and ci profiles are unchanged. [P05 reach](#generator-reach). | Pending human-reviewed commit |
| EF-039 | §3, `test_float_identity_and_numeric_limits` | Test traceability | High | P05 | DONE | Confirm every former cast assertion still holds, including physical Float64 identity, exact Int64 round-trip limits and negative-zero-to-int conversion. | All six assertions of `c74832d:tests/test_cast.py:84–94` map to the three current tests with identical inputs. The removed `check_invariants()` calls are covered by the suite-wide `DEBUG_INVARIANTS`. Ownership is stronger in `test_conversion_matrix_and_ownership`. Nothing needed restoring. [Trace](#historical-test-traceability). | Original `c74832d`. Pending human-reviewed commit |
| EF-040 | §3, `test_ieee_and_strict_cast` | Test traceability | High | P05 | DONE | Verify preservation of NaN equality/inequality, signed-zero ordering, null predicate, scalar 0/0 and strict String-to-Int64 projection. | All six assertions of `c74832d:tests/test_eval.py:228–241` map to the same inputs in four `test_float_comparisons_follow_ieee` cases, `test_zero_divided_by_zero_is_a_nan_scalar` and `test_string_cast_to_int64_parses_each_value`. The 0/0 check now also requires a Scalar. Nothing needed restoring. [Trace](#historical-test-traceability). | Original `c74832d`. Pending human-reviewed commit |
| EF-041 | §3, `test_over_all_reductions` | Test traceability | High | P05 | DONE | Verify all eleven partitioned reductions, typed empties, aliases, composite NaN/zero keys, computed null key and unchanged inputs. Keep independent expected group values and check whether expected values need decoupling from Series reads. | All 11 reductions, the typed empty frame, composite NaN/±0/Categorical keys and the computed null key are preserved. Expected values had been read back through `df[...].to_list()`. They now come from the literal inputs again. Snapshot checks now cover both tests, and the output name `out` is asserted. [Trace](#historical-test-traceability). | Original `c74832d`. Pending human-reviewed commit |
| EF-042 | §3, `test_checksums_footer_and_extra_bytes` | Test traceability | High | P05 | DONE | Confirm header/value/validity CRC, trailer, two extra-byte placements and CRC on empty buffers still reach the intended corruption checks. | All seven historical corruptions keep their offsets and exact messages. The current replacements only reached `_decode_mf`, while the original used `read_mf(path)`. `test_public_reader_rejects_checksum_footer_and_size_corruption` restores the public file-path route for all seven. [Trace](#historical-test-traceability). | Original `c74832d`. Pending human-reviewed commit |
| EF-043 | §§1, 13, 17, Appendix D mutant 30 | Mutation gap | High | P05 | DONE | Test valid-only equality with `null_equal=False` and null-only inequality, plus mixed/empty/NaN/zero and DataFrame delegation where applicable. Prove both decisive cases pass clean and detect the exact Appendix D change. | Two separate decisive tests, a null-flag matrix across five dtypes, metadata mismatches and `DataFrame.equals` delegation were added. Production was not changed. Manual replay of the exact change: clean 23 passed. Each decisive test failed on its own assertion (exit 1), and 7 matrix cases failed. This is not a mutation campaign and not a new mutation score. [Replay](#appendix-d-manual-replay). | Pending human-reviewed commit |

## API decisions

The twelve numbered §6 cases below each require a documented choice and tests at the applicable entry points. The current behavior and plan proposals are decision inputs.

| ID | Report reference | Category | Priority | Owner | Status | Required action and acceptance | Evidence, files and dependencies | Commit |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| EF-044 | §6 decision 1, Float64 `fill_null(1)` | API | Medium | P06 | DONE | Decide strict replacement typing or coercion explicitly. Pin `1` versus `1.0` with and without nulls, across eager and lazy expressions. Update the Polars deviation if needed. | Decision: keep strict exact-type replacement and use `1.0`. Behavior was already strict and is unchanged, with no production change. `test_float_fill_requires_a_float_replacement` covers nullable, null-free and typed-empty frames through select, with_columns, agg, over, `Series.fill_null` and an unused lazy fill in both modes. `test_float_fill_accepts_floats_and_null` and the new `deviation-19-strict-fill-replacement` check Polars, pandas and DuckDB, which all return 1.0. Documented in design 4.5, 5.2 and 12 and the README. Manual fault F4 was detected. [P06 evidence](#p06-verification). | Pending human-reviewed commit |
| EF-045 | §6 decision 2, empty projection | API | Medium | P06 | DONE | Define zero-width projection height compared with zero-column construction. Verify shape, equality and subsequent operations through eager/plain/optimized. | Decision: a frame stores its height independently of its columns. `select()` gives `(height, 0)`, and the empty constructors give `(0, 0)`. Behavior was already correct, with no production change. `test_frames_without_columns_keep_independent_heights` and `test_zero_column_results_keep_their_height_in_every_mode` (projection pruning, filter, drop-all, typed-empty) join the existing `test_zero_columns`, the lazy zero-column tests and MF1 `(5, 0)` round-trips. Documented in design 4.6 and the README. Manual fault F5 was detected. [P06 evidence](#p06-verification). | Pending human-reviewed commit |
| EF-046 | §6 decision 3, array-like column input | API | Medium | P06 | DONE | Document ordered iterable requirements and supported scalar types or specify deliberate coercion. Test pandas Python scalar input and NumPy scalars in explicit and inferred dtype paths without adding runtime deps. | Decision: accept ordered iterables of exact built-in cells and never convert. Behavior was already correct, with no production change. Tests: `test_array_likes_that_yield_built_in_scalars_are_accepted` (pandas and `.tolist()`), `test_array_likes_that_yield_foreign_scalars_are_rejected` (NumPy int64, float64, bool, str_ and nullable pandas, with both messages), `test_pandas_missing_floats_arrive_as_nan_not_null` and `test_constructors_do_not_convert_foreign_scalars` (all conversion hooks raise). pandas and NumPy are test-only and already locked. Documented in design 4.4 and the README. [P06 evidence](#p06-verification). | Pending human-reviewed commit |
| EF-047 | §6 decision 4, 2-D `memoryview` | API | Medium | P06 | DONE | Define and test public rejection/category before iteration for multidimensional views, preserving supported one-dimensional inputs. Test Series and DataFrame with explicit and inferred schema. | Changed: `series.build_column` raises `TypeError("expected a sequence")` for `ndim != 1` before iterating. Previously 2-D and 3-D views raised `NotImplementedError`, and 0-D views failed only during iteration. `test_constructors_reject_memoryviews_that_are_not_one_dimensional` (2-D, 3-D, empty 2-D, 0-D) failed 16 times at baseline and now passes 16. `test_constructors_accept_one_dimensional_memoryviews` (bytes, strided, q, d, ?) and the empty-view test are controls. Documented in the Series docstring and design 4.4 and 4.10. Manual fault F1 was detected. [P06 evidence](#p06-verification). | Pending human-reviewed commit |
| EF-048 | §6 decision 5, mode-0444 target | Filesystem | Medium | P06 | DONE | Specify atomic replacement of a read-only file in a writable POSIX directory and resulting mode. Verify both formats and unchanged destination after injected failure. | Decision: keep atomic replacement through a same-directory temporary file. Directory permissions govern it, and the 0444 mode is kept. Behavior was already correct, with no production change. `test_read_only_destination_is_replaced_not_written_in_place` shows a hard link keeps the old bytes. `test_failed_write_keeps_read_only_destination` covers write, flush, permission and replace failures, checking bytes, the 0444 mode and the absence of temporary files. H3 and PP5 permission tests pass. Documented in design 4.9, 8.6 and 9.1 and the README. [P06 evidence](#p06-verification). | Pending human-reviewed commit |
| EF-049 | §6 decision 6, unwritable directory | Filesystem | Medium | P06 | DONE | Decide whether to surface the destination in `PermissionError`. Preserve subclass, errno, causal details and cleanup. Validate deterministic injection and applicable unprivileged POSIX behavior for both writers. | Changed: `_atomic.atomic_write` rebuilds a `PermissionError` that has an errno, from temporary creation or `os.replace`, with the requested `filename`, the same errno and strerror, and the original as `__cause__`. Cleanup runs first. Other errors keep their identity. `test_destination_permission_error_names_the_requested_path` (EACCES and EPERM × create and replace × new and existing × both formats) failed 16 at baseline. The real 0555-directory test ran unprivileged: 4 failed at baseline and pass now. Cleanup tests failed 6 at baseline. The unrelated-error and chunk-production controls pass in both states. Documented in design 4.9 and 8.6 and the README. Manual fault F6 was detected. [P06 evidence](#p06-verification). | Pending human-reviewed commit |
| EF-050 | §6 decision 7, empty output path | Filesystem | Medium | P06 | DONE | Specify behavior before temporary-file creation, category/filename and side effects. Test writers and applicable readers consistently. | Changed: `atomic_write` raises `FileNotFoundError(ENOENT, strerror, "")` before any filesystem access, after the remaining argument checks. Readers already produced the same error from `open`. `test_empty_output_path_is_rejected_before_touching_the_filesystem` (str and PathLike × both formats, with `_replaced_mode`, temporary creation and `os.replace` instrumented) failed 4 at baseline. Controls cover readers, argument-error order, a `" "` file and `Path("")` meaning `"."`. Documented in design 4.9 and 4.10 and the README. Manual fault F7 was detected. [P06 evidence](#p06-verification). | Pending human-reviewed commit |
| EF-051 | §6 decision 8, eager select order | API | Medium | P06 | DONE | Record and test left-to-right behavior or explicitly justify a contract change. Pin both orders of data and schema failures independently of agg semantics. | Decision: keep left-to-right select and with_columns, distinct from agg's schema-first validation. Behavior was already correct, with no production change. `test_projection_reports_the_first_failure_from_left_to_right` covers the Bug 7 overflow and String sum, cast and unknown column, and scalar overflow and String arithmetic, in both orders, eager and both lazy modes, including unused outputs. `test_agg_checks_every_schema_before_any_data` is the control, and all 17 H6/H7 extracts pass. Documented in the `select` docstring, design 4.6 and the README. [P06 evidence](#p06-verification). | Pending human-reviewed commit |
| EF-052 | §6 decision 9, str subclass names and cells | API | Medium | P06 | DONE | Decide exact str or subclass acceptance explicitly for frame names, Series labels and String cells. Preserve consistent error wording and timing across constructors, lookup, `col`, eager/lazy operations and both lazy modes. | Decision: exact built-in `str` for every name and text cell. Changed: `Series` names now use the exact type. A subclass raises `SchemaError("Series name must be a built-in str")`, and non-strings keep `Series name must be a string`. The 4 baseline failures now pass. Frame names keep `column name must be a string`. `test_frame_names_must_be_built_in_strings` covers 16 entry points × StrEnum, plain, hooked and unhashable subclasses without hashing. `test_text_cells_must_be_built_in_strings` and `test_every_valid_series_name_is_a_valid_column_name` were added. P01 lazy tests are unchanged and pass. Documented in design 4.4 and 4.6 and the README. Manual fault F3 was detected. [P06 evidence](#p06-verification). | Pending human-reviewed commit |
| EF-053 | §6 decision 10, iteration/membership/length | API | Medium | P06 | DONE | Define `list(df)`, iteration, membership and `len(df)` semantics explicitly and test them. Keep row, column and height access documented. | Changed: `DataFrame.__iter__ = None`, so iteration and `in` raise `TypeError` instead of falling back to `df[0]`. `len(df)` already raised. No `__len__` or membership semantics were added. `test_frames_are_not_row_or_column_sequences` covers iter, list, tuple, for, two kinds of `in`, len and reversed across 4 frame shapes. Its 24 baseline failures now pass. `test_frame_access_uses_explicit_rows_and_columns` keeps `df[0]` as a `SchemaError`, and `test_series_remain_iterable_sized_sequences` is a control. Documented in the DataFrame docstring, design 4.6 and 4.10 and the README. Manual fault F2 was detected. [P06 evidence](#p06-verification). | Pending human-reviewed commit |
| EF-054 | §6 decision 11, nonfinite explain literals | API | Medium | P06 | DONE | Define readable diagnostic rendering and test NaN, positive/negative infinity and typed literals without execution. | Changed: `lazy/explain._format_value` writes `float('nan')`, `float('inf')` and `float('-inf')` for literals and `fill_null`. `test_explain_writes_nonfinite_floats_unambiguously` (16 cases, both modes, 8 nonfinite red at baseline) and `test_explain_of_a_failing_query_with_nonfinite_values_runs_nothing` were added. Three folding fixtures were updated as the intended display change. Finite values, signed zeros, text `'nan'` and typed nulls are unchanged. Documented in design 4.8 as diagnostic text, not serialization, and the README. Manual fault F8 was detected. [P06 evidence](#p06-verification). | Pending human-reviewed commit |
| EF-055 | §6 decision 12, bad join other | API | Medium | P06 | DONE | Document and test both accepted entry-point types and exact invalid-operand error part of the builder/eager contract. | Decision: keep the distinct messages, because the accepted types differ. Behavior was already correct, with no production change. `test_eager_join_accepts_only_a_frame` covers six invalid operands plus a LazyFrame, and `test_lazy_join_rejects_other_operands_when_building` is checked at construction. `test_supported_join_operands_give_the_same_rows` covers DataFrame×DataFrame, LazyFrame×LazyFrame and LazyFrame×DataFrame with hand-written expected rows. Documented in design 4.6 and the README. [P06 evidence](#p06-verification). | Pending human-reviewed commit |
| EF-056 | §6 API, null markers | Documentation | Medium | P06 | DONE | Add exact reader-side round-trip rule using `schema=df.schema, null_values=(null_value,)`. Keep existing parameter spellings and quoted-cell semantics. | The `read_csv` docstring now states the rule and the one-versus-many difference, matching the `write_csv` docstring and the README. `test_documented_roundtrip_rule_restores_every_logical_value` covers null, text equal to the marker, empty string, Int64 minimum, Float64 −0.0 and inf, Boolean and Categorical. It also shows why both the schema and the marker are needed and checks both docstrings, and it failed at baseline on the reader docstring only. Parameters are unchanged. [P06 evidence](#p06-verification). | Pending human-reviewed commit |
| EF-057 | §6 API, potential LazyFrame schema | API | Medium | P06 | DONE | Record decision to defer or define a complete non-executing public contract. If exposed, establish window dtypes, invalid plan behavior, unknown dtype and schema validity semantics. | Decision: intentionally defer. No `LazyFrame.schema` or `columns` was added, because the optimizer's inference returns unknown types for windows and entries for plans that fail. A public contract would need kernel-equivalent window typing and an invalid-plan policy. `query.collect().schema` and `.columns` are the documented alternatives, and they execute the query. `test_collected_frames_give_the_schema_of_a_lazy_query` covers projection, grouped and window queries on rows and on empty frames. `test_lazy_frames_do_not_claim_a_schema_before_collection` covers an invalid plan. Documented in design 4.8 and 9.1 and the README. [P06 evidence](#p06-verification). | Pending human-reviewed commit |
| EF-058 | §§6–7, `InvariantViolation` | Architecture | Medium | P07 | DONE | Align exception location and export with design §4.10 or document an internal policy. Preserve class identity at relevant import paths, inheritance and MF1 corruption translation. | Decision: moved to `miniframe/errors.py`, exported as `miniframe.InvariantViolation`, still derived only from `Exception`. `column.py` and `mf_format.py` import it, and `miniframe.column.InvariantViolation` remains the same object for compatibility. MF1 translation and chaining are unchanged, and unrelated errors still propagate. New `test_errors.py` identity, bases and root-export tests. Existing reader/writer translation and `test_unexpected_validation_assertion_propagates` pass. Design 4.10 updated. Faults F1 and F2 detected. [P07 evidence](#p07-verification) | Pending human-reviewed commit |
## Architecture and test readability

| ID | Report reference | Category | Priority | Owner | Status | Required action and acceptance | Evidence, files and dependencies | Commit |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| EF-059 | §§6–7, 13 expr node classes | Module boundaries | Medium | P07 | DONE | Align cross-module AST class and alias naming. Avoid the `typing.Literal` collision and unintended root exports. Verify all walkers, conservative defaults and import graph. | The 13 node classes are now `ColumnRef`, `LiteralExpr`, `Binary`, `Unary`, `Fill`, `Cast`, `Alias`, `Aggregate`, `Rolling`, `Cumulative`, `Rank`, `Shift` and `Over`. The aliases `BinaryOp` and `Window` are imported outside `expr.py`. `_Arithmetic`, `_Comparison`, `_UnaryOp` and `_Operand` stay private. Consumers updated: `eval`, `expr_schema`, `frame`, `lazy/{schema,optimizer,explain}`, `test_expr`, `test_lazy_optimizer`. No collision with plan nodes or `typing.Literal`, no class name in a public message or explain text, and none in `__all__` (root-export test). Zero old names remain in active code. The dev suite was unchanged at 4,439 after the production rename. [P07 evidence](#p07-verification) | Pending human-reviewed commit |
| EF-060 | §7, shared `_distinct_key` | Module boundaries | Medium | P07 | DONE | Give cross-module normalization a suitable module-level name and update call sites and test patches. Retain consistent NaN/signed-zero grouping, joins, rank and distinct behavior. | `kernels.aggregate.distinct_key`, with a docstring, and its callers in `groupby`, `join`, `window` and `aggregate`. The algorithm is unchanged. The `test_complexity.py` patches use the new name and still observe positive counts within the established bounds (500/1,000 comparisons, growth 2.000). Fault F4 inlines the same normalization: semantic controls pass, and all four unique paths fail on zero counts. Replay of S36, S41, S44–S46, S54 and S61 needs the mechanical rename. [P07 evidence](#p07-verification) | Pending human-reviewed commit |
| EF-061 | §7, storage classes | Module boundaries | Medium | P07 | DONE | Align visibility and naming of the three storage types imported by MF1 without broadening the package API or changing typed access invariants. | `StringStorage`, `CategoricalStorage` and `Storage` in `column.py` and `mf_format.py`. Layout, validation and file format are unchanged. Not exported. Ruff reformatted only two call sites shortened by the rename. Column, MF1, ownership and round-trip suites pass. [P07 evidence](#p07-verification) | Pending human-reviewed commit |
| EF-062 | §7, CSV `build_column` | Module boundaries | Medium | P07 | DONE | Make the CSV-only helper module-private or give it a specific name and preserve the shared Series builder. Verify CSV and constructor suites. | `io/csv_io.py::_build_column`, with its one call site. `series.build_column` keeps its shared name for `frame.py`. No other consumer. CSV suites pass. [P07 evidence](#p07-verification) | Pending human-reviewed commit |
| EF-063 | §§6–7, cross-module underscore imports | Module boundaries | Medium | P07 | DONE | Audit remaining production private-name imports. Name intentionally shared symbols accordingly or record justified exceptions. Keep import cycles and package exports controlled. | AST audit of package imports and private attribute use. Renamed: AST nodes, `distinct_key`, storage types, `Column.concat`, `Column.null_mask`, `Bitmap.concat`. `DataFrame._check_rename_names` became module-level `frame.check_rename_names`, shared by eager and lazy rename. Migrated `frame.py` to `Series.physical_column`. Retained with rationale: `DataFrame._from_columns`/`_columns` in the CSV/MF1 readers and writers, and `Series._from_column` in `frame.py`. They are private members of public classes, and exposing them would widen the public API. The `io/_atomic.py` and `io/_path.py` modules are retained as named. Fresh isolated import of every module succeeds. Ruff and mypy are clean, `__all__` is unchanged except `InvariantViolation`, and the `DataFrame.lazy` local import is kept. [P07 evidence](#p07-verification) | Pending human-reviewed commit |
| EF-064 | §11, `Series._column` | Test interface | Medium | P07 | DONE | Choose a supported read-only accessor or justified inspection boundary. Migrate all three readers, preserve buffer identity/ownership checks and document that a returned Column may contain mutable buffers. | Decision: read-only `Series.physical_column` property returning the backing `Column` without a copy, with no setter or deleter. The docstring and design 4.4 state that it is not deep immutability. Migrated `tests/helpers.py::column_of`, `strategies.frame_snapshot`, `test_complexity.py` and the runtime benchmark. No other `Series._column` reads remain outside `series.py`. Four new `test_series.py` tests cover identity, layout, frame sharing, assignment/delete, a physical-only mutation seen by the snapshot, and non-mutating transformations. Faults F3 and F6 detected. The benchmark module was collected and type-checked, not run. [P07 evidence](#p07-verification) | Pending human-reviewed commit |
| EF-065 | §§2, 11, multi-phase tests | Readability | Medium | P07 | DONE | Split independent behaviors or name and annotate phases when sequence is the behavior. Verify maintained assertions and fixture state, including MF1 sequences. | AST detector (method and limits in evidence) on 735 current test functions: 92 candidates under the broadest rule, 75 or 67 under stricter rules. On the graded tree the same rules give 79/64/57 of 626, against the instructor's 60. Split four tests that mixed unrelated behaviours into nine. Six MF1 sequences got phase comments, and three were renamed to name their retry phase. Column and bitmap ownership sequences got comments. The others are single behaviours with derived observations, one contract across contexts, or one Hypothesis draw. [P07 evidence](#p07-verification) | Pending human-reviewed commit |
| EF-066 | §§11–12, `assert_fails` and snapshots | Test quality | Medium | P07 | DONE | Preserve exact exception class and text plus logical and physical input snapshots for negative tests. Reuse helpers where appropriate and retain precise equivalent assertions. | `assert_fails` is unchanged (exact class, message, before/after snapshots). Snapshots now read through `physical_column`, and a new test shows a null-placeholder change alters only the physical part. Fault F6 empties the physical part and is detected. No `pytest.raises` was weakened. New negative tests bind and compare exact messages, and the `zip()` messages are matched exactly on locked Python 3.14. [P07 evidence](#p07-verification) | Pending human-reviewed commit |
| EF-067 | §13 survivor group, parallel lists | Architecture | Medium | P07 | DONE | Review the 15 strict-zip sites associated with 45 survivors. Use records where they reduce coordination, retain strict length checks where the invariant still matters, and document the disposition with tests of preserved ordering and shape. | All 15 production strict-zip sites reviewed. All are retained, with no production change. Five are equal by local construction, three follow an explicit public check, six pair independent sources, and `sort.py` already builds `_SortKey` records. Join keys stay parallel because each side is indexed and probed separately. New tests show that `strict=True` at `Partition.scatter` and `with_children` prevents silently wrong results, so those mutants are not equivalent. Fault F5 detected. Other sites are not claimed equivalent. [P07 evidence](#p07-verification) | Pending human-reviewed commit |
| EF-068 | §§4, 6, 13, defensive guards | Architecture | Medium | P07 | DONE | Review reported unreachable scatter/eval/optimizer guards and match defaults. Keep deliberate safety checks or prove the replacement invariant and internal failure behavior. Separate coverage evidence from reachability claims. | Guards classified (table in evidence). All are retained, and none was replaced by `assert`. New component tests: `Partition.scatter` length, dtype and no-group guards, and a faulty-kernel end-to-end test of the grouped-window guard. That test passes while either of the two redundant guards remains. Optimizer `schema is None or outputs is None` fallbacks are conservative, type-narrowing and not exercised (coverage evidence). The `case _:` defaults are exhaustive-dispatch failures, tested through unknown nodes where reachable. [P07 evidence](#p07-verification) | Pending human-reviewed commit |
| EF-069 | §§7, 13, accumulator operand casts | Typing | Medium | P08 | DONE | Design typed accumulator states and factories or record why a proposed refactor is unsafe. Narrow actual operands and preserve numerical, sliding, null and cost invariants with independent contract tests. | Decision: generic `Accumulator[T, R]`/`RemovableAccumulator[T, R]` (T contravariant, R covariant). States typed by their real input: `_IntegerTotal` `int`, `_FloatTotal` `float`, `_Welford` `int \| float`, generic states `CellValue`. Each state is paired in `bind` with a typed reader built from the checked `int64_storage()`/`float64_storage()`, so a narrow state never sits behind a broad input type. All 6 operand/helper casts removed. The Int64 whole-column path sums checked storage directly. `Extreme` keeps one ordering and narrows both operands instead of becoming generic, which is documented. Exact arithmetic, Welford, nonfinite recovery and first ties unchanged. Lifecycle, sliding-state, registry and checked-storage tests added. P04 counters print identical counts to P07. 8 manual faults detected, 1 proved equivalent. Runtime unchanged or faster in 17 workloads. Static probes: 12 rejections. See P08 verification. | Pending human-reviewed commit |
| EF-070 | §§7, 13, reduction return casts | Typing | Medium | P08 | DONE | Give wrappers accurate typed return paths while retaining one reduction registry. Justify remaining dynamic dispatch. Verify mypy and actual result dtypes and empty/null outcomes. | Decision: `ReductionSpec[R]` is covariant, and the eleven typed constants (`_SUM: ReductionSpec[int \| float]`, `_MEAN`/`_VAR`/`_STD: ReductionSpec[float \| None]`, `_COUNT`/`_LEN`/`_N_UNIQUE: ReductionSpec[int]`, extrema and endpoints `ReductionSpec[CellValue]`) are the registry entries; `_REDUCTION_SPECS` is built from them keyed by name. Result types come from per-op result functions, not `is_mean` flags. All 7 wrapper casts removed, with no overloads and no second table. Series signatures unchanged. mypy reveals exact wrapper types, and assigning `float \| None` or `CellValue` results to narrower types is rejected. Runtime exactness (`type(actual) is type(expected)`, empty and all-null) remains covered by `test_pp3_reduction_contract` across Series, select, group_by and over. F7 (wrong typed dispatch) detected. See P08 verification. | Pending human-reviewed commit |
| EF-071 | §§2–3, 7, 13, remaining `typing.cast` sites | Typing | Medium | P08 | DONE | Inspect all sites by use, verify preconditions of retained casts, and record any change with before/after counts and runtime/static checks. Preserve the checked storage accessors. | AST count 28 → 13: aggregate 13 → 0, `ops/window.py` 1 → 0 (typed `window` capability), `expr.py` 1 → 0 (now a runtime `isinstance` check in `with_children` raising the public `ShapeError`, with a new test). The 13 retained casts (`column.py` 5, `eval.py` 2, `arithmetic.py` 2, `kernels/cast.py` 2, `join.py` 2) each have a recorded precondition, the place it is established and the reason to retain. Checked storage accessors unchanged and now the only numeric source for reductions. See P08 verification. | Pending human-reviewed commit |

## CI, mutation and release evidence

| ID | Report reference | Category | Priority | Owner | Status | Required action and acceptance | Evidence, files and dependencies | Commit |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| EF-072 | §§2, 10, 17, CI database restore | Reproducibility | High | P09 | DONE | Restore a compatible Hypothesis example cache before CI testing using a compatible key prefix. Verify isolation across incompatible environments and workflows. | Baseline: no cache step; `.hypothesis/` ignored. Now `ci.yml` computes `hypothesis-v1-<job>-<profile>-<OS>-<arch>-<python impl-major.minor>-<hashFiles('uv.lock')>-` once, and `actions/cache/restore@55cc834` (v6.1.0, tag and commit verified with `git ls-remote` and the action source) restores `.hypothesis/examples` right before pytest, with that prefix as `restore-keys`. The prefix contains no commit SHA, so databases carry across commits. Lockfile, profile, OS, arch and Python changes produce disjoint prefixes (key script executed with simulated variables); Python other than 3.14 cannot resolve under the lock. The mutation profile has no database (`derandomize=True`). Structural validation with PyYAML and a checker against the pinned `action.yml` inputs and outputs; actionlint unavailable. Local copy/restore replay demonstrated. **Pending:** a real GitHub Actions run showing a restore. See P09 verification. **P11C:** `git ls-remote` (2026-12-11) shows remote `dev` at `6ea04c1` and `main` at `2364f59`; the P09 workflow commit `0a8e570` and later commits were never pushed, so no GitHub Actions run of this workflow exists. Implementation and local evidence unchanged. **Still pending:** a first run (miss, save) and a later compatible run showing a restore hit; checklist in the [release mutation audit](release-mutation-audit.md) §8. **Remote verification (2026-12-11):** final `main` CI [run 48790339809](https://github.com/Alysseum17/MiniFrame/actions/runs/48790339809) on `089c710` passed (4,557 tests, 99.44%), but the restore reported `Cache not found` and the save warned that `.hypothesis/examples` did not exist. Cause: Hypothesis 6.170.17 loads its built-in `ci` settings (`database=None`) when `CI` or `GITHUB_ACTIONS=true` is set, and the project `dev` and `ci` profiles, registered without a parent, inherited that, so CI never wrote a database. The P09 local evidence ran without `CI`. `tests/conftest.py` now passes `database=DirectoryBasedExampleDatabase(".hypothesis/examples")` to `dev` and `ci`; every other effective setting of all three profiles is unchanged locally, under `CI=true` and under `GITHUB_ACTIONS=true`, and the mutation profile still has `database=None`. On the temporary branch `verify/hypothesis-cache` (`a923e56`: `089c710` plus this correction and an intentionally failing probe), [attempt 2](https://github.com/Alysseum17/MiniFrame/actions/runs/48806567044/attempts/2) of run 48806567044 computed primary key `<prefix>48806567044-2`, missed it, and restored `<prefix>48806567044-1` (1,256 B) through the prefix `restore-keys`. `<prefix>` is `hypothesis-v1-checks-ci-Linux-X64-cpython-3.14-b487ace80849153303b46f272ac485be9c0aed81c558d6c8946b21460b3dece7-`. Branch-scoped caches of the temporary branch are not readable by `dev` or `main`. See [testing audit](testing-audit.md#remote-hypothesis-cache-verification). | Remote evidence 2026-12-11; correction `48e3715`, on `main` as `770f902` (PR #6) |
| EF-073 | §§10, 17, CI database save | Reproducibility | High | P09 | DONE | Save with a run-unique key after a failed job as well as a successful one. Prove a failing example persists and is restored in a later applicable run, with real CI evidence when available. | Separate `actions/cache/save@55cc834` step after pytest. Key: the restore step's `cache-primary-key` output, i.e. prefix + `run_id-run_attempt`, one definition. Condition `always() && (steps.tests.outcome == 'success' \|\| steps.tests.outcome == 'failure')`: saves after failing tests, not after a skipped or cancelled pytest. Save errors, a missing path or an empty key are warnings in the action source, so the job result is pytest's. Locally: a failing ci-profile property wrote 19 database files, a copied database replayed `x=1000` in a reuse-only run, the no-database control ran no example, and the printed blob reproduced it. **Pending:** remote save after a real failed run and its restore in a later run. **P11C:** no remote run exists (see EF-072). A remote proof needs a genuinely failed pytest run and a later restore; no failing remote job was created. **Still pending,** with separate approval for a deliberate failing branch; checklist in the [release mutation audit](release-mutation-audit.md) §8. **Remote verification (2026-12-11):** run 48806567044 on `a923e56`. [Attempt 1](https://github.com/Alysseum17/MiniFrame/actions/runs/48806567044/attempts/1): pytest failed only on the intentional probe (`1 failed, 4557 passed`), which generated and shrank `x=1000` (blob `AEID6A==`); the save step still ran and logged `Cache saved with key: <prefix>48806567044-1`, and `gh cache list` shows that entry (id 11973472321, 1,256 B, `refs/heads/verify/hypothesis-cache`). [Attempt 2](https://github.com/Alysseum17/MiniFrame/actions/runs/48806567044/attempts/2), a `gh run rerun` of the same commit, restored that key (see EF-072); with `GITHUB_RUN_ATTEMPT=2` the probe ran `phases=['reuse']` only, made two calls, both `x=1000` (replay and final reproduction), and failed with the same assertion. A reuse-only run without a database skips the probe (local control), so the failure came from the restored counterexample. Attempt 2 saved `<prefix>48806567044-2`. The probe stays on the temporary branch only. A successful run may leave `.hypothesis/examples` absent; the save step then logs the missing-path warning and saves nothing, which is expected. See [testing audit](testing-audit.md#remote-hypothesis-cache-verification). | Remote evidence 2026-12-11; correction `48e3715`, on `main` as `770f902` (PR #6) |
| EF-074 | §§2, 10, counterexample reproducibility | Reproducibility | High | P09 | DONE | Preserve random dev/ci, printed reproduction blobs, committed minimized regressions and isolated mutation settings. Verify pinned examples and versioned replay workflow including local database behavior. | Profiles unchanged and probed through `tests/conftest.py`: dev 100 / ci 500 random with `print_blob`, database `<cwd>/.hypothesis/examples`; mutation 30, `derandomize=True`, no deadline, `print_blob`, database `None` (Hypothesis 6.170.17 disables it when derandomized, so no extra setting was added). AST count: 66 `@given` functions and 26 `@example` decorators (instructor observed 23), none removed. Versioned `@reproduce_failure('6.170.17', …)` replay verified. Workflow documented in `testing-audit.md` and design §10.3. | Pending human-reviewed commit |
| EF-075 | §§8, 13, 16–17, canonical mutation config | Mutation | High | P09 | DONE | Make `pyproject.toml` authoritative for module selection and derive any partitions from it. Verify scope in actual runner stats and update design §10.7. | `only_mutate` now lists 26 paths (was 9). Other settings unchanged and checked against mutmut 3.8.1 source: `fnmatch` path matching, all of `source_paths` copied, default `also_copy` adds `tests/`, `pyproject.toml`, `uv.lock`. `tests/test_mutation_configuration.py` ties the list to the package and also runs inside `mutants/`. Runbook derives partitions from the list (`docs/mutation-runbook.md`). Design §10.7, README and `testing-audit.md` updated; the nightly claim was corrected, as no such workflow exists. **Pending:** runner statistics showing mutants generated for all 26 modules (no mutmut command was run). **P11A/P11C:** the real runner generated 6,843 unique mutants with every one of the 26 configured modules contributing (inventory and per-module counts in the campaign manifest), and the completed campaign executed all of them. Reconciled from raw metadata in the [release mutation audit](release-mutation-audit.md) §§2–3. | Pending human-reviewed commit; P11C pending human-reviewed commit |
| EF-076 | §13, 23 versus 25 modules | Mutation | High | P09 | DONE | Include all 25 instructor modules, explicitly covering `series.py` and `lazy/frame.py`, and document decisions for any new sources. Verify exact path list against §13. | All 25 instructor paths, including `series.py` and `lazy/frame.py`, plus `expr_schema.py`; 26 unique existing paths, replicated `fnmatch` selection matches exactly 26 of 32 package files. Excluded (6 of 32 files): five `__init__.py` files that only re-export names or hold a docstring, and `errors.py` (exception declarations only). Historical 9-, 23- and 25-module results stay labeled as such. Runtime generation is tracked under EF-075. | Historical `276fd03`. Pending human-reviewed commit |
| EF-077 | §16, instrumentation recursion | Mutation | High | P09 | DONE | Verify mutmut 3.8.1 instrumented/stats environment, deep plan case, and smallest mutation-only mitigation. Run full-scope stats and a small smoke. Ordinary recursion limit behavior stays stable. | Source: `set_mutant_under_test` exports `MUTANT_UNDER_TEST` for every non-None name, including `""` (clean run), `"fail"`, `"stats"`, `"list_all_tests"` and mutant names in forked workers. `tests/conftest.py` sets `max(current, 4000)` when the variable is present (`tests/mutation_support.py`); no production change. Ordinary deep plan needs about 803 frames (passes at 803, fails at 799). Simulated-marker subprocesses: absent under dev/ci/mutation 1000; `stats`, empty and a mutant name 4000; preset 6000 kept; importing `miniframe` changes nothing. Deep plan passes under dev, ci, mutation and simulated markers. **Pending:** full 26-module stats, instrumented clean control, smoke and the deep plan under real trampolines. **P11A/P11C:** real full-scope statistics (4,540 tests, 447 functions, no mutant without tests), mutmut's own instrumented clean run (4,540 passed, JUnit with 0 failures; all 42 complexity and instruction tests and the 8 configuration tests), the deep-plan test under real trampolines, a 6-mutant smoke, and then all 6,843 mutants without a `RecursionError` or clean failure. Remote CI cache behaviour is separate (EF-072/EF-073). [release mutation audit](release-mutation-audit.md) §2. | Pending human-reviewed commit; P11C pending human-reviewed commit |
| EF-078 | §13, optional `type_check_command` | Mutation | Medium | P09 | DONE (decision: defer) | Evaluate type filtering as a separately labeled diagnostic if supported, or document deferral. Report filtered count, cost, and scope without changing comparable runtime scores. | mutmut 3.8.1 supports `type_check_command` (list of strings, JSON output from mypy, pyright, pyrefly or ty). It runs once inside `mutants/` after generation, maps errors to mutated functions and records exit 37 "caught by type check", which stays in the total. Decision: leave it unset so the canonical P11 result remains comparable with the runtime-only method; mypy stays a CI gate. A later authorized diagnostic must report exit 37 separately. No cost or filtered count was measured. | Pending human-reviewed commit |
| EF-079 | §§1, 8, 13, score definitions and raw totals | Measurement | Gate | P11 | DONE | Reconcile raw counts and denominator. Publish strict killed/total and inclusive (killed + timeout + runner error)/total as distinct measurements. Separate any untested, filtered or incomplete cases. | Instructor 5,431 / 6,393 and 6,209 / 6,393. `testing-audit.md`, README. See EF-078, EF-080, EF-089. **P11C:** raw codes 1: 5,787, 0: 226, −24: 11, 255: 819, every other category 0; denominator 6,843 (26 modules). Strict 5,787/6,843 = 84.57%; inclusive (instructor method) 6,617/6,843 = 96.70%, with exit 255 reported separately and neither timeouts nor runner errors called kills. The 25-module subset without `expr_schema.py`: 6,578 mutants, 84.16% / 96.78%. 27 independent reconciliation checks against raw `.meta` files passed. [release mutation audit](release-mutation-audit.md) §3. **P11D:** the confirmation campaign at `e4c8fe3` (same production code and mutants, 4,557 tests) recorded raw codes 1: 5,793, 0: 218, −24: 13, 255: 819, every other category 0. Strict 5,793/6,843 = 84.66%; inclusive 6,625/6,843 = 96.81%; 25-module subset 6,578 mutants, 84.14% / 96.79%. 16 reconciliation checks against raw `.meta` files, ledgers and exports passed. [final mutation report](final-mutation-report.md) §§5–7. | `e4c8fe3` (P11C); P11D pending human-reviewed commit |
| EF-080 | §§8, 13, runner errors and timeouts | Mutation | Gate | P11 | DONE | Classify raw exits and replay representative or ambiguous outcomes. Separate test-body failures, collection/import breakage, timeouts, tool issues and unresolved cases. Preserve the older 751/754 versus frozen 736-exit-255 distinction. | Instructor 40/769 reruns had failing tests. `eval._check_height` mutant 2 unresolved after 400s/900s. [Historical reconciliation](final-baseline.md#historical-and-local-metrics). See EF-079, EF-082, EF-089. **P11C:** 35 of 819 exit-255 outcomes replayed in isolated copies with an activation probe and clean controls: 33 mutation-induced collection errors, 2 import errors while loading `conftest.py`, 0 test-body failures, 0 tool failures; 784 not individually verified (mechanism plausible, not proven). All 11 exit −24 diffs analysed and confirmed as nontermination by bounded witnesses (7 production, 4 test-only sort-merge oracle). Original raw outcomes unchanged. [release mutation audit](release-mutation-audit.md) §4. **P11D:** the same 819 IDs have exit 255 again; they were not replayed again. 13 timeouts: the 11 confirmed above plus `kernels.cast.to_float` mutants 9 and 10, killed at `b1e6b65`. In a bounded replay both mutants fail 70 and 39 of their 92 tests, most within a second, and no single test exceeds the timeout. The changed verdicts are not nontermination; the most consistent explanation, mutmut's unseeded test order combined with slow Hypothesis shrinking under load, is not demonstrated. [final mutation report](final-mutation-report.md) §14. | `e4c8fe3` (P11C); P11D pending human-reviewed commit |
| EF-081 | §13, survivor classifications | Mutation | Gate | P11 | DONE | Triage each final survivor as real gap, justified noncontractual, unreachable, type-only, equivalent with proof/rationale, or unresolved. Investigate work-amount changes and defensible messages with cost/public contracts. | Instructor classified 1 real, 112 equivalent unverified, 28 type-only, 22 dead, 21 defensible. 9 work-amount and 14 wording changes are subsets discussed in report. EF-043, EF-067–EF-071, EF-089. **P11C:** all 226 survivors classified individually in [release-mutation-survivors.csv](release-mutation-survivors.csv): A gap 8, B defect 0, C equivalent 63, D unreachable 67, E noncontractual 15, F type-only 14, G tool limitation 59, H unresolved 0. The 59 reduction-factory survivors run mutated at import but mutmut selected only one unrelated test; existing tests detect all 59 under manual activation. The 8 gaps are closed by new regressions and killed in actual targeted mutmut replays. Work-amount changes (`_valid_int64` 2, `Bitmap.slice` 19, `broadcast_scalar` 13, verifying `from_storage`) are recorded with their cost. [release mutation audit](release-mutation-audit.md) §§5–6. **P11D:** the full confirmation campaign kills all 8 gap mutants. The 218 survivors are a subset of the 226 with identical diffs and keep their classifications: C 63, D 67, E 15, F 14, G 59; A, B and H 0. [final mutation report](final-mutation-report.md) §§10–12. | `e4c8fe3` (P11C); P11D pending human-reviewed commit |
| EF-082 | §§8, 13, 16, campaign evidence preservation | Evidence | Gate | P11 | DONE | Keep frozen raw results and audit provenance separate from the 40 focused detections, other replays and the new full run. Reconcile denominators only within a source/test/scope identity. | `testing-audit.md`, `final-mutation-audit.md`, archived raw results. See EF-079–EF-081, EF-089. **P11C:** the frozen root was hashed before and after P11C (37,359 files) and is unchanged. All diagnostic, witness and targeted replays ran in separate copies under `~/.local/state/miniframe/p11c/<sha>/` with their own source and test identities. The historical `276fd03` root and `~/miniframe-p10-audit/` are untouched. Frozen and targeted results are reported separately; no full-campaign score was recomputed. [release mutation audit](release-mutation-audit.md) §§6, 9. **P11D:** the confirmation campaign ran in its own root `~/.local/state/miniframe/mutation/e4c8fe3…/`. The `b1e6b65` root still matches the P11C hash list (37,359 files); the P11C workspace and the P11D root are unchanged by the report work. Diagnostics ran in a disposable copy under `~/.local/state/miniframe/p11d-report/`. [final mutation report](final-mutation-report.md) §15. | `e4c8fe3` (P11C); P11D pending human-reviewed commit |
| EF-083 | §§5, 9–10, 16, format and oracle controls | Regression | High | P10 | DONE | Preserve independent RFC 4180/intentional CSV differences, Arrow Columnar Format 1.0 layout, exact MF1/CSV checks, resource guards, writer fault injection and documented oracle deviations. | `design-doc.md` §§7.3, 8.7, 12, `test_csv_io.py`, `test_csv_writer.py`, `test_mf_format.py`, `test_oracle_deviations.py`. Sort-merge stays test-only, see EF-002. **P10:** MF1 writer bytes equal an encoder written from `docs/mf1-format.md` for 6,000 frames. CSV round trip, Python `csv` and DuckDB agree on 6,000 files. New oracle findings C1 (Polars `0.0 - col` gives -0.0), C4 and C5 (DuckDB options, blank lines) are triaged as oracle-side; MiniFrame unchanged. [P10 audit](final-adversarial-audit.md). | Baseline `2364f59`. P10 pending human-reviewed commit |
| EF-084 | §§2, 12, 14, 17, Appendices B/C | Sabotage replay | Gate | P10 | DONE | Replay known faults individually with clean controls and expected failure reasons. Record exact releases/diffs and mechanical adaptations for IDs 1–18 or renamed targets, and use explicit benchmark selection for S53. | [Sabotage ledger](#instructor-sabotage-ledger), separate `injected-bugs.md` catalogs. EF-029, EF-033–EF-036. **P10:** IDs 1–68: 34 exact diffs, 34 adaptations; exact final rewrites of 1–18 unavailable. Targeted and full suite each: 67 detected, S53 survived the default suite and was detected by the opt-in CSV timing gate (16.513 ≥ 8). The six missed sabotages were re-verified (S54/S59/S60/S61 counters, logic unchanged; S58 plain vs optimized outcomes). S39 rev1 was an invalid injection on the auditor's side, repaired and recorded. Local catalogs: 42 of 42 (design 11, gap 13, survivor 18) detected. [P10 audit](final-adversarial-audit.md). | Midterm `c74832d`. Baseline `2364f59`. P10 pending human-reviewed commit |
| EF-085 | §§1, 14, 17, fresh faults | Adversarial testing | Gate | P10 | DONE | Design substantively new faults from contracts and production behavior before reviewing tests. Check clean output, prove fault activation and classify detection/survival/invalid injection without shared production expectations. | Across storage, kernels, grouped/window, optimizer and I/O, include performance and consistent reader/writer errors. EF-083–EF-084. **P10:** 30 fresh faults from a pre-test hypothesis list, all activated. **Initial (unchanged suite):** 27 of 30 detected; F15, F25 and F26 survived. **Post-strengthening:** F15 (and sibling F15b) detected by the new contextual growth test; F25 and F26 detected by the new opt-in construction timing gate (17.385 and 13.460 ≥ 8; clean 4.026 and 3.787). [P10 audit](final-adversarial-audit.md). **P11C correction:** F01–F26 came from the pre-test hypothesis list; F27–F30 were designed after limited test exposure ([P10 audit §2](final-adversarial-audit.md)). Not all 30 were independent of the tests. | Candidate pending. P10 pending human-reviewed commit |
| EF-086 | §§1–2, 5, 9–10, 16–17, fresh randomized checks | Adversarial testing | Gate | P10 | DONE | Exercise independent external and exact Python oracles on new seeds, schemas and inputs. Record actual cases and deviations for eager/lazy, joins/groups/windows, CSV, structured MF1 corruption, resource bounds and stateful paths. | Instructor probes are historical scale references. `test_expression_fuzz.py`, `test_dataframe_oracles.py`, format tests. See EF-037–EF-038, EF-083, EF-085. **P10:** Recorded seeds and counts: 8,000 numeric cases, 6,000 MF1 frames plus 62 corruptions, 8,000 lazy pipelines (2,610 Polars-compared), 52,000 DuckDB window comparisons, 6,000 CSV files, 6,000 stateful sequences (36,143 steps), and 100,500 generated property examples (seeds 86001–86003, `ci`). Sensitivity of each driver was checked against single injected faults. [P10 audit](final-adversarial-audit.md). | Candidate pending. P10 pending human-reviewed commit |
| EF-087 | §§1, 3, 16–17, stabilize findings | Release | Gate | P10 | DONE | Minimize fresh counterexamples and fix genuine failures before freeze. Record rationale for equivalent/inapplicable cases and rerun affected and full validation after any fix. | Require no unaddressed confirmed in-scope defect or test gap found by the independent audit. EF-028, EF-081, EF-084–EF-086. **P10:** Triage: no category A defect. Category B: F15/F25/F26 survivors closed by new tests, and C3 (cold Hypothesis charmap failing a PP6 health check in a fresh clone) closed by the `unicode_ready` fixture. C: C1, C2, C4, C5. No unaddressed confirmed defect or gap. Final gates rerun on the final candidate. [P10 audit](final-adversarial-audit.md). | Candidate pending. P10 pending human-reviewed commit |
| EF-088 | §§4, 8, 13, 16–17, freeze | Release | Gate | P11 | DONE | Record exact clean source/test identity, command versions, resources and invariant profiles before starting the full campaign. Separate later code/test changes and rerun or disclose. | `uv.lock`, canonical config, CI, raw artifacts. Depends on EF-075–EF-077, EF-087. **P11A/P11C:** frozen commit `b1e6b65`, tree `aebadb49`, `miniframe/` tree `36280218`, `tests/` tree `d55b25b7`, `pyproject.toml` and `uv.lock` hashes, tool versions, machine, worker count and the `mutation` profile recorded in the campaign manifest before launch; 105 blobs re-verified in P11C. Later changes are disclosed: P11C changes three test files and documentation only, so the frozen campaign belongs to the frozen tests. [release mutation audit](release-mutation-audit.md) §1. | P11C pending human-reviewed commit |
| EF-089 | §§1, 8, 13, 16–17, final full mutation campaign | Release | Gate | P11 | DONE | Run all canonical modules on frozen source and tests, archive raw results and confirm complete unique accounting by module. Triage results with EF-079–EF-082. | Locked mutmut, mutation profile. Instructor 6,393 over 25 is historical. Depends on EF-088. **P11B/P11C:** campaigns A (1,664), B (2,297) and C (2,882) ran sequentially with 12 workers from 20:27 to 22:59 Europe/Kyiv on 2026-12-10; every `mutmut run` exited 0 and every assigned ID has a terminal outcome. Raw results archived in the campaign root, triaged under EF-079–EF-082. [release mutation audit](release-mutation-audit.md) §3. **P11D:** the final confirmation campaign ran all 6,843 mutants against `e4c8fe3` from 11:36:44 to 14:13:02 Europe/Kyiv on 2026-12-11 with 12 workers; every `mutmut run` exited 0 and aggregation finished at 14:28:52. [final mutation report](final-mutation-report.md). | `e4c8fe3` (P11C); P11D pending human-reviewed commit |
| EF-090 | §§4–5, 8, Appendix A, final size | Release | Gate | P11 | DONE | Recount final production and test cloc and at least 3,000 algorithmic lines under Appendix A, excluding facades and test-only sort-merge paths. Record any newly classified files with justification. | `cloc --quiet --by-file miniframe`, [baseline count](final-baseline.md#algorithmic-core-count), README/design §6.2. EF-002, EF-088. **P11C** (cloc 2.10, Appendix A): original 22 paths 3,632, minus the 49-line test-only sort-merge = 3,583, plus `expr_schema.py` 141 = **3,724** expanded algorithmic core (≥ 3,000). All production code 4,306 (unchanged; byte-identical `miniframe/`). Tests: 19,941 at `b1e6b65` including 398 benchmark lines, of which the opt-in construction benchmark is 35; 19,983 after P11C (+42). The P10 figure 19,906 omitted that 35-line file. **Remote cache verification:** the `tests/conftest.py` example-database correction makes tests **19,996** (+13; cloc 2.10, 54 files); production and the algorithmic core are unchanged. Facades, exports, `errors.py`, CLI wrappers and tests are not counted. | P11C pending human-reviewed commit |
| EF-091 | §§4, 8–9, 16–17, final checks | Release | Gate | P11 | DONE | Run locked lint/format/mypy, full ordinary and CI-profile coverage, explicit benchmarks including CSV growth, and record fail/skip/platform evidence. Preserve coverage threshold and documented default suite scope. | CI workflow, `pyproject.toml`, benchmark directories, EF-035, EF-073, EF-088. **P11C** on the final candidate (`b1e6b65` plus three test files and docs): ruff check exit 0; ruff format 97 files (Markdown included; the new audit is the 97th), exit 0; mypy 86 files, exit 0; dev profile 4,557 passed, 0 failed or skipped, 177.9 s; CI profile with branch coverage 4,557 passed, 666.2 s, 99.66% statements (3,500/3,512), 98.88% branches (1,329/1,344), 99.44% combined, equal to P10, `fail_under = 90` unchanged; `git diff --check HEAD` exit 0. Explicit benchmarks with `-o addopts=--import-mode=importlib`: runtime 23 passed; CSV growth 1 passed (ratio 3.16); construction growth 2 passed (Boolean 4.47, String 3.93, limit 8); full scale module 55 passed in 1,174 s. Linux only; no remote run (EF-072). [release mutation audit](release-mutation-audit.md) §7. | P11C pending human-reviewed commit |
| EF-092 | §§2, 4, 8, 13, 16, claim consistency | Documentation | Gate | P11 | DONE | Align README, design and release claims with current code and dated evidence. Label historical core-count convention, frozen scores, targeted replays and actual CI/run references. Audit links and test-backed deviation IDs. | README Status, design §§6.2, 10–12, historical audits. Bug claims depend on EF-016–EF-027. Metrics on EF-082, EF-089–EF-091. **P11C:** README Status, design §§6.2, 10.7, 10.8 and 11.1, testing audit, runbook and P10 audit updated to the release campaign and LOC; historical `276fd03`, Patch 23.1 core counts and P10 figures kept and labelled; P10 corrections applied (F01–F26 pre-test, F27–F30 after limited exposure; 67/68 default versus 68/68 with the S53 opt-in gate; 27/30 initial versus 30/30 after strengthening; fresh complexity gaps separate from the C3 cache issue; test LOC including the opt-in construction benchmark). All relative links and anchors in README and `docs/` resolve; `tests/test_oracle_deviations.py` and `tests/test_mutation_configuration.py` pass on the final docs. §12 needed no change. | P11C pending human-reviewed commit |
| EF-093 | §§1, 16–17, final review and submission | Release | Gate | P11 | DONE (technical release; Classroom submission pending) | Deliver human-reviewed release candidate and traceable submitted code/design/evidence against the actual release HEAD and CI. Record scope of independent retest and any outstanding limitation. | Project release plan and EF-087–EF-092. Review and submission are later work. **P11C:** the candidate and its evidence are ready for human review; nothing was committed, pushed or merged. Open until a human reviews and commits the candidate, pushes it, merges to `main`, and verifies CI on the submitted `main` commit. Release checklist in the [release mutation audit](release-mutation-audit.md) §9. **P11D:** the P11C candidate is committed locally as `e4c8fe3`, which is not pushed (remote `dev` is still `6ea04c1`). The final confirmation campaign and report are complete. Open until a human pushes and merges `dev` and CI passes on the submitted `main` commit; see [final mutation report](final-mutation-report.md) §16. **Release reconciliation (2026-12-11):** a human pushed `dev`, merged it to `main` through pull request #5 as `089c710` (tree identical to `9b3ded6`), and [main CI](https://github.com/Alysseum17/MiniFrame/actions/runs/48790339809) passed on it: lint, format and mypy, 4,557 tests, 99.44% combined coverage. The remote cache verification (EF-072, EF-073) then required one test-infrastructure correction in `tests/conftest.py`, so the final release HEAD will be the `main` commit that contains it. The final mutation campaign at `e4c8fe3` predates the correction; production code, mutation configuration, test cases and effective mutation-profile settings are unchanged by it, so its results stand. **Still open:** a human commits the correction and these documents on `dev`, merges to `main`, and confirms CI on that `main` commit. The classroom submission has not been recorded here and remains the human's action. **Final release (2026-12-11):** a human committed the correction and documents on `dev` as `48e3715` and merged it to `main` through [pull request #6](https://github.com/Alysseum17/MiniFrame/pull/6) as `770f902` (tree `30213dc`, identical to `48e3715`). [Main CI run 48812298987](https://github.com/Alysseum17/MiniFrame/actions/runs/48812298987) on `770f902` (push, attempt 1) passed: ruff check, ruff format (98 files), mypy (86 files), 4,557 passed in 319 s, 99.44% combined coverage (`fail_under = 90`). Its Hypothesis restore missed (`Cache not found`; caches are branch-scoped and this is the first `main` run with the correction), and its save logged the expected missing-path warning after a run with no failing property. `tests/conftest.py` and `.github/` on `770f902` are byte-identical to the verified branch commit `a923e56`; the probe file is absent from `main`. Release HEAD: `770f902`. Later documentation-only commits do not change it. Every technical acceptance item is met. **Remaining human-only actions:** the Classroom submission and the video defense; neither has happened as of this record. | `770f902` (PR #6) |

## Instructor sabotage ledger

**Outcome** is the early-final instructor result at `2364f59`. **Replay** is the P00 local state. Every case is pending execution. **M** means the exact original midterm Appendix C diff from `MIDTERM_FEEDBACK.md`, intended for `c74832d`. All 18 originals passed `git apply --check` there. Only S01 and S15 passed that check unchanged against `2364f59`. The instructor's early-final rewrites of IDs 1–18 were not supplied, even where the original still applies. **E** means the exact early-final Appendix C diff for the ID, intended for `2364f59`. All 50 passed `git apply --check` there. The supplied report copies and hashes are in the [baseline](final-baseline.md#provenance-and-environment).

Tests for M rows are documented examples from the project's adapted Patch 21 replay at `ccc3d25` plus its test follow-ups. See [project fault-injection evidence](injected-bugs.md#instructor-catalog). Tests for E rows come from early-final §14. Historical names identify the cited test versions. **P10** owns the replay gate for every row (EF-084). A P03 or P04 row also has the listed earlier remediation owner. Midterm reported 15/18 caught with S15, S16 and S18 missed at that stage. The local design and mutation-gap fault catalogs remain separate.

| ID | Target and changed behavior | Instructor outcome | Patch source and applicability | Catching test reported | Owner | P00 replay |
| --- | --- | --- | --- | --- | --- | --- |
| S01 | MF1 header CRC excludes the 14-byte prefix in both reader and writer. | Caught | M, also applies at the early-final baseline | `test_mf_format::test_golden_nullable_boolean` (historical), `test_mf_format::test_writer_reproduces_the_golden_file` (current control candidate) | P10 | Pending |
| S02 | Hash and sort-merge join both exclude NaN matches. | Caught | M, adaptation required for early-final baseline | `test_join::test_nan_cartesian_product_and_signed_zero_coalescing` | P10 | Pending |
| S03 | Series and grouped `n_unique` skip null. | Caught | M, adaptation required for early-final baseline | `test_aggregate::test_empty_and_all_null[1-DType.Int64]` | P10 | Pending |
| S04 | `unique` keeps the last row for each key. | Caught | M, adaptation required for early-final baseline | `test_frame::test_float_and_categorical_keys` (historical), `test_frame::test_unique_treats_nans_and_zero_signs_as_one_key` (current control candidate) | P10 | Pending |
| S05 | Bitmap concat appends byte buffers without shifting. | Caught | M, adaptation required for early-final baseline | `test_frame::test_vstack_preserves_order_values_and_schema` | P10 | Pending |
| S06 | Join's separate left/right keys bypass the matching dtype check. | Caught | M, adaptation required for early-final baseline | `test_join::test_join_rejects_key_dtype_mismatch[separate-keys]` | P10 | Pending |
| S07 | MF1 bypasses Categorical storage validation. | Caught | M, adaptation required for early-final baseline | `test_mf_format::test_checksum_valid_storage_corruption` in production mode | P10 | Pending |
| S08 | Series Int64 sum bypasses final overflow validation. | Caught | M, adaptation required for early-final baseline | `test_aggregate::test_int64_intermediate_overflow` (historical), `test_series::test_series_sum_reports_int64_overflow` (current control candidate) | P10 | Pending |
| S09 | Cumulative windows reset on null. | Caught | M, adaptation required for early-final baseline | `test_window::test_trailing_frames` | P10 | Pending |
| S10 | Reversible Float64 totals fail to remove departing NaN/±infinity. | Caught | M, adaptation required for early-final baseline | `test_window::test_float_extremes[values1]` | P10 | Pending |
| S11 | Grouped variance/std use naive Float64 sum of squares. | Caught | M, adaptation required for early-final baseline | `test_groupby::test_precision_and_nonfinite_values` | P10 | Pending |
| S12 | All-null group sum returns null. | Caught | M, adaptation required for early-final baseline | `test_groupby::test_all_reductions_and_schema` | P10 | Pending |
| S13 | Sort null placement follows descending direction. | Caught | M, adaptation required for early-final baseline | `test_sort::test_stable_indices_and_null_placement` | P10 | Pending |
| S14 | Rolling `min_periods` counts positions instead of valid values. | Caught | M, adaptation required for early-final baseline | `test_window::test_trailing_frames` | P10 | Pending |
| S15 | Hash join scans the right side for every left key. | Caught | M, also applies at the early-final baseline | `test_complexity::test_hash_join_key_comparison_growth` | P10 | Pending |
| S16 | Eager sort accepts a set of keys after bypassing its sequence check. | Caught | M, adaptation required for early-final baseline | `test_frame::test_sort_rejects_invalid_keys_or_flags[unordered-key-set]` | P10 | Pending |
| S17 | `unique` reads subset names without validation. | Caught | M, adaptation required for early-final baseline | `test_frame::test_unique_rejects_invalid_subset` (missing and bare-string cases) | P10 | Pending |
| S18 | Rolling numeric validation rejects only Boolean and lets text reach the kernel. | Caught | M, adaptation required for early-final baseline | `test_partitioned_window::test_partitioned_window_validates_schema_even_without_groups` | P10 | Pending |
| S19 | `csv_io`: CRLF inside a quoted field is read as LF | Caught | E | `test_csv_io::test_parser_matches_standard_csv_module` | P10 | Pending |
| S20 | `csv_io`: writer emits title-case booleans (supplied diff changes the writer only) | Caught | E | `test_csv_writer::test_exact_bytes_order_and_line_endings` | P10 | Pending |
| S21 | `csv_io`: the type is inferred from the first 256 cells only | Caught | E | `test_csv_io::test_inference_uses_late_values` | P10 | Pending |
| S22 | `csv_io`: a quoted `"NA"` becomes null | Caught | E | `test_csv_io::test_null_recognition_respects_quotes_and_exact_markers` | P10 | Pending |
| S23 | `csv_io`: blank lines are skipped, as Python's `csv` does | Caught | E | `test_csv_io::test_state_machine[blank-record]` | P10 | Pending |
| S24 | `_atomic`: the temporary file is removed only for `OSError` | Caught | E | `test_csv_writer::test_encoding_failure_leaves_destination_unchanged` | P10 | Pending |
| S25 | `_atomic`: a symlink destination is treated as a regular file for permissions | Caught | E | `test_mf_format::test_replacing_a_symbolic_link_creates_an_ordinary_file` | P10 | Pending |
| S26 | `_atomic`: the temporary file starts with mode 0666 | Caught | E | `test_mf_format::test_replacement_is_private_until_its_permissions_are_set` | P10 | Pending |
| S27 | `mf_format`: the dictionary budget is not shared across columns | Caught | E | `test_mf_format::test_dictionary_budget_spans_columns` | P10 | Pending |
| S28 | `mf_format`: the decoder closes the caller's stream | Caught | E | `test_mf_format::test_decoder_leaves_successful_stream_open` | P10 | Pending |
| S29 | optimizer: a right-side predicate is pushed below a left join | Caught | E | `test_lazy_pushdown::test_predicates_stay_above_barriers[left-payload]` | P10 | Pending |
| S30 | optimizer: a predicate is pushed below a `with_columns` that replaces its column | Caught | E | `test_lazy_pushdown::test_predicates_stay_above_barriers[replaced]` | P10 | Pending |
| S31 | optimizer: a predicate that can fail is pushed past a filter | Caught | E | `test_expression_fuzz::test_pp6_generated_schemas_and_expression_contexts[filter]` | P10 | Pending |
| S32 | optimizer: an unused output that can fail is dropped | Caught | E | `test_expression_fuzz::test_pp6_lazy_preserves_the_first_generated_expression_error` | P10 | Pending |
| S33 | optimizer: unused String join columns are narrowed away | Caught | E | `test_lazy_pushdown::test_join_keeps_separate_keys_and_text_outputs` | P10 | Pending |
| S34 | `lazy/schema`: schemas are not cached (17,579 derivations against 41) | Caught | E | `test_lazy_pushdown::test_deep_plans_are_optimized_without_extra_recursion` | P10 | Pending |
| S35 | Lazy `Join` and `VStack` execute the right side first (both in supplied diff) | Caught | E | `test_lazy_frame::test_building_and_explaining_execute_nothing` | P10 | Pending |
| S36 | `Partition`: NaN in the second key component splits groups | Caught (20 of 20 seeds) | E | `test_grouped_context::test_evaluation_contexts_agree` | P10 | Pending |
| S37 | `groupby`: the key comes from the last row, losing the sign of zero | Caught | E | `test_groupby::test_composite_keys_and_representatives` | P10 | Pending |
| S38 | rolling extrema: ties keep the last value (similar to project MUT-04) | Caught | E | `test_complexity::test_rolling_extrema_comparison_growth` | P10 | Pending |
| S39 | group `sum` of Float64 is a naive sum | Caught | E | `test_groupby::test_precision_and_nonfinite_values` | P10 | Pending |
| S40 | `std` takes the root after rounding to Float64 | Caught | E | `test_aggregate::test_float64_extremes` | P10 | Pending |
| S41 | `rank`: NaNs get separate ranks | Caught | E | `test_window::test_tie_blocks` | P10 | Pending |
| S42 | `rolling`: `min_periods=0` becomes the window size | Caught | E | `test_partitioned_window::test_window_restores_interleaved_rows_and_types` | P10 | Pending |
| S43 | `Series`: an empty `str` or `bytes` is accepted | Caught | E | `test_frame::test_constructors_reject_scalar_and_unordered_values` | P10 | Pending |
| S44 | hash join: a null in the second key column matches | Caught | E | `test_join::test_three_way_equivalence` | P10 | Pending |
| S45 | hash and sort-merge join: NaN keys never match (same fault class as S02) | Caught | E | `test_join::test_nan_cartesian_product_and_signed_zero_coalescing` | P10 | Pending |
| S46 | `_distinct_key`: `-0.0` and `0.0` are different keys everywhere | Caught | E | `test_aggregate::test_nan_is_the_largest_float_whatever_the_row_order` | P10 | Pending |
| S47 | `sort`: equal keys come out reversed | Caught | E | `test_frame::test_sort_orders_float_and_categorical_keys` | P10 | Pending |
| S48 | `sort`: a list of `descending` flags is reduced to its first flag | Caught | E | `test_frame::test_sort_orders_float_and_categorical_keys` | P10 | Pending |
| S49 | comparison: an Int64 is rounded to Float64 before comparing | Caught | E | `test_compare::test_numeric_precision_and_ieee` | P10 | Pending |
| S50 | group by: partial sums are bounds-checked | Caught | E | `test_groupby::test_group_sum_checks_only_the_final_total` | P10 | Pending |
| S51 | `vstack` ignores the column order | Caught | E | `test_frame::test_vstack_requires_identical_ordered_schema[different-column-order]` | P10 | Pending |
| S52 | `unique`, `drop_nulls`: an empty `subset` means all columns | Caught | E | `test_frame::test_unique_treats_nans_and_zero_signs_as_one_key` | P10 | Pending |
| S53 | `csv_io`: each row copies each column list | Missed | E | None in graded suite. Appendix B growth check | P04, EF-035 | Verbatim P04 replay failed the opt-in timing bound at 16.944×. All six outputs matched. [Samples](#opt-in-csv-timing). Pending human-reviewed commit |
| S54 | `distinct_indices` tracks seen keys in a list, so `unique` is quadratic | Missed | E | None in graded suite. Appendix B growth check | P04, EF-036 | Verbatim P04 replay failed normalized equality bounds with correct outputs. Separate n_unique and instruction controls passed. [Replay](#instructor-replay). Pending human-reviewed commit |
| S55 | hash join: the hash index is a list scanned linearly | Caught | E | `test_complexity::test_hash_join_key_comparison_growth` | P04 positive control, P10 | Verbatim P04 positive control failed both whole-join selections and the original key-comparison test. [Replay](#instructor-replay). Pending human-reviewed commit |
| S56 | `DataFrame` with an explicit schema skips `build_column`, so a set is accepted | Caught | E | `test_frame::test_constructors_reject_scalar_and_unordered_values[explicit-set-DataFrame]` | P10 | Pending |
| S57 | `comparable()`: Boolean compares with numbers in the kernel and in the optimizer | Caught | E | `test_compare::test_null_scalar_and_validation[eq]` | P10 | Pending |
| S58 | `lazy/schema`: every comparison counts as safe | Missed | E | Appendix C applied verbatim. Clean exit 0 with four passing nodes. Faulted exit 1 with three hidden SchemaErrors and one compatible control passing. [Exact P03 replay](#instructor-s58-replay). | P03, EF-029–EF-031 | Caught in P03. Pending human-reviewed commit |
| S59 | hash join: after the lookup, the right side is scanned again | Missed | E | None in graded suite. §9 instruction probe | P04, EF-094 | Verbatim P04 replay failed both instruction bounds with correct pair order and a passing key-comparison control. [Replay](#instructor-replay). Pending human-reviewed commit |
| S60 | `rolling_sum`: a scan of the window per row | Missed | E | None in graded suite. §9 instruction probe | P04, EF-095 | Verbatim P04 replay failed instruction growth with correct sums and four passing add/remove controls. [Replay](#instructor-replay). Pending human-reviewed commit |
| S61 | `Partition`: a scan of the group list per row | Missed | E | None in graded suite. §9 instruction probe | P04, EF-096 | Verbatim P04 replay failed instruction growth for partition and grouped aggregation. Both narrow controls passed. [Replay](#instructor-replay). Pending human-reviewed commit |
| S62 | `Extreme.finish` returns `+0.0` for a float zero | Caught | E | `test_groupby::test_partition_properties` | P10 | Pending |
| S63 | `lazy/schema`: `Int64 / Int64` is typed Int64 | Caught | E | `test_lazy_optimizer::test_inferred_dtype_matches_successful_projection[divide]` | P10 | Pending |
| S64 | `Column.get` skips the index check | Caught | E | `test_column::test_invalid_get_and_take_indices` | P10 | Pending |
| S65 | the numeric-operand guard of reductions removed | Caught | E | `test_window::test_context_errors_and_types` | P10 | Pending |
| S66 | `check_sequence` removed | Caught | E | `test_frame::test_sort_rejects_invalid_keys_or_flags[unordered-key-set]` | P10 | Pending |
| S67 | `vstack` schema check removed | Caught | E | `test_frame::test_vstack_requires_identical_ordered_schema` | P10 | Pending |
| S68 | `Series`: shared constructor guard bypass lets sets through | Caught | E | `test_frame::test_h5_constructors_reject_unordered_or_text_values[DataFrame-set]` | P10 | Pending |

## P01 verification

P01 started at clean dev HEAD `9636f8a`, whose production and tests match the graded tree. The locked Python 3.14.10 environment and Hypothesis profiles were preserved. Use of a scratch uv cache kept dependency resolution and the lockfile unchanged. Local logs, focused fault diffs and the fault runner are under `/tmp/miniframe-p01.ojzICLDq/`.

### Implementation and regression evidence

- Eager `check_name` and lazy planning share an exact built-in-string predicate. `Schemas._derive` returns unknown before hashing invalid drop or rename metadata. `named_outputs` returns unknown before converting a string subclass to `col`. Valid ordered output names, alias rules and duplicate checks still use the existing path.
- `_dependencies` signals all input columns when a bare name is invalid. Drop, subset and rename requirements likewise preserve all columns when names are unsafe to use. Invalid `WithColumns` nodes stay in the plan before replacement names are collected. The existing predicate and projection guards consume the same schema and output information. Join key validation already checks exact name types before sets, lookups or layout calculation.
- The rename executor checks invalid source keys with eager validation after evaluating its input and before recreating the mapping. It retains the first failing source lookup or target validation. `explain` formats name-only fields without running user representation methods or treating an invalid expression in a name slot as an AST.
- The 114 added cases include all fourteen H6 shapes, 60 projection-pruning cases with invalid name elements across Drop, Rename, Unique, DropNulls and Join, key and operand controls, typed empties, structural rejections, binary plans and earlier cast, overflow and missing-column errors. Tests check exact exceptions and input snapshots. `test_generated_name_metadata_plans_match_eager` exercises nullable frames of zero to five rows, five operation forms, six prefixes, four suffixes, and valid and invalid names. Success comparisons include schema order and row values with nulls, NaN, infinity and signed zero.
- The optimizer suites retained constant folding, safe filter merging, predicate and projection pushdown, join narrowing and deep-plan behavior. `test_invalid_drop_keeps_safe_prefix_optimized_and_sibling_unchanged` checks merged filters and narrowed projection below the invalid operation while a sibling collects normally. A separate cache probe called `Schemas._derive` 755 times for 755 distinct nodes during one 750-operation-chain optimization, with at most one derivation per node. A redundant identity projection control returned the original frame. Both controls exited 0.

### Commands and results

| Selection | Command or scope | Exit | Observed |
| --- | --- | ---: | --- |
| H6-equivalent baseline | `env HYPOTHESIS_PROFILE=dev uv run --locked pytest -q --tb=line tests/test_lazy_frame.py -k 'unhashable_column_names_are_checked or invalid_column_names_do_not_hide'` before production edits | 1 | 14 failed in 0.31 s. Errors originated in schema hashing, column requirement unions or premature name conversion. |
| Expanded baseline | `env HYPOTHESIS_PROFILE=dev uv run --locked pytest -q --tb=short tests/test_lazy_frame.py -k <P01-selection>` before production edits | 1 | 53 failed and 55 passed in 60.68 s. Passing controls included hashable invalid elements, valid join key validation and builder errors. Failing paths included hash/representation hooks and generated counterexamples. |
| Additional baseline controls | Locked venv `python -B -m pytest -q --tb=line tests/test_lazy_frame.py tests/test_lazy_pushdown.py -k 'expression-in-name-slot or invalid_drop_keeps_safe_prefix'` in the original production archive with the added tests | 1 | 6 failed in 1.04 s. Five failed during explain, and the invalid drop failed during schema derivation. |
| Final targeted | `env HYPOTHESIS_PROFILE=dev uv run --locked pytest -q tests/test_lazy_frame.py tests/test_lazy_pushdown.py -k <P01-selection>` | 0 | 114 passed in 0.95 s. |
| Verbatim Appendix B H6 | `env HYPOTHESIS_PROFILE=dev uv run --locked pytest -q -p no:cacheprovider` on isolated `test_h6.py` from the P00 harness | 0 | 14 passed in 0.42 s. |
| Affected dev | `env HYPOTHESIS_PROFILE=dev uv run --locked pytest -q` with `tests/test_lazy_frame.py tests/test_lazy_optimizer.py tests/test_lazy_pushdown.py tests/test_expression_fuzz.py tests/test_expr.py tests/test_eval.py tests/test_expression_properties.py tests/test_join.py` | 0 | 1,083 passed in 50.28 s. |
| Ruff lint | `uv run --locked ruff check .` | 0 | All checks passed (0.068 s wall). |
| Ruff format | `uv run --locked ruff format --check .` | 0 | 81 files already formatted (0.059 s wall). |
| mypy | `uv run --locked mypy miniframe tests` | 0 | 73 files passed (3.501 s wall). |
| Full dev | `env HYPOTHESIS_PROFILE=dev uv run --locked pytest -q` | 0 | 3,146 passed, zero failed or skipped, in 141.78 s. |
| Affected CI | `env HYPOTHESIS_PROFILE=ci uv run --locked pytest -q tests/test_lazy_frame.py tests/test_lazy_optimizer.py tests/test_lazy_pushdown.py tests/test_expression_fuzz.py` | 0 | 698 passed, zero failed or skipped, in 87.70 s. |
| Whitespace | `git diff --check` | 0 | No whitespace errors. |

The final targeted `-k` selection was `unhashable_column_names or invalid_column_names_do_not or invalid_name_elements or invalid_names_are_deferred or rename_validates_mapping_keys or rename_does_not_rehash or subclass_operands or invalid_name_metadata or failed_left_input or invalid_outer_name or generated_name_metadata or explain_does_not_run_name_hooks or invalid_drop_keeps_safe_prefix`. The first expanded run used the same expression before the final `invalid_drop_keeps_safe_prefix` term and the five expression-in-name-slot cases were added.

### Focused safeguards

Each test selection ran with the locked venv's `python -B -m pytest -q --tb=short -p no:cacheprovider` in a scratch tree, under the dev profile. Each isolated run changed only the listed safeguard, verified that the expected assertion or exception failed, and restored production afterward. These 10 faults are separate from the instructor sabotage ledger. Test names are in `tests/test_lazy_frame.py`.

| Removed or bypassed behavior | Catching test | Clean → faulted exit | Observed regression |
| --- | --- | --- | --- |
| Guard before hashing drop names in schema inference | `test_unhashable_column_names_are_checked_at_collection[drop-list]` | 0 → 1 | TypeError from `set(names)`. |
| Guard before building renamed schema | `test_unhashable_column_names_are_checked_at_collection[rename-list-target]` | 0 → 1 | TypeError for using a list as a dict key. |
| Guard before drop requirement union | `test_unhashable_column_names_are_checked_at_collection[drop-before-projection]` | 0 → 1 | TypeError from the requirement union. |
| Guard before subset requirement union | `test_unhashable_column_names_are_checked_at_collection[unique-before-projection]`, `[drop-nulls-before-projection]` | 0 → 1 | Both failed at the subset union. |
| Defer rename mapping reconstruction until its schema is known | `test_rename_does_not_rehash_an_invalid_mapping_key` | 0 → 1 | The hash sentinel fired during requirement analysis. |
| Guard before converting a string subclass into a reference | `test_invalid_column_names_do_not_hide_a_failed_cast[select-enum]` | 0 → 1 | Early SchemaError displaced the cast's ComputeError. |
| Guard before adding a string subclass to dependencies | `test_invalid_name_metadata_preserves_first_error[overflow-before-sort]` | 0 → 1 | A set-element TypeError displaced Int64 overflow. |
| Retain an invalid WithColumns operation | `test_string_subclass_operands_are_deferred[unhashable-subclass-with-columns]` | 0 → 1 | Pruned query unexpectedly succeeded. |
| Validate rename source keys before reconstructing the executed mapping | `test_rename_does_not_rehash_an_invalid_mapping_key` | 0 → 1 | The hash sentinel fired in plain execution. |
| Keep diagnostic formatting independent of string subclass hooks | `test_explain_does_not_run_name_hooks_or_source_operations` | 0 → 1 | The repr sentinel fired during explain. |

## P02 verification

P02 started at clean `dev` commit `514c9b19addba32087f4af7dafb85a4bdbaaec1a`. Python 3.14.10 and uv 0.13.12 used the project lock. The pre-fix and final results below are local measurements. The program and tests match the restored verification copy byte for byte. Transient logs, the Appendix B extracts, the baseline archive and individual fault diffs are under `/tmp/miniframe-p02.AXAvHqSK/`.

### Group validation and precedence

Key expressions still run once on the whole frame. After checking roots and output names, building the partition and rejecting nested over, `evaluate_grouped` checks the ordered aggregate trees against the source dtypes. It validates both binary branches in dependency order. A forbidden cast records the first such conversion and leaves its dependent result unavailable. Independent branches and later arguments can still report a schema error. If all independent schema checks succeed, the forbidden conversion raises its original ComputeError before reading aggregate operands. Parsing, overflow, storage and numerical reduction still execute in the original context. Direct select and over retain their original order.

The type pass models scalar materialization, raw kernel scalars, typed and untyped nulls, strict fill, promotion, comparisons, Boolean operations, nested reductions and every window family. Reduction and window legality uses the kernel reduction registry. Constant folding preserves the null/Boolean evidence available before calculation for use in grouped diagnostics. In `i + s.first()` the previous error depended on which String cell came first, even with identical schema and null count. Grouped validation now consistently reports `SchemaError: expected a numeric operand, got str`, as approved. Permanently covered by `test_group_scalar_diagnostic_is_independent_of_group_values` and folding controls. A scratch probe checked null and non-null String, Boolean and Categorical scalars, including Categorical comparison, in eager, plain, optimized, select and over contexts (40 passed).

### Regression and execution evidence

| Check on unchanged P01 | Exit | Observed |
| --- | ---: | --- |
| Verbatim instructor H7, locked pytest on the extracted Appendix B file | 1 | 3 failed in 0.44 s. Two overflows and one failed decimal parse displaced the expected schema errors. |
| `uv run --locked pytest -q tests/test_groupby.py -k group_schema_errors_precede_operand_computation` | 1 | 21 failed, 9 passed in 2.31 s. In each mode the missing-first case and both final-sum overflow orders already passed. The 15 remaining overflow cases raised `ComputeError: Int64 overflow`. Six cast cases raised `ComputeError: String to Int64 at position 0: expected a decimal integer`. |
| Additional behavioral tests copied into the archived P01 tree after implementation | 1 | 14 failed, 15 passed in 0.88 s. These included sibling errors, argument order, forbidden casts and the new deterministic diagnostics. The archive's package import path was checked. An earlier invocation from the working-tree directory exercised P02 and is excluded from the baseline. |

The new 101 tests passed, including the 30 exact-error cases above and 20 ordered sibling-tree cases checked in all three modes. `assert_fails` compares exact classes, messages and frame snapshots including physical storage. The generated property samples zero to eight nullable rows, simple or composite whole-frame keys, four potentially failing operands and three independent schema violations. It constructs nested siblings or separate aggregates in either order. Successful results remain covered by the per-group select property, Polars comparison and reduction reference models. Metadata tests compare hand-specified dtype and scalar/column form with actual evaluation and distinguish overflow on populated input from scalar overflow even on an empty input.

The invalid-schema instrumentation rejects calls to operand data access, evaluation, gathering, broadcast and reduction. The original `test_key_and_operand_evaluation` still observes exactly the key, revenue and margin expressions, once each. The original zero-row control still succeeds on nonempty groups and overflows on truly empty input. The scaling control counted 1,000 updates for 1,000 rows/500 groups and 2,000 updates for 2,000 rows/1,000 groups. Existing partition, scatter, numeric precision, Boolean extrema, final Int64 overflow and grouped window tests passed.

### Final commands

The following records use `UV_CACHE_DIR=/tmp/miniframe-p02.AXAvHqSK/cache`. Commands use the indicated Hypothesis profile where applicable. Pytest durations below are its own reported times. Other durations are wall times. The initial `uv sync --locked` exited 0 (0.20 s wall).

| Scope | Command | Profile | Exit | Result |
| --- | --- | --- | ---: | --- |
| target | `uv run --locked pytest -q tests/test_groupby.py tests/test_eval.py tests/test_grouped_context.py -k 'group_schema_error or forbidden_group_cast or group_validation_keeps or group_operand or invalid_group_schema or group_scalar_diagnostic'` | dev | 0 | 101 passed, 404 deselected in 1.55s |
| appendix | `uv run --locked pytest -q -p no:cacheprovider /tmp/miniframe-p02.AXAvHqSK/test_h6.py /tmp/miniframe-p02.AXAvHqSK/test_h7.py` | dev | 0 | 17 passed in 0.24s |
| cost | `uv run --locked pytest -q -s tests/test_complexity.py::test_group_sum_update_growth tests/test_groupby.py::test_key_and_operand_evaluation tests/test_grouped_context.py::test_zero_row_validation_is_skipped_when_groups_exist tests/test_grouped_context.py::test_row_local_operands_never_gather_groups tests/test_grouped_context.py::test_one_partition_serves_every_aggregate` | dev | 0 | 5 passed in 0.62s |
| affected | `uv run --locked pytest -q tests/test_groupby.py tests/test_grouped_context.py tests/test_eval.py tests/test_expr.py tests/test_expression_fuzz.py tests/test_expression_properties.py tests/test_aggregate.py tests/test_arithmetic.py tests/test_cast.py tests/test_compare.py tests/test_logic.py tests/test_reduction_contract.py tests/test_partition.py tests/test_partitioned_window.py tests/test_window.py tests/test_complexity.py tests/test_lazy_frame.py tests/test_lazy_optimizer.py tests/test_lazy_pushdown.py` | dev | 0 | 1964 passed in 114.84s (0:01:54) |
| ci | `uv run --locked pytest -q tests/test_groupby.py tests/test_grouped_context.py tests/test_eval.py tests/test_expression_fuzz.py tests/test_expression_properties.py tests/test_aggregate.py tests/test_arithmetic.py tests/test_cast.py tests/test_compare.py tests/test_logic.py tests/test_reduction_contract.py tests/test_partition.py tests/test_partitioned_window.py tests/test_window.py tests/test_lazy_frame.py tests/test_lazy_pushdown.py` | ci | 0 | 1700 passed in 460.33s (0:07:40) |
| full | `uv run --locked pytest -q` | dev | 0 | 3247 passed in 139.36s (0:02:19) |
| lint | `uv run --locked ruff check .` | — | 0 | All checks passed! (0.044 s wall) |
| format | `uv run --locked ruff format --check .` | — | 0 | 82 files already formatted (0.042 s wall) |
| mypy | `uv run --locked mypy miniframe tests` | — | 0 | Success: no issues found in 74 source files (0.823 s wall) |
| Scalar diagnostic probe | `uv run --locked pytest -q -p no:cacheprovider /tmp/miniframe-p02.AXAvHqSK/test_scalar_contexts.py` | — | 0 | 40 passed in 0.31 s |
| Whitespace | `git diff --check` | — | 0 | Clean |

cloc 2.10 measured 3,524 code lines in the original 22 Appendix A paths. Subtracting the 49-line test-only sort-merge implementation gives **3,475**. This conservative count already exceeds 3,000. The new expression metadata module adds 141 code lines outside the original file list. Total production code is 4,183 lines. P02 did not measure full CI-profile coverage or run a full mutation campaign.

### Isolated safeguard faults

Each selected node ran first on the clean copy and then with exactly one fault. All clean runs exited 0, all injected runs exited 1 with one behavioral failure, and each source file was restored. The scratch runner used the locked venv's `python -B -m pytest -q --tb=short -p no:cacheprovider <node>` under the dev profile. These are P02 checks, separate from instructor sabotage IDs and historical mutation scores.

| Fault | Catching node under tests/ | Clean / injected wall seconds | Observed failure |
| --- | --- | ---: | --- |
| Delay validation until after local operand evaluation | `test_groupby.py::test_group_schema_errors_precede_operand_computation[cumulative-and-product-schema-first-eager]` | 1.58 / 1.39 | Int64 overflow |
| Validate local operands only | `test_groupby.py::test_group_schema_errors_precede_operand_computation[cumulative-and-cast-schema-first-eager]` | 1.54 / 1.97 | String-to-Int64 parse failure |
| Validate the first aggregate only | `test_groupby.py::test_group_schema_errors_precede_operand_computation[missing-and-addition-data-first-eager]` | 1.69 / 1.32 | Int64 overflow |
| Skip the right subtree | `test_groupby.py::test_group_schema_error_in_sibling_subtree[deep-reference-left]` | 1.70 / 2.00 | String-to-Int64 parse failure |
| Accept invalid sum dtype | `test_groupby.py::test_group_schema_errors_precede_operand_computation[sum-and-product-schema-first-eager]` | 1.51 / 1.44 | Int64 overflow |
| Substitute a dtype for an unknown name | `test_groupby.py::test_group_schema_errors_precede_operand_computation[missing-and-addition-data-first-eager]` | 1.58 / 1.55 | Int64 overflow |
| Validate by evaluating on zero rows | `test_grouped_context.py::test_zero_row_validation_is_skipped_when_groups_exist` | 1.36 / 1.37 | False Int64 overflow on a real nonempty group |
| Type average rank as dense rank | `test_eval.py::test_group_operand_metadata_matches_execution[rank-average]` | 1.48 / 1.54 | Predicted Int64 instead of Float64 |
| Permit over in metadata analysis | `test_eval.py::test_group_operand_metadata_rejects_nested_over` | 1.45 / 1.23 | Expected ShapeError was absent |
| Drop global nested-over precedence | `test_grouped_context.py::test_nested_over_is_rejected[after-a-missing-column-reduced-filled]` | 1.60 / 1.44 | Unknown column displaced ShapeError |
| Permit forbidden casts in metadata | `test_groupby.py::test_forbidden_group_cast_preserves_compute_error[False]` | 2.15 / 1.71 | Int64 overflow displaced the forbidden-cast message |
| Discard pre-fold diagnostic evidence | `test_groupby.py::test_group_scalar_diagnostics_survive_constant_folding[null-decided-by-arithmetic]` | 1.30 / 1.68 | Optimized path reported Boolean column wording for the computed scalar |

## P03 verification

P03 started on clean `dev` at `fe5768c970f2a7ea45baad999306dae2297499cd`, with P00, P01 and P02 as its three local commits. The checkpoint collected 3,247 tests in 1.89 s. An archived copy of the commit independently passed all 3,247 tests. The 17 verbatim H6/H7 cases extracted from Appendix B passed on the checkpoint and the final test tree. The 12 P02 safeguard results remain recorded above. The patch adds test and design evidence for the existing implementation. The locked environment used Python 3.14.10 and uv 0.13.12. Commands, logs, individual fault diffs and the restored scratch copy are in `/tmp/miniframe-p03.El95eBYJ/`.

### Operator contracts and optimizer behavior

| Matrix | Coverage and primary checks in `tests/test_operator_contract.py` |
| --- | --- |
| Comparison | `test_comparison_contract` covers six operators by 25 ordered typed pairs. It checks ordinary projections, unused outputs in select and with-columns, and projections followed by a filter that removes all rows. `test_comparison_operand_forms`, `test_comparison_numeric_boundaries` and `test_comparison_all_null_columns` cover scalar orientation, Categorical columns and materialized/non-materialized Categorical scalars, typed and bare nulls, typed empty inputs, Unicode ordering, Int64 limits, mixed precision, NaN, infinities and signed zero. |
| Arithmetic and logic | `test_arithmetic_contract` covers 100 cases and `test_boolean_contract` covers 50. Hand-computed arithmetic values, a Kleene truth table and explicit dtype rules verify kernels, grouped metadata and known lazy inference. Operand and adversarial cases cover scalar wording, typed/bare nulls, two bare nulls, signed-zero division, overflow, precision and errors even when a Boolean operand decides the logical value. |
| Unary, cast and fill | `test_unary_contract` covers 20 cases. `test_cast_contract` covers 25 source/target pairs on nullable, empty and typed-null inputs with the exact forbidden-cast ComputeError. `test_fill_contract` covers 25 dtype/replacement cases, including empty inputs, no nulls and typed and bare nulls. Additional cases pin parsing, loss of precision, negation overflow and strict Float64 replacements. |
| Reductions and windows | `test_reduction_result_contract` covers 55 cases across eleven reductions. `test_window_result_contract` covers 60 cases across cumulative, rolling, rank and shift operations. Both check the result dtype, exact errors and small hand-computed examples in select, group aggregation and partitioned over. The existing independent numerical reduction suite also ran. |
| Generated cases | `test_generated_operator_contract` uses the active dev and CI Hypothesis profiles and three pinned examples. It varies the operator, explicit source types, scalar orientation, nullable rows, source height, an alias and a null predicate. It exercises both unused-output paths and keeps invalid generated expressions in the sample. |

The oracle uses public dtype families, cast and reduction tables, hand-computed values and Python scalar operations. It compares ordered schema, shape, row order and values. Public expectations classify NaN, and eager/plain/optimized results additionally agree bit for bit on floats. Exact exception classes and messages are checked in all three modes. Logical values and physical input buffers are checked before and after execution and explain.

`result_dtype` and `Schemas.of` were checked against successful results whenever they claimed a dtype. Grouped metadata was checked independently for type, scalar form, null evidence and exact schema diagnostics. `total_dtype` was checked on folded expressions, with positive proofs for Boolean operations, compatible comparisons, literals and null predicates and negative controls for invalid or failing children. `test_failing_expression_remains_observable` and `test_first_projection_error_survives` check pruning, cast/overflow precedence, missing columns and failing children. `test_unsafe_filters_preserve_the_rows_seen_by_later_predicates` checks the filtering context on both sides of a barrier. Separate checks cover zero-column height and a String scalar whose evaluation succeeds but whose repeated storage exceeds the offset limit. `test_safe_filters_are_combined` uses 18 authored merged predicates, retaining the source identity, hand-checked rows, two original filters, one optimized filter and populated/empty execution controls.

### Folding and the grouped metadata seam

The selected successful constant fixtures check pre/post-fold metadata and scalar values, then run select, group aggregation and aggregate over. The direct-neutral and computed-neutral Boolean cases preserve their distinct grouped diagnostics even when both evaluate to a typed null. A parsing failure still precedes a later operand error in select and over. Grouped evaluation reports the metadata violation first. The target run includes the existing single-evaluation and zero-row checks.

For the post-evaluation call in `_fold_node`, foldable nodes have literal children, including aliased literals. A successful comparison's compatibility is independent of the raw String representation of a Categorical scalar. Arithmetic and Boolean operations validate the kernel's input domains, and casts and fills validate the same type pair or replacement as grouped metadata. The null and Boolean flags affect diagnostic representation and are preserved by folding. A scratch probe checked 10,556 scalar expressions, including 2,786 successful evaluations (1,640 null results) and 7,770 deferred failures. The locked interpreter ran `folding_probe.py` in 2.856 s wall (exit 0). Grouped metadata outcomes and scalar evaluation were identical before and after folding in this probe. Successful null-producing folds completed the post-evaluation metadata call in the probe. Failed evaluations stayed deferred.

### Instructor S58 replay

The exact Appendix C diff applied verbatim with `git apply` in the isolated copy. An initial extraction trimmed the final blank context line and failed the apply check. The recorded replay used the complete diff from the report. It changes only the comparison proof, removing `and comparable(a, b)`. The changed source was checked against the exact expected edit. The pytest command below ran in `fault-tree` with `PYTHONPATH` set to that directory and `HYPOTHESIS_PROFILE=dev`. The imported package path was verified.

```sh
/home/alysseum17/MiniFrame/.venv/bin/python -B -m pytest -q --tb=short -p no:cacheprovider \
  'tests/test_operator_contract.py::test_comparison_contract[gt-String-Int64]' \
  'tests/test_operator_contract.py::test_comparison_contract[eq-Boolean-Float64]' \
  'tests/test_operator_contract.py::test_comparison_contract[ne-Categorical-Boolean]' \
  'tests/test_operator_contract.py::test_comparison_contract[eq-String-Categorical]'
```

The clean run passed all four nodes in 0.75 s (exit 0, 2.173 s wall). With S58 active, three nodes failed and the compatible String/Categorical control passed in 0.91 s (exit 1, 2.819 s wall). Each failure was `DID NOT RAISE SchemaError` in optimized collect after eager and plain collect raised the expected exception. An explicit String/Int64 query probe confirmed that the unused comparison disappeared from the optimized plan. Plain collect still raised `cannot compare String with Int64`, while optimized collect returned `[(1,), (2,)]` from the faulted copy. Both modes raised the exact error on the clean copy. The source was restored and verified byte for byte.

### Independent safeguard faults

Each row used the same locked interpreter and pytest options as S58, substituting the stated node or nodes. Every clean selection exited 0. Every faulted selection exited 1 with the listed behavioral or structural mismatch. Each source was restored immediately and checked against the working copy. These faults are separate from the instructor ledger. S57 admits Boolean/numeric comparisons in the shared kernel/proof rule. S63 misstates the dtype of Int64 division. The matrix exercises both contracts. Full replay of those instructor patches remains at P10.

| Isolated edit | Catching node under `tests/` | Clean / fault wall | Observed mismatch |
| --- | --- | --- | --- |
| In `compare.comparable`, replace the unordered text pair with `left is String and right is Categorical` | `test_operator_contract.py::test_comparison_contract[eq-Categorical-String]` | 2.205 / 1.738 s | Eager raised `cannot compare Categorical with String`. |
| In arithmetic `result_dtype`, add `or left is right is Int64` to the Float64 condition | `test_operator_contract.py::test_arithmetic_contract[add-Int64-Int64]` | 2.122 / 2.376 s | The result schema reported Float64 for Int64 addition. |
| In lazy `result_dtype`, drop the all-Int64 condition for non-division numeric arithmetic | `test_operator_contract.py::test_arithmetic_contract[mul-Int64-Float64]` | 2.217 / 2.197 s | The inference claimed Int64 for a successful Float64 result. |
| In `total_dtype`, certify addition of two proven Int64 expressions | `test_operator_contract.py::test_failing_expression_remains_observable[add-overflow]` | 1.992 / 2.533 s | Optimized pruning erased `Int64 overflow`. |
| In `total_dtype`, certify any cast with a proven operand | `test_operator_contract.py::test_failing_expression_remains_observable[parse-integer]` | 2.157 / 2.327 s | Optimized pruning erased the String-to-Int64 parse error. |
| In `total_dtype`, certify and/or when both operand proofs return any dtype | `test_operator_contract.py::test_boolean_contract[and-Int64-Boolean]`, `test_operator_contract.py::test_boolean_contract[or-Boolean-String]` | 2.499 / 2.686 s | Optimized pruning erased `expected Boolean dtype, got Int64` and `expected Boolean dtype, got String`. |
| In `total_dtype`, certify null predicates without recursing into the operand | `test_operator_contract.py::test_failing_expression_remains_observable[overflow-child]` | 2.556 / 2.052 s | Optimized pruning erased overflow beneath `is_null`. |
| Remove the `is_total_output` guard from `_projection_sources` | `test_operator_contract.py::test_first_projection_error_survives[cast-first]` | 1.909 / 2.476 s | Filtering first hid the cast parse error. The later String/Int64 comparison error surfaced instead. |
| In `_rewrite_filter`, allow schema-known predicates to merge without the Boolean totality proof | `test_operator_contract.py::test_unsafe_filters_preserve_the_rows_seen_by_later_predicates` | 2.291 / 2.253 s | The cast saw the previously rejected row and raised the position-0 parse error. |
| In `_fold_node`, construct `_Literal(result)` with default diagnostic metadata | `test_operator_contract.py::test_grouped_and_ordinary_constant_null_diagnostics[computed-neutral]` | 1.757 / 2.029 s | `expected numeric dtype, got Boolean` displaced `expected a numeric operand, got bool`. |
| In `_rewrite_filter`, merge predicates with `or` | `test_lazy_optimizer.py::test_safe_filters_are_combined[after-folding]` | 2.209 / 2.442 s | The authored predicate detected OR in place of AND after the constants folded. |

### Validation commands

The recorded commands used `UV_CACHE_DIR=/tmp/miniframe-p03.El95eBYJ/cache` where applicable. Pytest rows report its measured time and other rows report wall time. The archived checkpoint command ran from `checkpoint-tree` with `PYTHONPATH` set to that tree and `HYPOTHESIS_PROFILE=dev`. The broader CI selection began before the last test-only changes to the comparison rows and the ordering of the Boolean assertions. The final operator-contract module also ran under the CI profile.

| Scope | Command | Exit | Result |
| --- | --- | ---: | --- |
| Archived checkpoint | `/home/alysseum17/MiniFrame/.venv/bin/python -B -m pytest -q -p no:cacheprovider` | 0 | 3247 passed in 206.85s (0:03:26) |
| Targeted | `env HYPOTHESIS_PROFILE=dev uv run --locked pytest -q tests/test_operator_contract.py tests/test_lazy_optimizer.py tests/test_groupby.py::test_key_and_operand_evaluation tests/test_groupby.py::test_group_scalar_diagnostics_survive_constant_folding tests/test_grouped_context.py::test_zero_row_validation_is_skipped_when_groups_exist` | 0 | 774 passed in 8.53s |
| Verbatim Appendix B H6/H7 | `env HYPOTHESIS_PROFILE=dev uv run --locked pytest -q -p no:cacheprovider /tmp/miniframe-p03.El95eBYJ/test_h6.py /tmp/miniframe-p03.El95eBYJ/test_h7.py` | 0 | 17 passed in 0.66s |
| Affected dev | `env HYPOTHESIS_PROFILE=dev uv run --locked pytest -q tests/test_operator_contract.py tests/test_lazy_frame.py tests/test_lazy_optimizer.py tests/test_lazy_pushdown.py tests/test_eval.py tests/test_expr.py tests/test_expression_fuzz.py tests/test_expression_properties.py tests/test_groupby.py tests/test_grouped_context.py tests/test_partition.py tests/test_partitioned_window.py tests/test_window.py tests/test_reduction_contract.py tests/test_aggregate.py tests/test_arithmetic.py tests/test_cast.py tests/test_compare.py tests/test_logic.py tests/test_complexity.py tests/test_column.py tests/test_dtype.py` | 0 | 2817 passed in 176.91s (0:02:56) |
| Affected CI | `env HYPOTHESIS_PROFILE=ci uv run --locked pytest -q tests/test_operator_contract.py tests/test_lazy_frame.py tests/test_lazy_pushdown.py tests/test_eval.py tests/test_expression_fuzz.py tests/test_expression_properties.py tests/test_groupby.py tests/test_grouped_context.py tests/test_partition.py tests/test_partitioned_window.py tests/test_window.py tests/test_reduction_contract.py tests/test_aggregate.py tests/test_arithmetic.py tests/test_cast.py tests/test_compare.py tests/test_logic.py tests/test_column.py tests/test_dtype.py` | 0 | 2553 passed in 627.86s (0:10:27) |
| Final operator-contract module in CI | `env HYPOTHESIS_PROFILE=ci uv run --locked pytest -q tests/test_operator_contract.py` | 0 | 586 passed in 9.37s |
| Full dev | `env HYPOTHESIS_PROFILE=dev uv run --locked pytest -q` | 0 | 3833 passed in 203.34s (0:03:23) |
| Ruff | `uv run --locked ruff check .` | 0 | All checks passed! (0.092 s) |
| Format | `uv run --locked ruff format --check .` | 0 | 83 files already formatted (0.077 s) |
| mypy | `uv run --locked mypy miniframe tests` | 0 | Success: no issues found in 75 source files (1.271 s) |
| Whitespace | `git diff --check` | 0 | Clean (0.008 s) |

Full CI-profile coverage belongs to P04. P10 owns the remaining instructor replay gate, and the release mutation campaign is tracked separately.

## P04 verification

The clean checkpoint was `dev` at `267ec475b355a895733709815009fe70100614e9` with P00–P03 committed. It collected 3,833 tests and the seventeen H6/H7 extracts passed on the checkpoint. P03's production tree matches P02, and its S58 and eleven focused fault results remain recorded above. P04 adds test and documentation evidence for the existing algorithms. Logs, exact diffs, scripts, source hashes, coverage JSON and the restored scratch copy are in `/tmp/miniframe-p04.PLNqHQmk/`.

### What the cost gates cover

`tests/instruction_monitor.py` acquires an available CPython 3.14 monitoring slot, preferring unreserved IDs, and registers `INSTRUCTION` for a single synchronous call. An absolute code filename must resolve under the imported MiniFrame package. A filename lookup is cached for the measurement's lifetime, so nested helpers, methods, comprehensions and generators count without resolving paths on each event. Events in other threads and Python files outside MiniFrame are excluded. Workload and oracle construction, assertions and reporting take place outside the measured call. The helper releases only its own slot in `finally`. CPython 3.14 clears the slot's events and callbacks as part of release. Tests exercise repeated measurements, a nested column comprehension, an external caller, assertion and other exceptions, a peer monitoring tool and exhaustion of available IDs.

The older join and partition counters observe key equality, the sort counter observes calls to the ordering predicate, and the rolling and grouped counters observe accumulator or deque work. A scan can leave every one of those counts intact while still doing more work. The instruction counts include the Python instructions in those scans, even on one source line. C-level list copying and membership can consume growing work per Python instruction. Normalized-key equality accounting and the opt-in CSV timing gate cover those seams. Passing an independent functional oracle establishes the result for the workload. Work bounds and time ratios are finite-size regression evidence.

| Workload | Input and independent result check |
| --- | --- |
| Hash join pairs and public join | Both inputs grow from 1,000 to 2,000 rows. Two copies of each shared key give at most two matches per input row. Nulls and unmatched keys are present on both sides. Expected pairs or materialized rows follow left order, right match order and right-only tail order. Output grows from 2,000 to 4,000 rows. |
| Partition and grouped aggregation | 1,000 and 2,000 interleaved rows with two key columns, null keys, and 100 and 200 groups. The partition oracle checks all IDs, first rows and membership. Group totals sum a nullable integer expression from its expected row memberships, with metadata and row-local preparation inside the counted public call. |
| Rolling | Sum and max on Int64 and mean and min on Float64. The window grows from 250 to 500 and the validity threshold from 125 to 250. Nullable repeated values and initial partial windows are checked against the existing independent per-window reference. |
| Sort | Stable Python ordering over 1,000 and 2,000 shuffled rows with duplicate keys and nulls. The 2.7 instruction bound allows margin over the 2.20 ratio for n log n when n doubles. |
| Unique and CSV instructions | 1,000 and 2,000 rows. Unique checks first occurrence as cardinality doubles. Explicit-schema CSV checks all typed rows, quotes and nulls, with input prepared before counting. Both are supplementary Python-work checks. |
| Distinct comparison accounting | `test_unique_normalized_key_growth` checks direct indices, frame unique with and without a subset, and Series unique. `test_composite_unique_normalization_growth` adds fixed-width composite Float64, String and Categorical keys, signed zeros, repeated NaNs and nulls. `test_distinct_count_normalized_key_growth` separately checks the Series, select and grouped accumulator paths. The wrapper preserves the normalized hash and equality. Positive comparisons are bounded by 4n per component and by 3× growth. |

### Clean instruction and equality counts

Each instruction-count workload runs at 1,000 and 2,000 rows. The two clean instruction columns below match the run with `COVERAGE_CORE=sysmon` and branch recording in all 22 measurements. The targeted coverage file contains 4,092 recorded arcs across 32 measured files.

| Operation | Instructions at 1,000 | Instructions at 2,000 | Growth | Bound |
| --- | ---: | ---: | ---: | ---: |
| Hash join pairs | 527,514 | 1,055,514 | 2.001× | <2.6× |
| DataFrame full join | 2,699,833 | 5,400,333 | 2.000× | <2.6× |
| Partition | 454,941 | 910,841 | 2.002× | <2.6× |
| Grouped sum | 909,219 | 1,814,888 | 1.996× | <2.6× |
| Rolling sum Int64 | 555,492 | 1,110,200 | 1.999× | <2.6× |
| Rolling mean Float64 | 620,458 | 1,240,108 | 1.999× | <2.6× |
| Rolling min Float64 | 1,032,735 | 2,068,577 | 2.003× | <2.6× |
| Rolling max Int64 | 977,202 | 1,956,525 | 2.002× | <2.6× |
| Stable sort | 1,586,493 | 3,332,863 | 2.101× | <2.7× |
| DataFrame unique | 423,925 | 847,288 | 1.999× | <2.6× |
| CSV read | 843,132 | 1,684,632 | 1.998× | <2.6× |

For each of the four single-key unique paths and each of the three separate n_unique paths, the normalized-key counter recorded **500 and 1,000** comparisons (2.000×). Composite unique recorded **1,497 and 2,997** (2.002×) with 501 and 1,001 retained rows. The original key, comparator, accumulator and deque counters all passed on the clean implementation.

### Opt-in CSV timing

The separately verified opt-in command explicitly replaces pytest's default benchmark exclusion.

```sh
env HYPOTHESIS_PROFILE=dev uv run --locked pytest -q -s -o addopts=--import-mode=importlib tests/benchmarks/test_csv_growth.py::test_read_csv_runtime_growth
```

The final workload reads files of 180,012 and 720,012 bytes from local tmpfs. The two typed columns contain single-character numeric values and nullable text, including a quoted empty string. Every sample checks the complete decoded schema, shape and row order outside the timer and releases the result before the next read. Each file is read once outside the timer to warm it before a sample. The order alternates small/large, large/small, small/large. The timing test uses production-mode Column construction.

The paired runs used Linux 7.3.7-2-cachyos x86-64, Intel Core i5-13500H, 16 logical CPUs, CPython 3.14.10 and uv 0.13.12. No P04 pytest, coverage or replay job overlapped the timing. Each timing run reported no trace function and six empty monitoring slots. The host was shared, with load averages before and after the paired sequence recorded in `csv-pair-load-start.log` and `csv-final-load-end.log`. The <8 bound was set before either replay.

| Run | 40,000 rows, seconds | 160,000 rows, seconds | Best-of-three growth | Exit |
| --- | --- | --- | ---: | ---: |
| Working-tree opt-in | 0.408520, 0.202520, 0.227471 | 0.909215, 1.133540, 0.834095 | 4.119× | 0 |
| Isolated clean | 0.228958, 0.381198, 0.348617 | 0.899931, 0.820905, 1.033487 | 3.585× | 0 |
| Isolated S53 | 3.044716, 2.979593, 3.269780 | 79.044179, 56.523308, 50.487487 | 16.944× | 1 |

S53 applied verbatim. Clean and faulted output checks passed at both sizes in all samples. The fault hit the ratio assertion only, after all six reads, in 197.60 s (exit 1). Its supplemental Python counts were 845,132 and 1,688,632, giving the same 1.998× growth as the clean supplementary gate. This is the measured distinction between Python work and native copying.

The preliminary calibration used multi-character fields with files of 320,012 and 1,280,012 bytes. Its clean small samples were 0.249714, 0.266316 and 0.270581 s. Its clean large samples were 1.062255, 1.047362 and 1.030863 s. The clean ratio was 4.128× and the faulted run was interrupted (exit 130) before it reported samples. It was excluded from replay evidence. The final fixture retains both sizes, quote and null cases, and the original <8 bound. Using single-character fields limits the time spent copying distinct string objects during the faulted replay.

### Instructor replay

Each Appendix C diff applied verbatim in `fault-tree`. The runner confirmed the imported package path, checked the changed source and restored every production file byte for byte after the run. `replays.json` records the HEAD, original SHA-256, exact commands, status and wall times for each pair. To reproduce a listed selection, use the following prefix from the scratch tree, with the stated node IDs appended. The S53 scratch command also sets `-o addopts=--import-mode=importlib`.

```sh
env PYTHONPATH="$PWD" HYPOTHESIS_PROFILE=dev /home/alysseum17/MiniFrame/.venv/bin/python -B -m pytest -q -s --tb=short -p no:cacheprovider
```

| ID | Exact selection under `tests/` | Clean / faulted | Measurement that rejected the fault |
| --- | --- | --- | --- |
| S53 | `benchmarks/test_csv_growth.py::test_read_csv_runtime_growth` | 1 passed / 1 failed, 6.646 / 198.429 s wall | 16.944× fourfold-input time growth exceeded <8 after all decoded rows matched. |
| S54 | `test_complexity.py::test_unique_normalized_key_growth`, `test_complexity.py::test_composite_unique_normalization_growth`, `test_instruction_growth.py::test_unique_instruction_growth`, `test_complexity.py::test_distinct_count_normalized_key_growth` | 9 passed / 5 failed, 4 passed, 2.506 / 3.417 s wall | All four single-key paths retained the right rows and exceeded the equality bound at 250,000 and 1,000,000 comparisons (4.000×). Composite unique did likewise at 251,497 and 1,002,997 (3.988×). Unwrapped Python instruction growth remained 1.999× and the three n_unique controls passed. |
| S55 | `test_instruction_growth.py::test_hash_join_instruction_growth`, `test_complexity.py::test_hash_join_key_comparison_growth` | 3 passed / 3 failed, 5.412 / 18.266 s wall | Pairs 4,518,038 to 17,036,538 (3.771×), public join 6,690,357 to 21,381,357 (3.196×). Both preserved the ordered output. The older counter also failed at 375,753 and 1,501,503 comparisons. |
| S59 | `test_instruction_growth.py::test_hash_join_instruction_growth`, `test_complexity.py::test_hash_join_key_comparison_growth` | 3 passed / 2 failed, 1 passed, 5.567 / 29.960 s wall | Pairs 7,527,427 to 29,055,427 (3.860×), public join 9,699,746 to 33,400,246 (3.443×). The rescan left ordered output and the old 1,000 and 2,000 key comparisons intact. |
| S60 | `test_instruction_growth.py::test_rolling_instruction_growth[sum-int]`, `test_complexity.py::test_rolling_total_update_growth` | 5 passed / 1 failed, 4 passed, 4.605 / 26.037 s wall | Sum 12,620,617 to 49,302,950 (3.907×). The independently computed sums agreed and all four old add/remove counts passed. |
| S61 | `test_instruction_growth.py::test_group_instruction_growth`, `test_complexity.py::test_group_partition_key_comparison_growth`, `test_complexity.py::test_group_sum_update_growth` | 4 passed / 2 failed, 2 passed, 3.136 / 6.215 s wall | Partition 1,133,591 to 3,598,141 (3.174×), aggregation 1,587,869 to 4,502,188 (2.835×). Membership, row mapping and aggregate values matched. Older key and accumulator counts passed at 1,000 and 2,000 each. |

The clean selections exited 0 and the faulted selections exited 1. Measurements were printed only after the independent output assertions passed. All four replayed Python fast-path faults failed at the 2.6× instruction assertion, and the S54 and S53 gates identified their respective native-level costs.

### Independent neighboring slowdowns

Each change ran on its own copy of the clean source with the same command prefix and listed selection. All selected clean tests exited 0, each faulted selection exited 1, and the production files were restored. The checks agreed with the complete expected outputs before rejecting the added work.

| Production edit in scratch | Catching nodes under `tests/` | Clean / faulted wall | Observed failure |
| --- | --- | --- | --- |
| In `reduce_groups`, enumerate and filter the full `partition.group_ids` for each reduction group instead of iterating its saved row indices. | `test_instruction_growth.py::test_group_instruction_growth[aggregation]`, with `test_complexity.py::test_group_sum_update_growth` as a control | 2.366 / 3.942 s | 1,805,624 to 5,407,693 instructions (2.995×). The accumulator-update counter passed. |
| Replace the bottom-up merge loop in `argsort` with stable insertion sort using the same `_precedes` predicate. | `test_instruction_growth.py::test_sort_instruction_growth`, `test_complexity.py::test_sort_comparison_growth` | 3.332 / 37.319 s | 19,433,838 to 78,239,411 instructions (4.026×), including necessary stable reorder work. The original comparison bound also failed. |
| Replace the monotonic queue in `_rolling_extreme` with a fresh `Extreme` and a scan of every active window, preserving valid counts and first-observation ties. | `test_instruction_growth.py::test_rolling_instruction_growth[min-float]`, `test_instruction_growth.py::test_rolling_instruction_growth[max-int]` | 3.993 / 208.832 s | Min 54,689,519 to 218,434,882 instructions (3.994×). Max 48,976,723 to 195,475,543 (3.991×). The exact independent windows still agreed. |

### Integration gates

All verification was local. The default test run continued to exclude the benchmark directory. The scoped sys.monitoring coverage check records branches without applying the package-wide threshold to a selection of tests. The complete CI-profile run uses the project's configured 90% coverage gate. The following commands used `UV_CACHE_DIR=/tmp/miniframe-p04.PLNqHQmk/cache` where applicable. Pytest times are its own reported durations. The remaining timings are wall times.

| Scope | Exact command | Exit | Result |
| --- | --- | ---: | --- |
| Complexity and ownership | `env HYPOTHESIS_PROFILE=dev uv run --locked pytest -q -s tests/test_instruction_growth.py tests/test_complexity.py` | 0 | 40 passed in 17.68s |
| Whole-path tests with sys.monitoring branch coverage | `env HYPOTHESIS_PROFILE=dev COVERAGE_CORE=sysmon COVERAGE_FILE=/tmp/miniframe-p04.PLNqHQmk/target.coverage uv run --locked coverage run --branch -m pytest -q -s tests/test_instruction_growth.py` | 0 | 16 passed in 17.85s |
| Affected modules | `env HYPOTHESIS_PROFILE=dev uv run --locked pytest -q tests/test_instruction_growth.py tests/test_complexity.py tests/test_join.py tests/test_partition.py tests/test_groupby.py tests/test_grouped_context.py tests/test_window.py tests/test_partitioned_window.py tests/test_sort.py tests/test_aggregate.py tests/test_reduction_contract.py tests/test_series.py tests/test_frame.py tests/test_csv_io.py tests/test_csv_writer.py tests/test_operator_contract.py` | 0 | 2092 passed in 81.86s (0:01:21) |
| Verbatim instructor H6/H7 | `env HYPOTHESIS_PROFILE=dev uv run --locked pytest -q -p no:cacheprovider /tmp/miniframe-p04.PLNqHQmk/test_h6.py /tmp/miniframe-p04.PLNqHQmk/test_h7.py` | 0 | 17 passed in 0.31s |
| Full dev | `env HYPOTHESIS_PROFILE=dev uv run --locked pytest -q` | 0 | 3857 passed in 160.94s (0:02:40) |
| Full CI-profile branch coverage | `env HYPOTHESIS_PROFILE=ci COVERAGE_FILE=/tmp/miniframe-p04.PLNqHQmk/integration.coverage uv run --locked pytest --cov=miniframe --cov-branch` | 0 | 3857 passed in 639.57s (0:10:39) |
| Coverage JSON | `env COVERAGE_FILE=/tmp/miniframe-p04.PLNqHQmk/integration.coverage uv run --locked coverage json -o /tmp/miniframe-p04.PLNqHQmk/integration.json` | 0 | Wrote JSON report to /tmp/miniframe-p04.PLNqHQmk/integration.json (0.893 s wall) |
| Clean opt-in timing | `env HYPOTHESIS_PROFILE=dev uv run --locked pytest -q -s -o addopts=--import-mode=importlib tests/benchmarks/test_csv_growth.py::test_read_csv_runtime_growth` | 0 | 1 passed in 6.26s |
| Ruff | `uv run --locked ruff check .` | 0 | All checks passed! (0.049 s wall) |
| Formatting | `uv run --locked ruff format --check .` | 0 | 86 files already formatted (0.056 s wall) |
| Mypy | `uv run --locked mypy miniframe tests` | 0 | Success: no issues found in 78 source files (0.683 s wall) |
| Whitespace | `git diff --check` | 0 | Clean (0.006 s wall) |

| Coverage methodology | P00 baseline | P04 integration |
| --- | ---: | ---: |
| Statements | 3,240/3,253 (99.60%) | 3,387/3,403 (99.53%) |
| Branches | 1,247/1,264 (98.66%) | 1,317/1,336 (98.58%) |
| Combined | 4,487/4,517 (99.34%) | 4,704/4,739 (99.26%) |

The reported combined percentage decreased by about 0.07 percentage points before rounding. P01 and P02 changed the production denominator, including the grouped metadata validator and deferred-error handling. Matching the current uncovered locations to baseline source identified three newly uncovered statements and two branch arcs in `expr_schema.py` at the unknown-node and unmatched-dispatch exits. The supported expression builders produce known nodes and valid unary operators. Group evaluation walks the tree before metadata analysis. One further newly uncovered statement and arc are the non-`Scalar` fallback in `lazy/optimizer.py::_fold_node`. The guarded fold candidates use literal operands and their successful evaluator paths return a `Scalar`. These locations were inspected in the integration result. The coverage configuration and exclusions are the same, and the 90% gate passed with 3,857 tests.

The remaining instructor replay gate and full mutation campaign stay at their later checkpoints.

## P05 verification

P05 started on clean `dev` at `4c6cb3938b9ead98226771d93ca9e2f671f1fa6b` with P00–P04 committed and no working-tree changes. The production tree is unchanged by P05. Everything below is new targeted evidence. No mutmut command, mutation campaign, sabotage campaign, benchmark run or CI-profile coverage run was executed. The 3,857-test and 99.26% coverage figures above remain the P04 checkpoint.

### Oracle kinds

| Kind | What it establishes | Where |
| --- | --- | --- |
| Row-local independent model | The value of each row from that row alone. It cannot express a node that reads other rows of its context. | PP4 `row_trees`, `tree_cases` in `test_generated_trees_match_rows_and_polars`, both unchanged |
| Whole-context independent model | The value of every node computed on the rows of its context: the frame in select, one group in agg and over. Groups come from dictionaries of key tuples and windows from list slices. Sums use exact integers and fractions as design doc 8.5 states. | `tests/contextual_reference.py` |
| External differential | Polars 2.1.0 on the shared value domain, with explicit adaptations only where the register documents a difference | `to_polars` in `tests/contextual.py` |
| Metamorphic | Agreement of two forms of one engine, such as agg and a per-group select. A defect shared by both forms passes. | PP1 `test_evaluation_contexts_agree`, `test_partition_equivalence`, unchanged |
| Eager, plain lazy and optimized equivalence | The three execution modes agree. A kernel defect gives the same wrong value in all three. | `check_case` runs all three modes and compares each with the independent expectation |

### Contextual generator

`tests/contextual.py` holds a neutral `Node`. Each node carries an operation, its logical dtype, its scalar or column shape, its children and parameters: literal, fill value, window width, `min_periods`, shift, rank method and direction, and over keys. A `Signature` table restates the public type rules of design doc 4.5, 5.2 and 8.5. The generator never calls `result_dtype`, `grouped_operand_types`, `reduction_spec` or any other production validator. The recursive generator draws a window kind (cumulative, rolling, rank, shift) before its dtype variant and prefers row-local operations for Boolean nodes. Over is never placed inside another over operand or a grouped aggregate. `to_miniframe` uses only the public `Expr` API. `to_polars` translates the same node independently. The Python model is a third consumer of the same description.

The generated operations are `+ - * /`, unary minus, the six comparisons including String with Categorical, Kleene `& | ~`, `is_null`, `is_not_null`, `fill_null` and five casts. Contextual operations are all 11 reductions, `cum_sum/min/max`, `rolling_sum/mean/min/max` with widths 1–5 and `min_periods` of None or 0..width, shifts of −4..4, and all five rank methods in both directions. Over uses single, composite and computed (`col("a").is_null()`) keys. Frames have 0–12 rows with explicit dtypes. The columns are String and Int64 keys with nulls, two Int64 columns, Float64, Boolean, String and Categorical. Each column is mixed, valid, all-null or constant. Key tuples come from a pool of 2–5, so groups repeat and interleave.

| Domain | Values | Oracles |
| --- | --- | --- |
| Shared | Integers −4..4, Float64 multiples of 0.5, no division | Python model, then Polars |
| Exceptional | Adds ±2^62, NaN, ±inf, −0.0 and division | Python model only, including `ComputeError("Int64 overflow")` |

The Polars translation adapts only where the documented contract requires it. Deviations 09 and 17 make MiniFrame spread a scalar operand of a reduction or window over its context, so the translation wraps it in `pl.repeat(x, pl.len())`. That works in select, `group_by().agg()` and over. Counts, lengths, distinct counts and non-average ranks are UInt32 in Polars and Int64 by contract, so those nodes are cast explicitly. A scalar root in select is repeated to the frame height as design doc 4.5 states. The Polars comparison treats −0.0 as 0.0. Without division, the sign of zero is observable only through MiniFrame's first-tie rule (deviation 11), which the Python model checks exactly. Float64 values agree with Polars to `rel_tol=1e-9`. With the Python model they match exactly by sign and NaN class, except below `std` or `var`, where `rel_tol=1e-12` covers differences in the final rounding of the square root. No difference was excluded after it was observed, and no new deviation was found or registered.

### Context and fault coverage

`check_case` derives the expected ordered schema, height, width and every value from the input data and the neutral tree. The MiniFrame result is never used to shape the expectation. Each case runs select, with_columns or `group_by(keys).agg` in eager, plain lazy and optimized lazy modes. It checks frame consistency and a logical and physical input snapshot taken before and after. Agg expectations check first-occurrence group order and the first row's key values. Over expectations check group membership and scatter back to input positions. Shared-domain cases also compare with Polars. The tests in `test_contextual_oracles.py` are:

| Test | Collected items × dev examples | Content |
| --- | ---: | --- |
| `test_generated_contextual_trees_match_independent_oracles` | 4 × 100 | select or with_columns and agg, in both domains |
| `test_pinned_contextual_forms` | 136 × 1 | 17 forms × 2 contexts × interleaved, singleton, empty and all-null frames |
| `test_pinned_grouped_forms` | 48 × 1 | 6 aggregate-rooted forms × 2 key sets × 4 frames |
| `test_generated_invalid_contextual_structures` | 5 × 100 | Nested over in window over and in aggregate over, over in agg, non-aggregate agg root, non-window over root |
| `test_generated_non_numeric_reductions` | 7 × 100 | Exact `SchemaError` for numeric reductions, `cum_sum` and rolling sum and mean on Boolean, String and Categorical |
| `test_reference_model_matches_hand_computed_values` | 1 × 1 | Hand-computed values for the interleaved frame |

The pinned forms are the six report forms: `cum_sum`, `shift(1)`, `sum().over`, `max().over`, `cum_sum().over` and `rolling_sum(2, 1).over`. Eleven nested forms follow: arithmetic before rolling, arithmetic after a window, a cumulative result reduced in a group, a shift of a derived value, a reduction of a window, a reduced value compared with a row, two contextual subtrees combined, a scalar spread before a reduction and into a window, a computed null key, and average ranks with ties. The last one keeps the F6 counterexample, which only the generated property found in the first fault run. Invalid expectations come from the documented `ShapeError` and `SchemaError` messages and are checked in all three modes. Polars is not used for them because it accepts nested over (deviation 10).

### Generator reach

Reproduce the diagnostic with:

```sh
uv run --locked python tests/contextual_reach.py --samples 2000 --seed 20261209
```

It draws `contextual_cases` 500 times for each of select/shared, select/exceptional, agg/shared and agg/exceptional, with local seeds 20261209–20261212, using `Phase.generate` and no database. It evaluates only the Python model, to count windows and failing values. Repeated runs gave identical output. The dev profile (100 examples) and ci profile (500) remain random with shrinking.

| Measure over 2,000 sampled trees | Initial | Final |
| --- | ---: | ---: |
| Depth 2 / 3 / 4 / 5 / 6 | 39.5 / 21.4 / 17.4 / 12.6 / 0.6% | 23.0 / 32.0 / 22.9 / 17.9 / 0.9% |
| Trees with two or more nested contextual levels | 45.8% | 65.7% |
| Window anywhere / over anywhere | 38.1% / 13.9% | 50.9% / 24.2% |
| Row-local operation anywhere | 19.8% | 31.4% |
| Rolling width 1 among rolling nodes | 46.3% | Widths 1–5 each 13–25% |
| Key sets with one group / interleaved groups | 46.3% / 28.8% | 26.0% / 50.8% |
| Polars comparison with a contextual node | 43.9% | 47.0% |

The initial run showed shallow trees, Hypothesis's bias toward width 1 and a single group, rare over, and window kinds outnumbered by their dtype variants. Window widths, levels, root dtypes and the window kind are now drawn from ordered sets, key pools hold at least two tuples, and over has a fair weight. Nothing is filtered, assumed or excluded after generation.

Final distributions: depth 1 3.2%. Node counts of 2, 3, 4 and 5 take 22.4%, 29.6%, 19.1% and 14.8%, and the largest has 15 nodes. Each of the 11 reductions appears in 3.7–17.6% of trees. Shift 22.2%, rank 8.9%, `cum_*` 7.1–9.3% each, `rolling_*` 0.9–3.1% each. Row-local kinds per tree: arithmetic 9.7%, cast 8.7%, comparison 6.1%, `fill_null` 5.5%, Kleene logic 3.6%, negation 3.6%, null predicate 1.1%. Division appears in 0.2% of trees, all in the exceptional domain. Root families: aggregate 59.9%, over 14.5%. Common nesting chains: aggregate over a window in 15.2% of trees, aggregate over an aggregate in 9.2%, over an aggregate in 8.1%. 610 reduction nodes and 399 window nodes receive a scalar operand that must be spread over the context.

Frame heights: 0 (10.8%), 1 (11.6%), 2 (12.3%), 3–11 (46.5%) and 12 (18.7%). 65.8% of frames have an all-null operand column and 62.4% a partly null one. Of the 1,506 evaluated key sets, 32.7% are composite, 4.4% computed, 54.2% contain a null-key group, 34.4% contain a singleton group and 50.8% interleave. Group counts are 0 (11.7%), 1 (26.0%), 2 (42.4%), 3 (12.9%), 4 (5.3%) and 5 (1.7%).

160 trees contain a rolling node. In 88.8% a window is partial and in 45.6% a window drops a row. In the earlier run with the same seeds, before Boolean nodes preferred row-local operations, the figures were 139 trees, 92.8% and 61.9%. Expected outcomes: 1,000 shared cases with values, 990 exceptional cases with values, and 10 with `ComputeError("Int64 overflow")`. The property compares 47.0% of trees with Polars and the Python model through a contextual node, and 47.5% with the Python model only. Row-local-only trees are 5.5%. Invalid structures are generated by the separate kind-parametrized properties, so every invalid kind runs in every run.

Limitations: comparisons, logic and null predicates reach 1–6% of contextual trees. PP4 and `tree_cases` remain their dense row-local coverage. Categorical is not ordered in the generated domain, and casts that can fail are left to PP4 and the cast matrix. Numeric edge cases of each reduction remain with PP2 and PP3.

### Appendix D manual replay

This is a manual replay of one surviving mutant from the instructor's campaign, not a mutation run. It was not part of any frozen student campaign and does not change any mutation score. The tree was a scratch copy of `miniframe/`, `tests/` and `pyproject.toml`, and the imported package path was verified. The command was `env PYTHONPATH=$PWD /home/alysseum17/MiniFrame/.venv/bin/python -B -m pytest -q -p no:cacheprovider -rf <nodes>`, with nodes under `tests/test_series.py` unless a path is given.

| Step | Selection | Result |
| --- | --- | --- |
| Clean control | The two decisive tests, `test_equals_null_flag_matrix`, `test_equals_null_flag_across_dtypes`, `test_frame.py::test_frame_equality_delegates_the_null_flag`, `test_equals_contract` | 23 passed, exit 0 |
| Fault applied | `series.py:154` becomes `elif left != right or (left is not None and not null_equal):`. A direct probe returned False for valid-only and True for null-only. | |
| Valid-only | `test_equals_without_null_equality_accepts_matching_valid_values` | 1 failed: `assert False is True`, exit 1 |
| Null-only | `test_equals_without_null_equality_rejects_matching_nulls` | 1 failed: `assert True is False`, exit 1 |
| Matrix | Matrix, dtype and frame-delegation tests, `test_equals_contract` | 7 failed, 14 passed, exit 1. Failures: null-only, matching NaN, Boolean, String, Categorical and frame valid-only and null-only. `test_equals_contract` passed, which confirms the original gap. |
| Restore | `cmp` with the working tree | Identical |

### Historical test traceability

The original functions were read with `git show c74832d:<path>`. Both the historical and current helpers check dtype, null count, length, NaN class and exact values, plus the sign of zero for Float64 expectations. The historical helpers also called `check_invariants()`. Every Column storage initialization does so under `DEBUG_INVARIANTS = True`, which `tests/conftest.py` sets for the whole suite.

| Original assertion | Current test (all in the original's file) | Protection |
| --- | --- | --- |
| `test_cast.py:85–88`: Float64 identity cast of `[nan, inf, -inf, -0.0, 0.0, None]`, values and signs | `test_float64_identity_cast_preserves_every_bit` | Equivalent |
| `test_cast.py:89`: identical value bytes | Same test, through `float64_storage()` | Equivalent. Buffer ownership is stronger in `test_conversion_matrix_and_ownership` |
| `test_cast.py:90–92`: `INT64_MIN`, 2^53−1, 2^53, 2^53+2, `INT64_MAX−1023` to Float64 | `test_exact_int64_values_round_trip_through_float64` | Equivalent |
| `test_cast.py:93`: back to the same Int64 values | Same test | Equivalent |
| `test_cast.py:94`: `[-0.0, None]` to Int64 gives `[0, None]` | `test_negative_zero_casts_to_int64_zero` | Equivalent |
| `test_eval.py:234–239`: `f == f`, `f != f`, `f > 0`, `f.is_null()` over `[nan, None, inf, -0.0]` | `test_float_comparisons_follow_ieee` with the same inputs: nan-is-not-equal, nan-is-unequal, negative-zero-not-positive, nan-is-not-null | Equivalent |
| `test_eval.py:240`: `lit(0) / 0` at height 0 is NaN | `test_zero_divided_by_zero_is_a_nan_scalar` | Stronger: it also requires a Scalar |
| `test_eval.py:241`: `["2", None, "-5", "0"]` cast to Int64 | `test_string_cast_to_int64_parses_each_value` | Equivalent |
| `test_window.py:301–338`: 11 reductions of `col("x") * 2` over `(col("k"), "c")`, with NaN, ±0 and null keys and Categorical labels, aliases inside and outside over, and expected values from literal lists | `test_over_reduction_matches_each_partition[*]` | **Restored.** Expected values had been read back through `df[...].to_list()` and now come from the literal lists. The NaN-aware comparison now also checks the sign of zero. The output name `out` is now asserted. |
| `test_window.py:339`: typed empty frame for each reduction | Same test, `df.head(0)` | Equivalent |
| `test_window.py:340`: `lit(1).sum().over(col("x").is_null())` | `test_over_a_computed_null_key` | **Restored** with an unchanged-input snapshot |
| `test_window.py:341–342`: input unchanged | `df.equals(reduction_partitions())` | Stronger: a logical and physical `frame_snapshot` is added |
| `test_mf_format.py:222–230`: flipped bit at 59, 64, 63 and 66 gives header CRC, values CRC, validity CRC and trailing-magic errors | `test_corrupted_golden_file_checks` with the same offsets as named constants | Equivalent through `_decode_mf` |
| `test_mf_format.py:231–232`: a byte after or before the footer gives "Unexpected MF1 payload size" | `test_extra_bytes_outside_declared_buffers` | Equivalent through `_decode_mf` |
| `test_mf_format.py:233–236`: empty buffer with CRC 1 under a correct header CRC (offsets 35 and 39) | `test_empty_buffer_still_requires_valid_crc` | Equivalent through `_decode_mf` |
| All seven above were checked through `mf.read_mf(path)` | `test_public_reader_rejects_checksum_footer_and_size_corruption[*]` | **Restored** for the public file-path route, including that the file stays unchanged |

The exact messages show that each corruption reaches its intended check. The decoder checks the header CRC, then the declared layout and payload size, then the trailing magic, and only then the buffer CRCs. Each expected message therefore means the earlier checks passed, and a failure at an earlier stage would carry a different message.

### Independent contextual faults

These faults are separate from the instructor's sabotage IDs and from P10. Each one ran on a fresh copy under `/tmp/claude-1000/s/144795070008/scratchpad/faults` with the dev profile. The runner verified the import path, applied each listed edit exactly once and compiled it. It ran the new module and then the PP1 metamorphic tests `test_grouped_context.py::test_evaluation_contexts_agree` and `test_partitioned_window.py::test_partition_equivalence`, and removed the copy afterwards. The runner used the same pytest prefix as the replay. The clean control gave 201 passed and 3 passed, both exit 0. The table shows the final run against the final tests. Two earlier runs on development versions of the generator gave the same exits.

| Fault (one edit) | New module, final run | Generated property, three runs | PP1 metamorphic, three runs |
| --- | --- | --- | --- |
| F1 `Partition.scatter` appends group results in group order | 10 failed, exit 1. Pinned window-over forms on interleaved keys. | Failed in run 2 | Failed (`test_partition_equivalence`) |
| F2 `shift` uses `i + n` | 9 failed, exit 1 | Failed in all three | Passed in all three |
| F3 rolling total removes the leaving row one step late (`i > window_size`) | 9 failed, exit 1 | Failed in runs 1 and 2 | Passed in all three |
| F4 rolling total requires `count > min_periods` | 13 failed, exit 1 | Failed in all three | Passed in all three |
| F5 `_reduce` spreads a scalar operand to height 1 | 4 failed, exit 1. All are pinned scalar-spread forms. | Failed in runs 1 and 2 | Failed in runs 2 and 3, through the row-local fast path |
| F6 average rank uses `(start + end) / 2` | 5 failed, exit 1 | Failed in all three | Passed in all three |
| F7 null key components become one group per row | 43 failed, exit 1 | Failed in all three | Failed |
| F8 direct over evaluates the window on the whole frame and takes the group rows | 11 failed, exit 1 | Failed in runs 2 and 3 | Failed (`test_partition_equivalence`) |

Every failure printed `(row, actual, expected)` mismatches from the value assertions. None was an import, syntax or setup error. F2, F3, F4 and F6 pass every PP1 check, because select, agg and over share the faulty kernel, and they give the same wrong values in eager, plain lazy and optimized modes. Only the independent expectations reject them. Generated detection depends on the random examples of each run. The pinned forms are the deterministic guard.

### P05 commands

All commands ran on CPython 3.14.10 with the locked environment.

| Scope | Command | Exit | Result |
| --- | --- | ---: | --- |
| New module, dev | `uv run --locked pytest -q tests/test_contextual_oracles.py` | 0 | 201 passed in 17.03s |
| Affected modules, dev | `uv run --locked pytest -q tests/test_contextual_oracles.py tests/test_expression_properties.py tests/test_eval.py tests/test_metamorphic.py tests/test_expression_fuzz.py tests/test_grouped_context.py tests/test_partitioned_window.py tests/test_window.py tests/test_reduction_contract.py tests/test_oracle_deviations.py tests/test_series.py tests/test_frame.py tests/test_cast.py tests/test_mf_format.py` | 0 | 1828 passed in 84.69s |
| Affected randomized modules, ci | `env HYPOTHESIS_PROFILE=ci uv run --locked pytest -q tests/test_contextual_oracles.py tests/test_series.py tests/test_frame.py tests/test_window.py tests/test_mf_format.py` | 0 | 1034 passed in 109.69s |
| Verbatim H6/H7 | Appendix B blocks extracted to scratch `harness/test_h6.py` and `test_h7.py`, run with `PYTHONPATH` set to the repository | 0 | 17 passed in 0.23s |
| Full dev | `env HYPOTHESIS_PROFILE=dev uv run --locked pytest -q` | 0 | 4093 passed in 122.04s |
| Reach diagnostic | `uv run --locked python tests/contextual_reach.py --samples 2000 --seed 20261209` | 0 | Distributions above |

| Ruff | `uv run --locked ruff check .` | 0 | All checks passed! |
| Formatting | `uv run --locked ruff format --check .` | 0 | 90 files already formatted |
| Mypy | `uv run --locked mypy miniframe tests` | 0 | Success: no issues found in 82 source files |
| Whitespace | `git diff --check` | 0 | Clean |

## P06 verification

P06 started on clean `dev` at `5e29b097`, with P00–P05 committed and 4,093 dev-profile tests. It turns the twelve §6 edge cases and the two §6 API observations into explicit, tested contracts. `InvariantViolation` (EF-058) remains with P07. No mutmut command, mutation campaign, sabotage replay, benchmark or CI-profile coverage campaign was executed. The P04 coverage checkpoint (3,857 tests, 99.26%) remains the latest coverage figure.

### Decisions

| Case | Before P06 | Contract | Production change |
| --- | --- | --- | --- |
| Float64 `fill_null(1)` | `SchemaError: Float64 cannot store int at position 0` | Kept. Replacement uses the exact built-in type, also without nulls. New `deviation-19-strict-fill-replacement` | None |
| `select()` | `(height, 0)`, `DataFrame({})` is `(0, 0)` | Kept and documented: the height is stored independently of the columns | None |
| pandas and NumPy input | pandas Python scalars accepted, NumPy scalars rejected | Kept: ordered iterables of exact built-in cells, no conversion, test-only libraries | None |
| 2-D `memoryview` | `NotImplementedError` from Python | `TypeError("expected a sequence")` for `ndim != 1`, before iteration | `series.build_column` |
| Mode-0444 destination | Replaced, mode kept | Kept and documented: atomic replacement governed by directory permissions | None |
| Unwritable directory | `PermissionError` named `.<hex>.tmp` | The same class, errno and strerror name the destination, with the original as `__cause__` | `io/_atomic.py` |
| `write_csv(df, "")` | Temporary file created, then `FileNotFoundError` naming it | `FileNotFoundError(ENOENT, "")` before any filesystem access, consistent with the readers | `io/_atomic.py` |
| Select error order | Left to right | Kept and documented, distinct from agg's schema-first validation | None, docstring only |
| `str` subclass names and cells | Frame names and cells rejected, `Series` names accepted | Exact built-in `str` everywhere, and `Series` names now aligned | `Series.__init__` |
| `list(df)`, `in`, `len` | Sequence fallback calling `df[0]`, `SchemaError` | `TypeError`. A frame is not a sequence | `DataFrame.__iter__ = None` |
| Nonfinite in `explain()` | `lit(nan)` | `lit(float('nan'))`, `float('inf')`, `float('-inf')` | `lazy/explain.py` |
| Join operand messages | Eager and lazy differ | Kept: different accepted types | None |
| `read_csv` round-trip rule | Missing from the reader docstring | Added | `read_csv` docstring |
| `LazyFrame.schema` | Absent | Deliberately deferred. `collect().schema` is the alternative | None |

Frame names still raise `column name must be a string` for subclasses, so the P01 and H6 contracts keep their exact messages. The design doc states that "string" there means the built-in `str`. Only the newly rejected `Series` subclass case has the new message `Series name must be a built-in str`. A `PermissionError` without an errno, such as one raised by user code or a test double, is not rebuilt. The existing `test_failed_replacement_is_undone_and_can_be_retried[replace]` therefore keeps its exact message.

### Baseline and final runs

The final affected modules were run against `HEAD`'s production package, exported with `git archive` into a scratch tree, and against the working tree. Both runs used the same tests and documents and the dev profile.

| Run | Selection | Result |
| --- | --- | --- |
| `HEAD` production | `test_frame`, `test_series`, `test_eval`, `test_lazy_frame`, `test_lazy_optimizer`, `test_join`, `test_csv_writer`, `test_io_files`, `test_oracle_deviations`, `test_mf_format` | 87 failed, 1,797 passed, exit 1 |
| Working tree | Same | 1,884 passed, exit 0 |

The 87 baseline failures are exactly the changed contracts:
- 16 multidimensional-memoryview cases. Before the change, empty 2-D views raised `NotImplementedError`, and 0-D views raised only after an iteration attempt.
- 24 iteration and membership cases.
- 4 `Series` subclass-name cases.
- 16 injected destination-permission cases, 4 real-permission cases and 6 cleanup cases.
- 4 empty-output-path cases.
- 9 nonfinite explain cases and 3 updated folding fixtures.
- 1 CSV case, failing on the reader docstring only.

The retained contracts pass at baseline: fill typing, zero-width height, array-likes, cells, frame names, select order, join operands, read-only replacement, unrelated-error identity, empty input paths and argument-error order.

### Filesystem evidence

`tests/test_io_files.py` runs each case for both writers. Injected errors use `monkeypatch` on `_atomic.open`, `os.replace`, `os.fchmod`, `Path.unlink` or a forwarding stream, and every test checks the existing bytes and mode, the directory listing and the input frame snapshot.

- **Real permissions.** The real-permission check made a 0555 directory, confirmed that a probe write raises `PermissionError`, and restored 0755 in `finally`. It ran unprivileged on this host. A narrow skip applies only when the process bypasses directory permissions, such as root, and the deterministic tests still run.
- **Read-only destinations.** A hard link to the old 0444 file keeps the old bytes after replacement, which shows the file is replaced rather than written in place.
- **Destination errors.** A `PermissionError` from temporary creation or `os.replace`, with EACCES or EPERM, is rebuilt with `filename` set to the requested path and `filename2` set to `None`. The original error, still naming the temporary file, is the `__cause__`. The temporary file is unlinked before the error reaches the caller. A failed unlink adds its note to the rebuilt error.
- **Errors passed through unchanged.** EIO on create, EXDEV on replace, a `PermissionError` without an errno, EPERM from `fchmod`, and a `PermissionError` raised while producing chunks all keep their identity and have no cause.
- **Empty paths.** A `""` path, given as a str or as a PathLike, is rejected while `_replaced_mode`, temporary creation and `os.replace` are instrumented to fail if touched. A file named `" "` is written normally, and `Path("")` (`"."`) reaches `os.replace` with `filename2 == "."`.
- **Existing regressions.** H3 and the permission regressions pass (15 selected in `test_mf_format.py` and `test_csv_writer.py`). The 435 earlier MF1 and CSV writer and reader tests passed right after the `_atomic.py` change.

### Manual faults

Each fault was a single edit on a fresh copy of `miniframe/`, `tests/`, `docs/` and `pyproject.toml` under `/tmp/claude-1000/s/144795070008/scratchpad/p06/fault-tree`. The runner verified the imported package path and compiled the edited file. It ran the listed nodes clean and then faulted, restored the file byte for byte, and finally removed the tree. Command prefix: `env PYTHONPATH=<tree> HYPOTHESIS_PROFILE=dev /home/alysseum17/MiniFrame/.venv/bin/python -B -m pytest -q -p no:cacheprovider --tb=line <nodes>`. These checks are separate from the instructor sabotage ledger and from P10.

| Fault (one edit) | Nodes | Clean | Faulted, exit 1 |
| --- | --- | --- | --- |
| F1 remove the `memoryview` dimension check | memoryview reject and accept tests in `test_frame.py` | 36 passed | 16 failed. `NotImplementedError` returns, and 0-D views reach iteration |
| F2 remove `__iter__ = None` | Iteration and explicit-access tests | 33 passed | 24 failed. The sequence fallback raises `SchemaError` or does not raise |
| F3 `isinstance(name, str)` for `Series` names | Two `Series` name tests | 9 passed | 4 failed: DID NOT RAISE |
| F4 `Column.fill_null` converts an int replacement for Float64 | Fill test and deviation register | 25 passed | 4 failed. The bool and 1.0 controls pass |
| F5 `select` uses height 0 without columns | Zero-width frame and lazy tests | 7 passed | 5 failed |
| F6 `_names_destination` returns False for `PermissionError` | Destination, real-permission and unrelated-error tests | 28 passed | 20 failed, temporary name reported. The 8 unrelated controls pass |
| F7 remove the empty-path check | Empty output and input path tests | 8 passed | 4 failed. The filesystem is touched, and the readers pass |
| F8 always use `repr` in `_format_value` | Explain and folding tests | 47 passed | 11 failed |

Every failure was the intended assertion or exception mismatch. None was an import, syntax, fixture or setup error.

### P06 commands

| Scope | Command | Exit | Result |
| --- | --- | ---: | --- |
| Affected randomized modules, ci | `env HYPOTHESIS_PROFILE=ci uv run --locked pytest -q tests/test_frame.py tests/test_series.py tests/test_eval.py tests/test_lazy_frame.py tests/test_lazy_optimizer.py tests/test_join.py tests/test_csv_writer.py tests/test_mf_format.py tests/test_io_files.py tests/test_oracle_deviations.py` | 0 | 1884 passed in 45.65s |
| Verbatim H6/H7 | Appendix B blocks in scratch `harness/test_h6.py` and `test_h7.py` with `PYTHONPATH` set to the repository | 0 | 17 passed in 0.21s |
| Full dev | `env HYPOTHESIS_PROFILE=dev uv run --locked pytest -q` | 0 | 4439 passed in 125.27s |
| Ruff | `uv run --locked ruff check .` | 0 | All checks passed! |
| Formatting | `uv run --locked ruff format --check .` | 0 | 91 files already formatted |
| Mypy | `uv run --locked mypy miniframe tests` | 0 | Success: no issues found in 83 source files |
| Whitespace | `git diff --check` | 0 | Clean |
| Core size | `cloc` 2.10 per file with the Appendix A classification, sort-merge part excluded | 0 | 3,475 lines at `HEAD`, 3,491 in the working tree |

## P07 verification

P07 started on clean `dev` at `9b6f3a6` (P06), with P00–P06 committed and 4,439 dev-profile tests. It is a behavior-preserving refactoring and test-maintenance patch. No mutmut command or other automated mutation-testing tool was executed, and no mutation campaign was started or resumed. No sabotage replay, benchmark campaign or P04 timing campaign was run either. The only intentionally faulty code was the seven single edits below, each made in a scratch copy and removed afterwards.

### Symbol changes

| Before | After | Kind | Consumers |
| --- | --- | --- | --- |
| `column.InvariantViolation` (definition) | `errors.InvariantViolation`, exported from the root | Public exception, base `Exception` | `column.py`, `mf_format.py`, tests. `miniframe.column.InvariantViolation` is the same object |
| `_ColumnRef`, `_Literal`, `_Binary`, `_Unary`, `_Fill`, `_Cast`, `_Alias`, `_Aggregate`, `_Rolling`, `_Cumulative`, `_Rank`, `_Shift`, `_Over` | `ColumnRef`, `LiteralExpr`, `Binary`, `Unary`, `Fill`, `Cast`, `Alias`, `Aggregate`, `Rolling`, `Cumulative`, `Rank`, `Shift`, `Over` | Shared internal AST | `eval`, `expr_schema`, `frame`, `lazy/{schema,optimizer,explain}`, `test_expr`, `test_lazy_optimizer` |
| `_BinaryOp`, `_Window` | `BinaryOp`, `Window` | Shared type aliases | `eval`, `expr_schema`, `lazy/explain` |
| `kernels.aggregate._distinct_key` | `distinct_key` | Shared normalization | `ops/{groupby,join,window}`, `aggregate`, `test_complexity` patches |
| `_StringStorage`, `_CategoricalStorage`, `_Storage` | `StringStorage`, `CategoricalStorage`, `Storage` | Shared storage types | `column.py`, `mf_format.py` |
| `csv_io.build_column` | `csv_io._build_column` | Module-private | `_decode_csv` |
| `Column._concat`, `Bitmap._concat`, `Column._null_mask` | `concat`, `concat`, `null_mask` | Methods of internal classes used across modules | `frame.vstack`, `column.py`, `eval.py`, `series.py`, `test_stateful_column` |
| `DataFrame._check_rename_names` (method) | `frame.check_rename_names(frame, pairs)` | Shared module-level helper, not on the public class | `DataFrame.rename`, `lazy/plan.py` |
| none | `Series.physical_column` | Approved read-only accessor | `frame.from_series`, `tests/helpers.py`, `tests/strategies.py`, `test_complexity.py`, runtime benchmark |

Internal names without an underscore are package-level interfaces, not public API. `test_package_root_exports_only_the_public_api` pins `__all__` to the previous 25 names plus `InvariantViolation`, and checks that no AST or storage name is a root attribute. A fresh `python -I -c "import <module>"` succeeded for every module under `miniframe/` (no new cycle). Ruff sorted the import blocks the renames disturbed and reformatted two call sites (`column.py` slice and `mf_format._decode`) that now fit on one line.

### Remaining cross-module private access

An AST pass covered imports, plus underscore attributes read on objects other than `self` or `cls` that are defined in another module. Before P07 it listed the 19 renamed import names, plus `Column._concat`, `Bitmap._concat`, `Column._null_mask`, `DataFrame._check_rename_names` and `Series._column` (`frame.py`). After P07 only these remain, each retained:

| Symbol | Used by | Rationale |
| --- | --- | --- |
| `DataFrame._from_columns` | `csv_io._decode_csv`, `mf_format._decode_mf` | Trusted constructor for columns already validated by the reader. A public name would add an unvalidated constructor to a public class |
| `DataFrame._columns` | `csv_io._encode_csv`, `mf_format._prepare` | Physical field of a public class. The writers serialize it directly |
| `Series._from_column` | `DataFrame.column` (used by `df[name]`) | Trusted wrapper around an existing column |
| `io/_atomic.py`, `io/_path.py` | Both writers and readers | Private modules exposing named helpers to their two sibling formats |

Test-only private access is intentional implementation-level inspection, such as `_decode_mf`, `_parse_records`, `_reduce_within_groups`, `_hash_key`, `_precedes`, `_SortKey`, `_IntegerTotal`, `_FloatTotal`, `_create_temporary`, `Bitmap._data`, `DataFrame._columns` and `_from_columns`, and `LazyFrame._plan`. `Series._column` is no longer read outside `series.py`.

### Multi-phase audit

Method: a top-level test statement is an assertion if it is an `assert`, an `assert*`, `check_*` or `expect*` helper call, or a `with pytest.raises/warns` block. Every other statement counts as an action, except docstrings. A test is multi-phase when an action follows an assertion and is itself followed by an assertion. Limits: helper calls that act and assert, derived values computed after an assertion, and loops all count as actions. The rule therefore over-counts single behaviors with derived observations.

| Rule | Graded `2364f59` (626 incl. benchmarks) | Current (748 incl. benchmarks) |
| --- | ---: | ---: |
| Assert statements only | 57 | 67 |
| Plus `pytest.raises` blocks | 64 | 75 |
| Plus assertion helpers (broadest, used for triage) | 79 | 92 of 735 non-benchmark |

The instructor's 60 lies between the two strict rules, and their exact rule is not reproduced. All 92 broadest-rule candidates were read and triaged:
- **Split, unrelated behaviors (4 into 9):**
  - `test_equals_contract` keeps every equality assertion. Two new tests take the rest: `test_elementwise_operations_treat_nan_as_a_value_and_null_as_missing` and `test_series_is_neither_truthy_nor_hashable`. The P05 Appendix D references still name `test_equals_contract`.
  - `test_with_children_reuses_unchanged_nodes` is split from `..._rebuilds_changed_operands_in_order`.
  - MF1 `test_failed_writes_preserve_destination` became `test_rejected_frames_preserve_destination` and `test_failed_replace_preserves_destination`. The first adds a no-temporary-file check.
  - `test_construction_checks_cover_computation_and_decode` became `..._computed_columns` and `..._decoded_columns`. They share a `checked_columns` fixture and the original frames through `computed_frames()`.

  All original assertions and inputs are kept.
- **Sequences kept, named and annotated:**
  - MF1 failure-then-retry tests: `test_failed_replacement_is_undone_and_can_be_retried`, `test_failed_first_write_leaves_nothing_and_can_be_retried`, and three PP5 tests renamed to `test_pp5_writer_io_failure_keeps_destination_and_retry_succeeds`, `test_pp5_unlink_failure_preserves_primary_error_and_retry_succeeds` and `test_pp5_close_failure_preserves_write_error_and_retry_succeeds`.
  - The umask replacement test.
  - The column string and categorical ownership tests.
  - `test_packed_input_ownership`.

  Phase comments state the preceding state. Historically referenced names were not renamed.
- **Kept without change:**
  - Single behaviors with derived observations, such as the MF1 byte-layout walk and the error-attribute checks.
  - One contract checked across contexts (select/agg/over), modes, or several inputs of one property.
  - Hypothesis tests whose phases share one generated draw.

### Suppressions and early returns

- **Production:** 4 `type: ignore[override]` on `Expr` and `Series` `__eq__`/`__ne__`, required because they return expressions or Series.
- **Tests:** 62 before.
  - 60 are deliberately invalid runtime inputs, frozen-dataclass or item assignment, or intentional operator syntax.
  - One, a Kleene truth-table lookup keyed by `CellValue` pairs in `test_operator_contract.py`, is a narrowing limitation of the test oracle.
  - One hid a type gap in `test_with_children_reuses_unchanged_nodes` and was removed by narrowing with `Binary`.
  - One new ignore covers the deliberate `physical_column` assignment. The `del` needs none.

  The total stays 62, and `warn_unused_ignores = true` proves each is needed.
- **Ruff:** two `noqa` (`E711`, `E712`) for intentional `== None` and `== True` expression syntax.
- **Early returns:** nine, in `test_csv_io`, `test_csv_writer`, `test_groupby`, `test_lazy_pushdown` and four `test_operator_contract` checks.
  - Eight follow a complete assertion of the alternative outcome: an empty-schema text, an exact-message overflow, a pushdown order, or the error contract of an invalid operand.
  - `test_arbitrary_bytes_give_a_frame_or_documented_error` returned on any `ComputeError` with no check. It now requires `CSV input: invalid UTF-8 at byte <first undecodable byte>` when the bytes are not UTF-8, and one of the documented message families otherwise.
  - Reach in 3,000 scratch examples: 1,732 UTF-8, 157 quoting, 4 conversion, 74 duplicate header, 243 missing schema column, 27 width, 763 frames.
  - Six CI-profile seeds pass, and F7 is detected.

### Strict-zip review

| Site | Pairs | Invariant | Decision |
| --- | --- | --- | --- |
| `expr.with_children` | Caller children, node operands | Caller supplies node arity | Retain. A same-object prefix would otherwise be accepted silently. New arity test |
| `ops/groupby.Partition.scatter` | Groups, caller results | One result per group | Retain. A missing group would otherwise leave nulls. New test, fault F5 |
| `kernels/arithmetic._binary` | Operand values | Both have `length` values. Bitmap `&` checks two columns first | Retain |
| `ops/join._compare` (sort-merge oracle) | Left, right key columns | Equal key counts checked by `join_layout` | Retain |
| `ops/join.join_layout` | Key dtypes | Explicit key-count check just before | Retain, repeated guard |
| `ops/join.join_columns` | Left key names, right key columns | Layout invariant | Retain |
| `ops/sort.argsort` | Columns, expanded flags | `_flags` expands to the key count | Retain. Already builds `_SortKey` records |
| `lazy/explain.explain` | Inputs, side labels | Labels built from `len(inputs)` | Retain |
| `io/mf_format._validate_layout` | Descriptors, expected sizes | Both from `_lengths(dtype, nullable, rows)` | Retain. A record would store derived data twice |
| `io/csv_io._collect_cells` | Columns, fields | Explicit `ShapeError` width check just before | Retain |
| `io/csv_io._decode_csv` | Names, cells | Cells built with `len(names)` columns | Retain |
| `lazy/optimizer._fold_operands` | Folded items, items | One-to-one generator | Retain |
| `lazy/optimizer._without_unused` | Items, named outputs | `named_outputs` is one-to-one or `None` | Retain |
| `lazy/optimizer.push_projections` (2) | Children, needs | `children` and `_requirements` each encode plan arity | Retain. Cross-function check |

Records were considered for join keys and MF1 descriptors and rejected. The hash index is built and probed per side, and `hash_join_pairs(left_keys, right_keys)` is a measured P04 interface. The MF1 lengths are recomputed by a pure function. The historical survivors at the sites without a new test remain unclassified for P11. Equivalence is not claimed.

### Defensive guards

| Guard | Category | Reachability evidence | Decision |
| --- | --- | --- | --- |
| `Partition.scatter` length `ShapeError` | Internal invariant | Duplicated by the eval per-group check. Reached through components or a faulty kernel | Retain. New direct test |
| `Partition.scatter` dtype `ShapeError` | Internal invariant | Window dtype depends on the operand only | Retain. New direct test |
| `Partition.scatter` no-group `ShapeError` | Precondition (no dtype) | Eval evaluates empty partitions without scatter | Retain. New direct test |
| `eval._window_within_groups` result check | Internal invariant | Window kernels return one value per row | Retain. New faulty-kernel test, which passes while either duplicate remains |
| Optimizer `schema is None or outputs is None` (`_without_unused`, `_projection_sources` (graded `:208`), `_is_redundant`) | Conservative fallback and `None` narrowing | See the coverage section | Retain. Not replaced by `assert` |
| `case _: raise TypeError` in `child_expressions`, `eval` visit, `expr_schema`, `format_expr` | Exhaustive dispatch | Unknown `Expr` subclasses and non-expressions are tested through `child_expressions`, eval and grouped paths | Retain |
| `with_children` `case _: raise` | Exhaustive dispatch | Unreachable now. The strict zip or `child_expressions` fails first | Retain for a future node kind added to one walker only |
| `case _:` returning `None`/plan in `lazy/schema` and the optimizer | Conservative default | Unknown operations are not total | Retain |

### Replay adaptation

Original instructor patches and recorded outcomes are unchanged. A future P10 replay adapter must keep each fault's semantics and update only these mechanical names:
- `_distinct_key` → `distinct_key`: S36, S41, S44, S45, S46, S54, S61 and the Appendix B S54 check test (`monkeypatch.setattr(aggregate, "distinct_key", ...)`).
- AST classes: S58 and S63 (`_Binary`, `_Aggregate`, `_Unary`). `_Literal` becomes `LiteralExpr`.
- `Column._concat` → `concat`: S51 and S67.
- Storage classes: MF1 corruption patches, and midterm S07 (`_CategoricalStorage`).
- `Bitmap._concat` → `concat`: midterm S05.
- `InvariantViolation`: import from `miniframe.errors` or `miniframe`. The `miniframe.column` import still works.
- `series._column` readers: use `physical_column`.
- `csv_io.build_column` → `_build_column`.

`series.build_column` (S43, S56, S68) is unchanged. No historical replay was executed in P07.

### Manual faults

Each fault was a single exact-string edit in a fresh copy of `miniframe/`, `tests/`, `docs/` and `pyproject.toml` under the session scratch directory. The runner verified that `miniframe` imported from the copy, compiled the edited file, ran the nodes clean and then faulted, restored the bytes, and removed the copy. Command: `env PYTHONPATH=<copy> HYPOTHESIS_PROFILE=dev .venv/bin/python -B -m pytest -q -p no:cacheprovider --tb=line <nodes>`.

| Fault | Nodes | Clean | Faulted, exit 1 |
| --- | --- | --- | --- |
| F1 `InvariantViolation(MiniFrameError)` | `test_errors.py`, MF1 read translation, rejected frames | 7 passed | 1 failed: bases `(MiniFrameError,)`. Translation tests still pass |
| F2 MF1 `_decode` catches `Exception` | Unexpected-assertion propagation, read translation | 4 passed | 1 failed: `AssertionError` became `CorruptedFileError` |
| F3 `physical_column` returns `slice(0, n)` copy | Four accessor tests, MF1 rejected frames | 4 passed | 3 failed: identity, physical-only mutation unseen, `DID NOT RAISE SchemaError` |
| F4 `distinct_indices` inlines the normalization | Unique growth (4 paths), two unique semantics controls | 6 passed | 4 failed: 0 comparisons observed. Controls pass |
| F5 `scatter` zip without `strict` | Scatter mismatch (4) and restore test | 5 passed | 2 failed: missing or extra group `DID NOT RAISE` |
| F6 `frame_snapshot` drops physical buffers (test helper) | Two accessor tests | 2 passed | 1 failed: `[] != []` |
| F7 CSV UTF-8 error reports `error.end` | Arbitrary-bytes property | 1 passed | 1 failed: byte 1 versus 0 |

None of the failures was an import, syntax, fixture or setup error.

### P07 commands

| Scope | Command | Exit | Result |
| --- | --- | ---: | --- |
| Dev suite after production renames, before test edits | `env HYPOTHESIS_PROFILE=dev uv run --locked pytest -q -x` | 0 | 4439 passed in 123.77s |
| Distinct-key instrumentation | `pytest -q -s tests/test_complexity.py -k "normalized_key_growth or partition_key_comparison or n_unique"` | 0 | Counts 500/1,000 (unique), 1,000/2,000 (partition), growth 2.000 |
| Verbatim H6/H7 | Appendix B blocks extracted to scratch `test_h6.py`/`test_h7.py`, `PYTHONPATH` = repository | 0 | 17 passed in 0.20s |
| H3, permission, umask, cleanup | `pytest -q tests/test_mf_format.py tests/test_csv_writer.py -k "h3 or permission or umask or cleanup or replacement"` | 0 | 21 passed |
| Ruff | `uv run --locked ruff check .` | 0 | All checks passed! |
| Formatting | `uv run --locked ruff format --check .` | 0 | 91 files already formatted |
| Mypy | `uv run --locked mypy miniframe tests` | 0 | Success: no issues found in 83 source files |
| Whitespace | `git diff --check` | 0 | Clean |
| Full dev | `env HYPOTHESIS_PROFILE=dev uv run --locked pytest -q` | 0 | 4460 passed in 121.12s |
| CI-profile branch coverage | `env HYPOTHESIS_PROFILE=ci uv run --locked pytest --cov=miniframe --cov-branch` | 0 | 4460 passed in 492.33s (494s wall). 0 failed, 0 skipped |
| Core size | `cloc` 2.10 per file, Appendix A classification, sort-merge excluded | 0 | See LOC |

### Coverage gate

Configuration is unchanged: `[tool.coverage.run] branch = true, source = ["miniframe"]`, `fail_under = 90`. Environment: Python 3.14.10, pytest 9.2.0, pytest-cov 7.1.0, Hypothesis 6.170.17, Linux. Missing lines come from `uv run --locked coverage report --show-missing` on the data file of the same run, without rerunning anything.

| Checkpoint | Tests | Statements | Branches | Combined |
| --- | ---: | --- | --- | ---: |
| P00 historical (instructor, graded) | 3,032 | | | 99.34% |
| P04 integration | 3,857 | | | 99.26% |
| P07 integration | 4,460 | 3,419/3,431 (99.65%) | 1,333/1,348 (98.89%) | 99.44% |

The 12 missing statements and 15 partial branches are all defensive or exhaustive code:
- `column.py:34,37`: import-time byte-order and item-size checks.
- `expr.py:407-408`: `with_children` `case _:`, unreachable as recorded above.
- `expr_schema.py:117-118,153` and `lazy/explain.py:104-105`: exhaustive-dispatch defaults. Unknown nodes fail earlier in the tested paths.
- `lazy/optimizer.py:219`: the `_projection_sources` fallback, the graded `optimizer.py:208` guard. It confirms the instructor's coverage observation and is retained as a conservative fallback.
- `lazy/optimizer.py:72`: the non-`Scalar` folding fallback.
- `io/_atomic.py:77`: re-raise of a create error that does not name the destination.
- `dtype.py`, `plan.py`, `schema.py`, `optimizer.py`: partial exits of exhaustive `match` statements.

The `Partition.scatter` and grouped-window guards that the instructor listed as unexecuted are now covered by the new component tests. No exclusion was added, and no behavioural protection was lost.

Test count: 4,439 → 4,460 (+21). Of these, 5 come from splitting (one function became three, three became two each), so they add no new obligations. The other 16 are new checks:
- 3 for exception identity, bases and root exports.
- 4 for the accessor.
- 6 `Partition.scatter` cases.
- 1 faulty-kernel window guard.
- 2 `with_children` arity cases.

LOC (cloc 2.10, Appendix A):

| Measure | `HEAD` (P06) | Working tree |
| --- | ---: | ---: |
| Original instructor-classified paths, sort-merge excluded | 3,491 | 3,486 |
| Sort-merge exclusion | 49 | 49 |
| `expr_schema.py` (algorithmic, added in P02) | 141 | 141 |
| Expanded algorithmic core | 3,632 | 3,627 |
| All production code (`cloc miniframe`) | 4,208 | 4,209 |
| Tests (`cloc tests`, including benchmarks) | 19,442 | 19,649 |

The −5 core lines come from two call sites that now fit on one line and from moving `check_rename_names` out of the class.

## P08 verification

Starting state: branch `dev`, HEAD `f692f3a` (`refactor: clarify module boundaries and test contracts`), clean working tree. P00–P07 are inherited evidence: the P07 checkpoint had 4,460 passing dev and CI-coverage tests, 99.44% branch-aware coverage and 17 passing H6/H7 cases. Everything below was produced in P08. No mutmut or other automated mutation-testing command was run, and no mutation configuration, cache or database was touched. Removing casts is not presented as a mutation-score change.

### Baseline architecture

`_Accumulator` was a non-generic protocol accepting any `CellValue`. `RemovableAccumulator` added `remove` and `count`. `ReductionSpec.accumulator(dtype)` returned an `_Accumulator`, so `_IntegerTotal`, `_FloatTotal`, `_Welford` and `Extreme` had to cast the broad cell back to the number they really need. Every context fed cells through `Column.get`, which reruns the checked storage accessor and an `isinstance` chain per cell, except `_column_values` for dense numeric columns. `ReductionSpec.reduce` special-cased `_IntegerTotal` by `isinstance` and cast the numeric iterator. The seven typed wrappers cast the `CellValue` returned by the registry. `rolling` dispatched on `isinstance(state, Extreme)` and cast every other state to `RemovableAccumulator`.

### Baseline cast inventory (AST count of `typing.cast` calls only)

| Site | From | To | Precondition | Enforced? | Disposition |
| --- | --- | --- | --- | --- | --- |
| `_IntegerTotal.update`, `.remove` | `CellValue` | `int` | Int64 column | Assumed, from the dtype that selected the state | Removed: typed `int \| None` input fed by an Int64 reader |
| `_FloatTotal.update` | `CellValue` | `float` | Float64 column | Assumed | Removed: typed `float \| None` input fed by a Float64 reader |
| `_Welford.extend` | `Iterable[CellValue]` | `Iterable[int \| float \| None]` | Numeric column | Assumed | Removed: typed `int \| float \| None` input fed by a numeric reader |
| `Extreme.dominates` | `int \| float \| str` | `float` | Homogeneous column | Assumed | Removed: both operands narrowed by `isinstance` |
| `ReductionSpec.reduce` | `Iterator[int \| float]` | `Iterator[int]` | State is `_IntegerTotal` | Indirect | Removed: `_IntegerFeed.extend_column` reads `int64_storage()` |
| Seven `aggregate_*` wrappers | `CellValue` | Exact result | Registry entry for that op | Assumed | Removed: typed `ReductionSpec[R]` constants |
| `window.rolling` | `_Accumulator` | `RemovableAccumulator` | Op is sum or mean | Assumed | Removed: typed `window` capability |
| `expr.py:394` `with_children` | `Expr` | `Aggregate \| Window` | Optimizer rewrites keep node class | Convention only | Replaced by a runtime `isinstance` check raising the public `ShapeError` |
| 13 others | | | | | Retained, see below |

Before: 28 total: 13 in `kernels/aggregate.py` (6 operand/helper, 7 wrapper), 1 in `ops/window.py`, 1 in `expr.py` and 13 elsewhere. After: 13 total: 0 in aggregate, 0 in window, 0 in `expr.py` (replaced by a runtime check), and the 13 elsewhere retained (`column.py` 5, `eval.py` 2, `kernels/arithmetic.py` 2, `kernels/cast.py` 2, `ops/join.py` 2). Removed: 15.

### Considered designs

1. Keep `_Accumulator` over `CellValue` and narrow with `isinstance` inside each state. This adds a runtime check per cell to hot loops and only relocates the assumption. Rejected.
2. Store narrow generic states behind `Accumulator[CellValue, R]`. mypy rejects it because the input parameter is contravariant (negative probe), and it would be unsound. Rejected.
3. Dispatch rolling with `isinstance(feed, SlidingFeed)` from the protocol type. A mypy probe showed the narrowing yields `SlidingFeed[Any, Any]` and `finish() -> Any`, which would swap a visible cast for a hidden `Any`. Rejected.
4. Overloads of `reduction_spec` by `Literal` op returning typed specs from the dict. The implementation would return an unchecked dict entry, a fake overload. Rejected.
5. Selected: generic states typed by their real input, paired with a typed reader of the same column inside `bind`. Consumers see only `Reduction[R]`, which takes row positions, so the cell type never crosses the boundary. Typed spec constants are the registry entries.

### Selected design

- `Accumulator[T, R]` and `RemovableAccumulator[T, R]` are protocols with PEP 695 inferred variance: `T` contravariant, `R` covariant. `_Fold[T]` gives `extend` as one `update` per cell through a self-typed protocol.
- States: `_IntegerTotal[R]` (`int`), `_FloatTotal[R]` (`float`), `_Welford` (`int | float`), `_Count`, `_Distinct`, `_Endpoint`, `Extreme` (`CellValue`). Sum and mean share each total state and differ only in the result function, so the exact numerical algorithms exist once. `is_mean` flags were replaced by `_integer_sum`, `_integer_mean`, `_float_sum` and `_float_mean`, which fix the result type.
- `_Cells[T]` reads cells by row or in order. `_stored_cells` builds it from the checked `int64_storage()` or `float64_storage()` and the validity bitmap; dense storage is read directly. Other dtypes use `Column.get`.
- `_Feed[T, R]` pairs one state with cells of its own `T`. `_SlidingFeed` adds `discard(row)` and `count`. `_IntegerFeed` overrides `extend_column` to sum valid storage directly (`itertools.compress` with the validity bits) and takes the count from metadata.
- `ReductionSpec[R]` (covariant) has `name`, `accepted`, `result`, `bind`, `window` and `column_fast_path`. `bind(column)` prepares the reader once and returns a factory of independent states. The registry stores factories only, never state.
- `_REDUCTION_SPECS: dict[AggregateOp, ReductionSpec[CellValue]]` is built from the eleven typed constants, so each spec exists once, keyed by its own name. The wrappers call `_reduce_column(column, _SUM)` and so on. No second accepted-dtype, output-dtype or empty-result table exists.
- `rolling` reads `spec.window`. Totals return `SlidingReduction[R]`, extrema return a fresh `Extreme`, and an op without a window raises `ValueError("unsupported rolling operation: ...")`. That error is unreachable through the public API and tested directly.
- `Extreme.dominates` takes the float ordering only when both operands are floats. In a homogeneous column this is the old behaviour. It does not compare across types or treat bool as Int64, and it keeps strict dominance.

### Retained casts (13) and precondition proofs

| Site | Narrowing | Proof and where the invariant is established | Decision |
| --- | --- | --- | --- |
| `column.py:180` | `object` → `CellValue` | `checked_values` raises unless `dtype.accepts(value)`, which is true only for None or the exact built-in type of the dtype | Retain. A `TypeGuard` on public `DType.accepts` would remove only this one and change a public signature |
| `column.py:185, 187` | → `Iterable[str \| None]` | Same validation, in the String/Categorical branch | Retain. Removing needs per-dtype validators duplicating `accepts` |
| `column.py:191` | → `Iterable[int \| None]` | Same validation, Int64 branch, range-checked | Retain |
| `column.py:194` | → `Iterable[float \| None]` | Same validation, Float64 branch | Retain |
| `eval.py:247` | `Value` → `Scalar` | `reductions: Mapping[str, Aggregate]`; `evaluate_expr` sends an `Aggregate` root to `_reduce`, typed `-> Scalar` | Retain. A runtime check would be unreachable |
| `eval.py:254` | `DType \| None` → `DType` | `Scalar` lacks a dtype only for a bare null; `_reduce` always sets `spec.output_dtype(...)` | Retain |
| `arithmetic.py:58` | operand → `int \| float` | `_numeric_dtype` ran on both operands first and raises for bool, str and non-numeric columns; None returned earlier | Retain. Removing needs an arithmetic refactor outside P08 |
| `arithmetic.py:88` | result → `int` | `result_dtype` is Int64 only for two Int64 operands and a non-dividing operation, so every result is `int` or the placeholder `0`; `checked_int64` then bounds it | Retain |
| `kernels/cast.py:83, 85` | cell → `str \| float`, `str \| int` | `can_cast` and the preceding same-dtype, Boolean and text branches leave only String/Float64 → Int64 and String/Int64 → Float64 | Retain |
| `ops/join.py:202` | `list[int \| None]` → `list[int]` | Checked by `None not in indices` immediately before | Retain. Filtering would allocate a second list |
| `ops/join.py:219` | `int \| None` → `int` | Each outer-join pair has at least one side; here `i is None` | Retain. Removing needs a tagged `_Pair` refactor of join |

The checked storage accessors are unchanged and are now the only source of numeric cells for reductions.

### Static typing evidence

`uv run --locked mypy miniframe tests` passes with unchanged configuration, no new `Any` annotations and no production ignores. The new tests add one `type: ignore[arg-type]`, for a deliberately invalid op passed to `window.rolling`.

Positive probe (`mypy probe_pos.py`, exit 0) against the production module reveals: `_IntegerTotal(result=_integer_sum).finish()` → `int`; `_integer_mean` → `float | None`; `_FloatTotal(result=_float_sum)` → `float`; `_Welford.finish()` → `float | None`; `_SUM` → `ReductionSpec[int | float]`; `_MEAN`, `_VAR` → `ReductionSpec[float | None]`; `_COUNT` → `ReductionSpec[int]`; `_MIN` → `ReductionSpec[CellValue]`; `aggregate_sum` → `int | float`; `aggregate_std` → `float | None`; `aggregate_n_unique` → `int`; `aggregate_first` → `CellValue`; `_SUM.window(...)` → `SlidingReduction[int | float] | Extreme`. It also accepts the specs in a `dict[AggregateOp, ReductionSpec[CellValue]]` and `_IntegerTotal[int]` as `RemovableAccumulator[int, int]`.

Negative probe (`mypy probe_neg.py`, exit 1, 12 errors, every line rejected):
- `str` passed to `_IntegerTotal.update`, `_FloatTotal.update`, `_Welford.extend` and `_Welford.update`
- `_IntegerTotal[int]` assigned to `Accumulator[CellValue, int]`
- `_Welford` assigned to `Accumulator[CellValue, float | None]`
- `aggregate_mean(...)` assigned to `float`
- `aggregate_sum(...)` assigned to `int`
- `aggregate_max(...)` assigned to `int | float`
- `_MEAN` assigned to `ReductionSpec[int]`
- an `_IntegerTotal` paired with `Column.get` cells (`Cannot infer value of type parameter "T"`)
- `Extreme` assigned to `SlidingReduction[CellValue]`

As expected under Python typing rules, mypy still accepts `bool` where `int` is expected and `int` where `float` is expected. Exactness is therefore enforced at runtime by the typecode-checked storage readers and verified by `assert_value`'s `type(actual) is type(expected)` against the independent model.

mypy also flagged the P04 counter wrappers, which passed `CellValue` into the now-typed states. Their annotations were corrected; the patched targets are unchanged.

### Runtime boundary evidence

- New `test_reductions_read_numbers_only_through_checked_storage` (22 cases). A Float64 column holding an `int` array, and the reverse, raise `InvariantViolation("incorrect array typecode")` from Series sum, mean, var and max, grouped sum, mean, std and min, rolling sum and max, and cumulative sum. The P07 baseline also raised in each context, through the per-cell `Column.storage` check. P08 moves the numeric check to bind time, before the first value. This is not claimed as a new runtime guarantee; the test pins it.
- New `test_rolling_rejects_operations_without_a_window_state` (7 ops).
- New `test_with_children_keeps_the_over_operand_an_aggregation_or_window` (literal, column, row-local and aliased operands rejected with the exact public `ShapeError`; cumulative, rolling, rank and shift accepted).
- Public diagnostics are unchanged: the `{op} requires a numeric operand, got {dtype}` `SchemaError`, `TypeError("expected a Column")`, Int64 overflow, and the error order of `rolling` and `cumulative`.

### State lifecycle and registry tests

- `test_accumulator_can_finish_repeatedly` now covers 11 ops × Int64 and Float64 (22 cases, previously 11 Int64). It uses `bind(column)` with repeated finish, continued updates and an untouched sibling state from the same factory.
- New `test_window_state_counts_added_rows_and_forgets_discarded_ones` (sum and mean × 2 dtypes): sliding `count`, discard of every row to empty, and re-adding.
- New `test_every_operation_has_one_registry_entry_with_its_own_name` (11 ops): names match keys, the window capability exists exactly for sum, mean, min and max, and each `Extreme` window is fresh with the right direction.

### Complexity

All P04 counters pass with unchanged targets and thresholds. The P07 versions of `test_complexity.py -k growth` run against the P07 code printed the same 48 measurement lines as the P08 versions run against P08 code (`diff` identical). This includes `group sum ... updates=1000/2000`, rolling sum and mean `additions=349/698 removals=261/523` for both dtypes, the rolling extrema comparison counts and the unique/distinct-key counts. Grouped states are still fed row by row through `_Fold.extend`, so the per-row update counter observes real work. Whole-column Int64 reduction uses the bulk sum, which that grouped counter does not measure, by design.

### Focused runtime comparison

Baseline: `git archive HEAD` copy of `f692f3a` `miniframe/`. Final: P08 working tree. Both ran with the same `.venv` Python 3.14.10 (GCC 16.2.1) on an Intel i5-13500H with 16 threads, Linux 7.3.7-cachyos, idle (load 0.4–0.9), sequentially, with nothing else running. Inputs were prepared outside the timed calls. Each workload ran 7 times with `timeit.repeat(number=1)`. The statistic is the median. Every workload's output SHA-256 prefix is identical between baseline and P08.

| Workload | P07 median ms (min–max) | P08 median ms (min–max) | Change |
| --- | --- | --- | --- |
| Series sum Int64 dense 1M | 39.1 (35.0–44.8) | 17.6 (16.1–21.4) | −55.0% |
| Series sum Int64 nullable 1M | 359.9 (353.1–367.5) | 328.2 (312.9–381.8) | −8.8% |
| Series mean Int64 nullable 1M | 363.9 (351.1–368.6) | 329.5 (322.0–355.5) | −9.5% |
| Series sum Float64 dense 200k | 126.4 (122.4–127.1) | 110.9 (107.2–117.3) | −12.3% |
| Series mean Float64 nullable 200k | 329.7 (327.0–341.8) | 190.9 (188.8–195.7) | −42.1% |
| Series var Float64 50k | 118.5 (114.3–121.4) | 113.4 (112.8–125.4) | −4.3% |
| Series max Float64 dense 200k | 61.1 (59.0–67.3) | 60.4 (56.5–63.6) | −1.1% |
| Series n_unique Float64 200k | 60.3 (56.2–64.8) | 57.2 (54.6–58.9) | −5.1% |
| select sum Int64 nullable 1M | 2045.6 (2027.9–2060.2) | 1971.2 (1945.8–1983.4) | −3.6% |
| group sum Int64 200k, 1000 groups | 605.0 (591.9–607.2) | 390.9 (384.5–397.2) | −35.4% |
| group sum Int64 nullable 200k, 100k groups | 1250.3 (1239.3–1284.3) | 1154.6 (1125.9–1173.4) | −7.7% |
| group mean+max Int64 200k, 100k groups | 1747.3 (1724.6–1757.2) | 1554.2 (1542.0–1617.1) | −11.1% |
| group var Float64 50k, 100 groups | 272.6 (268.3–276.7) | 212.6 (204.9–225.3) | −22.0% |
| rolling sum Float64 nullable 100k, w50, min 25 | 619.0 (602.4–631.9) | 479.3 (474.8–569.9) | −22.6% |
| rolling mean Int64 nullable 100k, w50, min 25 | 452.1 (442.3–459.0) | 345.2 (336.3–352.5) | −23.6% |
| rolling max Float64 nullable 100k, w50, min 25 | 741.2 (712.9–747.9) | 728.5 (717.0–737.7) | −1.7% |
| cum sum Int64 nullable 100k | 339.7 (329.3–345.3) | 307.9 (302.7–315.9) | −9.4% |

Interpretation: no workload is slower. Gains come from reading checked typed storage once per bind instead of re-running the storage accessor and `isinstance` chain on every `Column.get`, and from summing dense Int64 storage directly. Changes within about ±5% (max, n_unique, var, select) are within run-to-run spread. A first baseline run was discarded because its rolling workloads used the default `min_periods` and produced all-null output for every implementation, which made the comparison vacuous. Limitations: one machine and one session, no CPU pinning. These are not suite thresholds.

### Manual fault checks

Each fault was a single edit to `miniframe/kernels/aggregate.py` in a fresh scratch copy of the working tree. The clean selection passed first (exit 0). The faulted run used ordinary `python -m pytest -q -x` with the dev profile, and the copy was deleted afterwards.

| Fault | Edit | Selection | Fault result | Observed reason |
| --- | --- | --- | --- | --- |
| F1 | `_IntegerFeed` absorbs `len(column)` instead of the valid count | contract + Series `-k mean` | exit 1, `test_pp3_reduction_contract[Int64-mean]` | mean of `[None]` returned `0.0` (float) instead of None |
| F2 | `_valid_int64` returns raw storage for nullable columns | contract, aggregate, Series, column `-k sum` | exit 0, 54 passed | Equivalent under the enforced invariant that null positions hold 0 (`check_invariants`: "nonzero value at a null position"; every constructor writes 0; MF1 verifies). The count comes from metadata. The filter is kept so correctness does not depend on placeholders |
| F2b | nullable typed reader ignores validity (`return values[row]`) | contract + groupby `-k "pp3 or group"` | exit 1, `test_pp3_reduction_contract[Int64-sum]` | `type(0) is NoneType` fails: a placeholder read as a value |
| F3 | `_SlidingFeed.discard` updates instead of removes | window + contract `-k rolling` | exit 1, `test_rolling_total_recovers_after_nonfinite_value_departs[nan-sum]` | `nan == 6.0`: a NaN never leaves the window |
| F4 | `_float_mean` returns `ratio(1) / count` | contract + aggregate `-k mean` | exit 1, `test_pp3_reduction_contract[Float64-mean]` | `6755307301435425.0 == 6755307301435426.0`: double rounding against the exact model |
| F5 | float ordering requires `isinstance(previous, int)` | contract, aggregate, window `-k "min or max"` | exit 1, `test_pp3_reduction_contract[Float64-min]` | `nan == inf`: NaN no longer ordered above numbers |
| F6 | `_logical` reuses one state for every factory call | groupby + grouped context | exit 1, `test_all_reductions_and_schema` | group `b` reported counts, distinct values and extrema accumulated from group `c` |
| F7 | Int64 totals use `_FloatTotal` (typed dispatch wrong) | contract `-k sum` | exit 1, `test_h2_integer_sum_does_not_depend_on_row_order[012]` | `SchemaError: Int64 cannot store float`: the sum result had the wrong exact type |
| F8 | `_IntegerTotal.update` checks the intermediate total | contract `-k sum` | exit 1, `test_h2_integer_sum_does_not_depend_on_row_order[012]` | `ComputeError: Int64 overflow` on a valid final total |

Eight faults were detected. F2 is a proved equivalent, recorded together with its detectable reader-level variant F2b. These IDs are local to P08 and unrelated to the instructor sabotage IDs.

### Commands and results

| Check | Command | Result |
| --- | --- | --- |
| Clean controls before changes | `env HYPOTHESIS_PROFILE=dev uv run --locked pytest -q -p no:cacheprovider` on 9 reduction, window, partition and complexity modules | 952 passed, 35.8 s |
| Affected modules, dev | 17 modules (aggregate, reduction contract, Series, eval, groupby, grouped context, window, partitioned window, partition, expression fuzz and properties, operator contract, contextual oracles, lazy optimizer, pushdown and frame, complexity) | 2,812 passed, 87.6 s |
| Affected randomized modules, CI profile | `env HYPOTHESIS_PROFILE=ci uv run --locked pytest -q -p no:cacheprovider` on 14 of those modules | 2,295 passed, 0 failed, 438.2 s, pytest exit 0. A first attempt never started because `/usr/bin/time` is absent (exit 127) and is not counted |
| H6/H7 verbatim | P07 scratch harness `test_h6.py`, `test_h7.py` | 17 passed |
| H2 | `pytest tests -k "h2 or H2"` | 6 passed |
| Complexity counters | `tests/test_complexity.py -k growth -s`, P07 against P08 | 48 identical measurement lines |
| Ruff | `uv run --locked ruff check .`; `ruff format --check .` | pass; 91 files formatted |
| mypy | `uv run --locked mypy miniframe tests` | no issues in 83 files |
| Full dev suite | `env HYPOTHESIS_PROFILE=dev uv run --locked pytest -q` | 4,519 passed, 120.5 s (P07: 4,460) |
| Whitespace | `git diff --check` | pass |

No full CI-profile coverage campaign was run in P08 (P07 holds the latest one; P09 owns the next). No benchmark suite, sabotage replay or P04 timing campaign was run. Test delta: +59 new checks (+11 Float64 lifecycle cases, +4 sliding state, +11 registry entries, +22 checked-storage boundary, +7 rolling guard, +4 `Over` operand guard), none from splitting existing tests.

### LOC (cloc 2.10, Appendix A classification)

| Measure | HEAD `f692f3a` | P08 working tree |
| --- | ---: | ---: |
| Original classified paths, sort-merge excluded | 3,486 | 3,583 |
| Sort-merge exclusion | 49 | 49 |
| `expr_schema.py` | 141 | 141 |
| Expanded algorithmic core | 3,627 | 3,724 |
| All production code | 4,209 | 4,306 |
| Tests | 19,649 | 19,742 |

`kernels/aggregate.py` grew from 265 to 360 code lines: typed cell readers, three bound-state classes, result functions and spec helpers. There is no duplicated numerical algorithm or registry.

### Remaining risks

- Extrema stay typed over `CellValue` with a validated comparison boundary instead of generic `Extreme[T]`. A generic version would need typed text and Boolean readers that duplicate `Column._get_at`.
- The 13 retained casts depend on validation that runs immediately before them. Removing them needs per-dtype validators, an arithmetic operand refactor or a tagged join pair, deferred as unrelated refactors.
- The bind-time numeric check does not detect storage replaced *during* a reduction. That is unsupported mutation of internal buffers (design §4.4).
- The timings come from one machine and one session.

## P09 verification

**Starting state.** Branch `dev` at HEAD `123423b` (`refactor(aggregate): make accumulator types explicit`), with a clean working tree. P00–P08 are inherited evidence.

**Execution restriction.** P09 ran no mutation-tool command. That covers mutmut in any form: no generation, statistics, smoke or campaign, and no import of runner functions. The mutmut 3.8.1 behavior described here comes from reading its installed source (`configuration.py`, `__main__.py`, `stats.py`, `type_checking.py`, `mutation/trampoline.py`, `mutation/trampoline_templates.py`, `mutation/file_mutation.py`, `utils/file_utils.py`, `runners/harness.py`, `workers/isolation.py`). Its version comes from package metadata.

### CI database cache

| Element | Implementation and evidence |
| --- | --- |
| Original workflow | `push` and `pull_request` triggers, `contents: read`, one `checks` job, pinned checkout and setup-uv, then `uv sync --locked`, ruff, format, mypy and pytest with coverage under `HYPOTHESIS_PROFILE: ci`. No cache. |
| Database path | `<cwd>/.hypothesis/examples`. The probes printed `DirectoryBasedExampleDatabase('/home/alysseum17/MiniFrame/.hypothesis/examples')` for dev and ci. CI runs pytest from the checkout root. Only `examples/` is cached, not `constants/` or `patches/`. |
| Profile source | `HYPOTHESIS_PROFILE: ci` moved to job `env`, so the key and pytest read one value. |
| Key step `hypothesis-key` | Runs after mypy. Writes `prefix=hypothesis-v1-$GITHUB_JOB-$HYPOTHESIS_PROFILE-$RUNNER_OS-$RUNNER_ARCH-<impl>-<major.minor>-<hashFiles('uv.lock')>-` to `$GITHUB_OUTPUT`. The Python identity comes from `uv run --locked python`. |
| Restore step | `actions/cache/restore@55cc8345863c7cc4c66a329aec7e433d2d1c52a9 # v6.1.0`. `path: .hypothesis/examples`, `key: <prefix><run_id>-<run_attempt>`, `restore-keys: <prefix>`. It runs immediately before pytest. A prefix match restores the newest compatible entry from any commit. |
| Save step | `actions/cache/save@55cc834… # v6.1.0` with `key: ${{ steps.hypothesis-restore.outputs.cache-primary-key }}`, so there is a single key definition. `if: always() && (steps.tests.outcome == 'success' \|\| steps.tests.outcome == 'failure')`. |
| Pin verification | `git ls-remote https://github.com/actions/cache`: `refs/tags/v6.1.0` and `refs/tags/v6` resolve to `55cc834…`. That commit (2026-06-23, "Merge pull request #1768 from jasongin/readonly-cache") has `package.json` version 6.1.0. The other action pins are unchanged. |
| Action source facts | `dist/restore-only` sets the `cache-primary-key` output before the lookup, so it exists on a miss. It is absent only when the cache service is unavailable or the event has no ref. `dist/save-only` `saveImpl` catches every error as a warning: a missing path, an empty key ("Key is not specified."), a reservation conflict or a denied write. The save step therefore never changes the job result. |
| Structural validation | actionlint is not installed and was not added. A PyYAML 6.0.3 checker covered these points: <ul><li>YAML 1.1 loads `on` as boolean `True`, and the checker accounts for it; the triggers are unchanged.</li><li>Permissions, the unchanged commands, and the setup-uv inputs `0.13.9` and `3.14` are as before.</li><li>Every action is pinned to a 40-hex SHA, and step IDs are unique.</li><li>Every `steps.X` reference points to an earlier step, and expressions use only documented functions.</li><li>Restore and save inputs are a subset of the pinned `action.yml` inputs, and the save key names a real restore output.</li><li>The restore step sits immediately before pytest and the save step is last. The paths match, the key is prefix + run identity, `restore-keys` is the prefix, and nothing uses `continue-on-error`, a matrix or `pull_request_target`.</li></ul>A generic parser cannot validate all GitHub expression semantics. |
| Key script executed | Run with simulated runner variables. Baseline and repeat gave the same `hypothesis-v1-checks-ci-Linux-X64-cpython-3.14-ef0ffb85…-`. A different lockfile, macOS/ARM64 or the dev profile each gave a disjoint prefix. `UV_PYTHON=3.13` fails, because the lock requires `==3.14.*`. |

Static scenario review (no remote run):

| # | Scenario | Expected behavior |
| --- | --- | --- |
| 1 | First run, no cache | The restore misses and only logs. pytest creates the database, and the save stores it under prefix + run id. |
| 2 | Successful run | `tests.outcome == 'success'`, so the save runs. |
| 3 | Failed pytest | `always()` reaches the save step and `outcome == 'failure'` saves the counterexample. The job stays failed. |
| 4 | Later compatible run | `restore-keys` matches the newest entry for the prefix, and Hypothesis replays saved failures in its reuse phase. |
| 5 | Rerun attempt | `run_attempt` increments, so the key is new. The restore can pick up the previous attempt's entry. |
| 6 | Different lockfile | The lock hash changes the prefix, so the database starts fresh. |
| 7 | Different Python | The implementation and version are in the prefix. The lock also rejects other minor versions. |
| 8 | Different OS or arch | `RUNNER_OS` and `RUNNER_ARCH` are in the prefix, and cross-OS archives stay disabled. |
| 9 | Pull-request scope | Writes go to the PR merge ref. The PR reads its own, base and default-branch caches, and its entries are invisible to other branches and PRs. Fork writes may be denied as a warning. No privileges were added. |
| 10 | Earlier setup failure | The key, restore and tests steps are skipped by the implicit `success()`. `tests.outcome == 'skipped'`, so no save. A cancelled pytest gives `cancelled`, so no save. |

**Local persistence experiment.** The ci profile ran through the project `conftest` as a plugin, in temporary working directories (`scratchpad/p09/persist`). The user's database was untouched.

| Step | Result |
| --- | --- |
| Empty database. Property `@given(st.integers())` asserting `x < 1000` | Exit 1. Shrunk to `x=1000`, printed `@reproduce_failure('6.170.17', b'AEID6A==')`, and 19 files written to `examples/`. |
| Copy to a fresh directory | `diff -r` identical. |
| Restored copy, phases `explicit,reuse` only | Exit 1 on `x=1000`. |
| Control without a database, same phases | No example executed; Hypothesis reported a skip. |
| Fresh directory, blob decorator, `database=None` | Exit 1 on `x=1000`. |

The restored-only failure plus the empty control shows replay from the database, not rediscovery. Real-suite evidence then arrived by chance. The full CI-profile run (below) stored a contextual-oracle counterexample in the local database. A later plain `HYPOTHESIS_PROFILE=dev` run of that node failed in 0.8 s with the same blob.

### Profiles and mutation scope

| Profile probe (with `conftest`) | max_examples | derandomize | print_blob | deadline | database |
| --- | ---: | --- | --- | --- | --- |
| dev | 100 | False | True | 200 ms | `<cwd>/.hypothesis/examples` |
| ci | 500 | False | True | 200 ms | `<cwd>/.hypothesis/examples` |
| mutation | 30 | True | True | None | None (Hypothesis disables it for derandomized runs) |

AST count: 66 `@given` functions and 26 `@example` decorators. No existing test changed apart from `conftest.py`.

**Mutation scope.** `only_mutate` grew from 9 to 26 sorted, unique paths:

- the 25 instructor modules;
- `miniframe/expr_schema.py`.

A replicated `fnmatch` selection over `os.walk(source_paths)` matches 26 of the 32 package `.py` files, and every pattern matches a file. The 6 unmatched files are `miniframe/__init__.py`, `miniframe/io/__init__.py`, `miniframe/kernels/__init__.py`, `miniframe/lazy/__init__.py`, `miniframe/ops/__init__.py` and `miniframe/errors.py`. The five `__init__.py` files only re-export names or hold a docstring, and `errors.py` holds only exception declarations.

These settings are unchanged: `process_isolation`, `forkserver_warmup`, `source_paths`, test selection, `also_copy` and the pytest benchmark exclusion. `tomllib` parses the file, and `uv.lock` is unchanged.

`tests/test_mutation_configuration.py` adds 8 tests:

- scope equals the package minus the exclusions, contains the instructor scope and `expr_schema.py`, and has no duplicates;
- the copy and selection settings;
- the recursion helper for five marker values and for the absent case.

The scope test also works inside `mutants/`. `copy_src_dir` copies every source file, and the default `also_copy` includes `pyproject.toml`.

### Recursion mitigation

**Marker semantics (source).**

- `set_mutant_under_test` exports `MUTANT_UNDER_TEST` for any non-None name, and an empty name counts.
- `__main__.py` sets it as follows:

| Line | Value |
| --- | --- |
| 242 | `fail` |
| 251 | `""` |
| 323 | `stats`, plus `MUTMUT_DEPENDENCY_DEPTH` |
| 684 | `list_all_tests` |
| 948 | `mutant_generation` |
| 987 | `""`, the clean run, which aborts on failure |

- `workers/isolation.py:588` and `:856` set mutant names in forked children.
- `PytestRunner` runs `pytest.main` in-process inside `mutants/`.
- Each trampoline call adds frames, and in stats mode it also adds `MutmutCallStack` bookkeeping.

**Implementation.**

- `tests/mutation_support.py` computes `max(current, 4000)` when the marker is present.
- `tests/conftest.py` applies it at import, before collection.
- No production module calls `setrecursionlimit`.

**Ordinary deep plan.** It passes with a limit of 803 and fails at 799 with `RecursionError` at `column.py:161`. A limit of 4,000 leaves room for at least four times the frames.

**Subprocess probes.** These ran ordinary pytest with a reporting plugin, and the marker was simulated.

| Case | Limit at session start |
| --- | ---: |
| Marker absent, dev | 1000 |
| Marker absent, ci | 1000 |
| Marker absent, mutation | 1000 |
| `stats` | 4000 |
| `""` | 4000 |
| `miniframe.ops.sort.x_argsort__mutmut_1` | 4000 |
| 6000 set before conftest, `stats` | 6000 |
| `import miniframe` with or without the marker | 1000 → 1000 |

**Deep plan.** It passed under dev, ci, mutation, mutation with `stats`, mutation with `""`, and dev with a mutant name. Simulation does not add trampoline frames.

### Instruction-monitor review (static)

Trampoline dispatch lives in `mutmut/mutation/trampoline.py`, outside the `miniframe` path filter. The original copies and the mutants are compiled from `mutants/miniframe/` and counted there. mutmut does not use `sys.monitoring`. The P04 patches of `join._hash_key`, `sort._precedes`, `groupby.distinct_key`, `aggregate._IntegerTotal.update` and similar targets replace trampoline attributes that the original copies still look up by name. The growth tests compare ratios between sizes. No finite Hypothesis deadline exists under the mutation profile.

The remaining risk is a mismatch between the imported and the executed `miniframe`, which would give zero counts. The clean instrumented run must pass these tests before P11 trusts results. A narrow ordinary run under `HYPOTHESIS_PROFILE=mutation` passed 69 of 69 tests:

- `test_complexity.py`;
- `test_instruction_growth.py`;
- `test_mutation_configuration.py`;
- `test_oracle_deviations.py`;
- the deep-plan node.

### Commands and results

| Check | Command | Result |
| --- | --- | --- |
| Ruff | `uv run --locked ruff check .` | exit 0 |
| Format | `uv run --locked ruff format --check .` | exit 0, 94 files |
| mypy | `uv run --locked mypy miniframe tests` | exit 0, 85 files |
| Whitespace | `git diff --check`, plus `--no-index` for the 3 new files | exit 0 |
| Dev suite | `env HYPOTHESIS_PROFILE=dev uv run --locked pytest -q` | **4,527 passed**, 0 failed or skipped, 125.4 s, exit 0 (P08: 4,519) |
| CI-profile coverage, run once | `env HYPOTHESIS_PROFILE=ci uv run --locked pytest --cov=miniframe --cov-branch` | **Exit 1: 4,526 passed, 1 failed**, 0 skipped, 518.5 s (520 s wall). Statements 3,500/3,512 = 99.66%, branches 1,329/1,344 = 98.88%, combined 99.44%; the 90% gate was reached. P07: 4,460 tests, 99.65%, 98.89%, 99.44%. |
| H6/H7 | P07 scratch harness | 17 passed |
| H2 | `pytest tests -k "h2 or H2"` | 6 passed |
| Mutation-profile probe | the narrow selection above | 69 passed |

**CI-profile failure: pre-existing, outside MiniFrame.**

- **Failing node.** `test_contextual_oracles.py::test_generated_contextual_trees_match_independent_oracles[select-shared]` failed on `assert oracle.height == result.height` (`1 == 2`).
- **Case.** In `select` on a 2-row frame, the tree is `first(cum_min(cum_min(lit(None: String)))) == first(cum_min(lit(None: String))).over(...)`. Its blob is `AXicc2R0ZGJ0ZHBkABGMDCAWFsgChkyOTI7MjoyOrI5sWNRwOoLNQUAAAlELXA==`.
- **Same failure on committed code.** The blob applied with `database=None` to a `git archive` of HEAD `123423b` fails identically. P09 therefore did not cause it. P09 changed no production code or oracle, and the recursion limit stays at 1,000 in this run.
- **MiniFrame agrees with the independent model.** `assert_matches` passed in every execution mode. Only the Polars comparison failed.
- **Polars 2.1.0 is internally inconsistent.** For `pl.lit('z').first() == pl.col('k').first().over('k')` on 2 rows, eager `DataFrame.select` gives 1 row. Lazy `select` gives 2, and the over side alone gives 2. On the generated tree, lazy `select` gives 2 rows with and without optimizations, while eager gives 1.
- **Hypothesis's hint is noise.** The reported `frame.py:139–140` lines are `__repr__`, which only formats the assertion message.
- **Not fixed in P09.** Changing the contextual oracle is a test-semantics change outside P09. The CI gate was not rerun to obtain a pass.

The counterexample is in the local `.hypothesis/examples`, which was left intact. Until a decision is made, local runs of that node will replay it and fail.

### LOC

| Measure | HEAD `123423b` | P09 working tree |
| --- | ---: | ---: |
| Expanded algorithmic core | 3,724 | 3,724 |
| All production code | 4,306 | 4,306 |
| Tests | 19,742 | 19,808 |

There is no production diff.

### Pending

- A GitHub Actions run showing a save on failure and a later restore.
- Canonical 26-module mutmut statistics, the instrumented clean control including the complexity tests, the deep plan under real trampolines, and a small smoke run. Procedure: `docs/mutation-runbook.md`. Each needs separate authorization.
- A decision on the Polars eager-select discrepancy. Resolved in P09.1 below.

### P09.1 verification

**Scope.** P09.1 corrects the Polars execution path of the contextual oracle, which the reviewer approved. The original P09 run remains the historical result above: 4,526 passed, 1 failed, exit 1. Production code did not change.

**Counterexample.** The minimized `Case` was recovered in full from the CI log:

- **Context and domain:** `select`, shared.
- **Data (2 rows):** `k = ['x', 'x']`, `j = [0, 0]`, and `a`, `b`, `f`, `p`, `s` and `c` all null.
- **Tree:** `eq(first(cum_min(cum_min(lit(None: String)))), over(first(cum_min(lit(None: String))), keys=('k',)))`, with output dtype Boolean, non-scalar.

The failure reproduced twice on the unchanged oracle before any edit: by replay from the preserved local database, and with the blob `AXicc2R0ZGJ0ZHBkABGMDCAWFsgChkyOTI7MjoyOrI5sWNRwOoLNQUAAAlELXA==` in a scratch copy.

**Expected result, from design §4.5.**

1. The literal is a scalar operand of a window, so it spreads to the context's 2 rows. Both `cum_min`s give `[null, null]`, and `first` gives a scalar null.
2. `over('k')` has one group, `x`, of 2 rows. Its `first` is null, which spreads back to both rows.
3. `==` is row-local and propagates null.

Result: schema `{out: Boolean}`, shape `(2, 1)`, cells `[None, None]`.

| Execution of the exact case | Schema | Shape | Values |
| --- | --- | --- | --- |
| 1. MiniFrame eager | out: Boolean | (2, 1) | None, None |
| 2. MiniFrame plain lazy | out: Boolean | (2, 1) | None, None |
| 3. MiniFrame optimized lazy | out: Boolean | (2, 1) | None, None |
| 4. Python contextual reference (`select_values`) | Boolean | 2 cells | None, None |
| 5. Polars 2.1.0 eager `DataFrame.select` | out: Boolean | **(1, 1)** | None |
| 6. Polars `LazyFrame.select().collect()` | out: Boolean | (2, 1) | None, None |
| 7. Polars lazy with `QueryOptFlags.none()` | out: Boolean | (2, 1) | None, None |

**Cause.** In Polars 2.1.0, `DataFrame.select` is `self.lazy().select(...)._collect_eager(optimizations=QueryOptFlags._eager())`. `_eager()` disables all optimizations and sets the internal `eager` flag. Row 7 also disables all optimizations but leaves `eager` false, and it is correct. The same expression object and frame are used in rows 5–7.

This rules out the neutral-tree translation, the `pl.repeat(…, pl.len())` scalar adaptation, the dtypes (a typed `pl.lit(None, pl.String)` with no casts) and the `pl.col("k")` partition. The defect is confined to Polars' eager flag.

**Trigger.** The probes used `pl.lit('z').first() == pl.col('k').first().over('k')`:

| Partition of `k` | Eager `select` | Eager `with_columns` |
| --- | --- | --- |
| One group of 2 or 3 rows: `[x,x]`, `[x,x,x]`, `[z,z]`, `[null,null]` | 1 row | `InvalidOperationError` |
| Several groups: `[x,y]`, `[x,x,y]`, `[z,x,z,null]` | correct | correct |
| Singleton or empty | correct | correct |

Lazy `select` and lazy `with_columns` were correct in every case. Group-by aggregation showed no eager/lazy difference in the probes.

**Fixed oracle policy.** In `polars_result`, `select` and `with_columns` now run as `frame.lazy().select(…).collect()` and `frame.lazy().with_columns(…).collect()`. `group_by().agg` stays eager, because no evidence showed a problem there.

The policy is fixed before evaluation and never consults MiniFrame's output. Nothing is repeated, truncated or padded, and no engine is chosen by agreement. Everything else in the comparison is unchanged:

- the generator and both translations;
- scalar broadcasting from the tree's metadata;
- the exact schema, height, dtype and cell assertions;
- all three MiniFrame modes and the input-immutability check;
- the exceptional-domain checks and the Hypothesis settings.

**Permanent regressions.** `tests/test_contextual_oracles.py::test_scalar_compared_with_partitioned_result` has 10 cases: each of 5 trees, in both `select` and `with_columns`.

| Case ID | Tree | Keys | Expected cells |
| --- | --- | --- | --- |
| `recovered-null` | recovered tree | `[x, x]` | `[None, None]` |
| `one-group` | `first(lit('z')) == first(col k).over(k)` | `[z, z]` | `[True, True]` |
| `several-groups` | same | `[z, x, z, None]` | `[True, False, True, None]` |
| `singleton` | same | `[z]` | `[True]` |
| `empty` | same | `[]` | `[]` |

Each case runs these checks:

- the reference model against the hand-written cells;
- `check_case`, which compares all three MiniFrame modes with the reference and then compares Polars;
- the exact height, `pl.Boolean` schema and cells of the corrected Polars result.

With the old eager oracle restored in a scratch copy, exactly the four single-group cases failed (`recovered-null` and `one-group`, each in both contexts), and the other six passed.

**Registry entry.** `deviation-20-single-group-over-comparison` was added to design §12 and `DEVIATIONS`, after entry 19, with IDs and order preserved. It is recorded as a Polars execution inconsistency, not a MiniFrame semantic choice. Its check asserts:

- MiniFrame `select` and `with_columns`;
- Polars lazy `select` and `with_columns`;
- DuckDB `first_value(k) over(partition by k order by i)`, which gives two true values.

It asserts the eager 1-row result and the eager `InvalidOperationError` only when `pl.__version__ == "2.1.0"`, so the check does not require Polars to stay wrong.

**Focused verification.**

| Check | Result |
| --- | --- |
| Original node, database replay, unchanged oracle | failed `1 == 2` |
| Blob in scratch copy, unchanged oracle | failed `1 == 2` |
| Original node, database replay, corrected oracle | passed (database preserved) |
| Blob in scratch copy, corrected oracle | `DidNotReproduce`: the case now passes |
| New regressions | 10 passed |
| `tests/test_contextual_oracles.py`, dev / ci | 211 passed (17.2 s) / 211 passed (84.1 s) |
| Contextual select property, ci profile, `--hypothesis-seed` 0–4 | all passed (12–14 s per seed) |
| Deviation tests | 21 passed |
| Contextual, DataFrame-oracle, expression fuzz and property, grouped-context, operator-contract and deviation modules, dev | 1,123 passed |

A scratch counting plugin confirmed that the external comparison stays active for every recorded seed:

| Seed | Polars comparisons | `select` / `with_columns` | Rows compared | Single-group trigger cases |
| --- | ---: | --- | ---: | ---: |
| 0 | 500 | 295 / 205 | 3,199 | 39 |
| 1 | 500 | 336 / 164 | 3,004 | 49 |
| 2 | 500 | 306 / 194 | 3,001 | 45 |
| 3 | 500 | 324 / 176 | 3,140 | 55 |
| 4 | 500 | 310 / 190 | 3,066 | 42 |

**Final gates.**

| Check | Command | Result |
| --- | --- | --- |
| Ruff | `uv run --locked ruff check .` | exit 0 |
| Format | `uv run --locked ruff format --check .` | exit 0, 94 files |
| mypy | `uv run --locked mypy miniframe tests` | exit 0, 85 files. The first attempt flagged the `keyed` helper's dict typing; it was fixed before the suites ran. |
| Whitespace | `git diff --check`, plus `--no-index` for the new files | exit 0 |
| Dev suite | `env HYPOTHESIS_PROFILE=dev uv run --locked pytest -q` | **4,538 passed**, 0 failed or skipped, 121.7 s, exit 0 |
| CI-profile coverage, run once after the correction | `env HYPOTHESIS_PROFILE=ci uv run --locked pytest --cov=miniframe --cov-branch` | **4,538 passed**, 0 failed or skipped, 526.1 s (528 s wall), exit 0. Statements 3,500/3,512 = 99.66%, branches 1,329/1,344 = 98.88%, combined 99.44%; 90% gate reached. |

The 4,538 tests are 4,527 plus the 10 regressions plus 1 deviation case.

**Scope wording corrected.** The package has 32 Python files. 26 are mutated and 6 are excluded: 5 `__init__.py` files (`miniframe/`, `io/`, `lazy/` re-export; `kernels/`, `ops/` docstring only) and `errors.py`. The corrections are in `docs/mutation-runbook.md`, `docs/testing-audit.md`, design §10.7, EF-076 and the P09 section above. `only_mutate` is unchanged.

The runbook now qualifies the growth-ratio statement. Per-call overhead can shift a measured ratio when the operation mix changes with input size. The clean instrumented run remains pending.

**Status.** EF-072, EF-073, EF-075 and EF-077 stay PARTIAL until the remote and real-runner checks run. No mutation-tool command was executed.

## P10 verification

The full record, including per-fault ledgers, campaign tables, triage and the evidence manifest, is in [final-adversarial-audit.md](final-adversarial-audit.md). Raw evidence is outside the repository in `~/miniframe-p10-audit/`. Earlier records above are unchanged.

**Candidate.** Starting candidate `0a8e570`. The final candidate is the same production code (byte-identical `miniframe/`, `pyproject.toml`, `uv.lock`) plus three test changes:

- `test_instruction_growth.py::test_contextual_group_instruction_growth[agg|over]`;
- the `conftest.py::unicode_ready` session fixture;
- the opt-in benchmark `tests/benchmarks/test_construction_growth.py`.

**Historical replay (EF-084, EF-014).**

- Instructor IDs 1–68: 34 exact diffs and 34 adaptations. The instructor's final rewrites of IDs 1–18 are unavailable, so the original midterm diffs were used.
- Targeted and full-suite runs each detect 67 of 68 with the default suite. S53 survives the default suite, by design, and fails its explicit opt-in timing gate (68 of 68 only with that opt-in gate): best-of-three ratio 16.513 against 4.000 clean.
- S54, S59, S60 and S61 keep byte-identical outputs and fail their counters (S54 quadratic comparisons; growth ratios 3.86, 3.95 and 3.17). S58 makes optimized collect return rows where plain collect raises `SchemaError`, and 106 `test_comparison_contract` cases catch it.
- Local catalogs: design 11, gap 13 and survivor 18, all 42 detected in both runs. D03 equals S47 and is not counted twice.
- One invalid injection on the auditor's side (S39 rev1, `NameError`) was repaired and is recorded.

**Fresh faults (EF-085).** 30 faults, all activated. F01–F26 came from the hypothesis list written before any test was read; F27–F30 were designed after limited test exposure (P11C correction).

- Initial: 27 of 30 detected; F15, F25 and F26 survived.
- After strengthening: 30 of 30 detected, plus the sibling F15b. The initial and strengthened figures are separate measurements.

**Randomized campaigns (EF-086).** Every count is an actual execution with a recorded seed:

- 8,000 exact-numeric cases;
- 6,000 MF1 frames and 62 corruptions;
- 8,000 lazy pipelines, 2,610 of them compared with Polars;
- 52,000 DuckDB window comparisons;
- 6,000 CSV files;
- 6,000 stateful sequences;
- 100,500 generated property examples on three new seeds.

**Triage (EF-087).**

- A: none.
- B: the three fresh testing gaps F15, F25 and F26, and separately C3, a test-infrastructure issue (a cold Hypothesis Unicode cache made `test_pp6_…[select]` fail its health check in a fresh clone).
- C: C1 (Polars 2.1.0 returns -0.0 for `lit(0.0) - col` on columns of two or more rows), C2, C4, C5.
- D and E: none.

| Final gate | Result |
| --- | --- |
| `uv run --locked ruff check .` | exit 0 |
| `uv run --locked ruff format --check .` | exit 0, 96 files |
| `uv run --locked mypy miniframe tests` | exit 0, 86 files |
| `env HYPOTHESIS_PROFILE=dev uv run --locked pytest -q` | 4,540 passed, 124.5 s |
| `env HYPOTHESIS_PROFILE=ci uv run --locked pytest --cov=miniframe --cov-branch` | 4,540 passed, 521.4 s; 99.66% statements, 98.88% branches, 99.44% combined (equal to P09.1) |
| `git diff --check` | exit 0 |
| LOC (cloc 2.10, Appendix A) | expanded core 3,724; production 4,306; tests 19,906 (P11C: 19,941 when the 35-line opt-in `test_construction_growth.py` is counted, see EF-090) |

**Status.** The sixteen P10 rows are DONE, pending a human-reviewed commit. EF-072, EF-073, EF-075 and EF-077 stay PARTIAL. No mutation tool was run and no remote CI was triggered.

## P11 release verification

The full record is in the [release mutation audit](release-mutation-audit.md); the per-survivor ledger is [release-mutation-survivors.csv](release-mutation-survivors.csv). Raw evidence stays outside the repository under `~/.local/state/miniframe/mutation/b1e6b655eefc172d3905d0a52a186a959b2499d6/` (frozen, unchanged) and `~/.local/state/miniframe/p11c/b1e6b655eefc172d3905d0a52a186a959b2499d6/`.

**Campaign (EF-075, EF-077, EF-079, EF-088, EF-089).** 26 modules, 6,843 mutants at `b1e6b65`: 5,787 killed, 226 survived, 11 timeouts, 819 exit 255. Strict 84.57%, inclusive 96.70%. The 25-module subset without `expr_schema.py`: 6,578 mutants, 84.16% / 96.78%.

**Runner outcomes (EF-080).** 35 exit-255 replays: 33 collection errors and 2 `conftest.py` import errors caused by the mutant, none a test failure or tool fault; 784 not replayed. All 11 timeouts are mutation-induced nontermination.

**Survivors (EF-081).** A 8, B 0, C 63, D 67, E 15, F 14, G 59, H 0. Three test files gain 17 cases; all 8 gaps are killed in actual targeted mutmut replays, reported separately from the frozen score.

**Final gates (EF-091).** All pass: 4,557 tests, 99.44% combined coverage. Benchmarks pass.

**LOC (EF-090).** Expanded core 3,724; production 4,306; tests 19,941 at `b1e6b65` and 19,983 after P11C.

**Still open.** EF-072 and EF-073 (no pushed workflow run) and EF-093 (human review, commit, push, merge and verification of `main`).

## P11D final confirmation campaign

The [final mutation report](final-mutation-report.md) is the definitive mutation record. A human launched one campaign with the unchanged P11 scripts, inventory and partition against `e4c8fe36e7a36e5f296eecaaac8e47a3246abc34` (production code identical to `b1e6b65`, 4,557 tests). Its root is `~/.local/state/miniframe/mutation/e4c8fe36e7a36e5f296eecaaac8e47a3246abc34/`.

**Result.** 5,793 killed, 218 survived, 13 timeouts, 819 exit 255; strict 84.66%, inclusive 96.81%.

**Per-ID comparison with `b1e6b65`.** 6,833 outcomes unchanged. The 8 P11C testing gaps changed from survived to killed, and `kernels.cast.to_float` mutants 9 and 10 changed from killed to timeout. No mutant newly survives.

**Timeout diagnosis.** A bounded replay of the two new timeouts with a clean control found no nontermination. The exact cause of the changed verdicts is not established.

**Survivors.** The 218 survivors keep their P11C classifications: 63 equivalent, 67 unreachable, 15 noncontractual, 14 type-only and 59 tool limitation. No genuine testing gap or production defect remains among them.

**Status.** No production, test or configuration file changed. EF-072, EF-073 and EF-093 remain open for the reasons above.

## Remote Hypothesis cache verification

**Final `main` CI.** [Run 48790339809](https://github.com/Alysseum17/MiniFrame/actions/runs/48790339809) on `089c710` (pull request #5) passed: lint, format and mypy, 4,557 tests, 99.44% combined coverage. Its restore reported `Cache not found` for `<prefix>48790339809-1`, and its save logged `Path Validation Error` because `.hypothesis/examples` did not exist. `<prefix>` is `hypothesis-v1-checks-ci-Linux-X64-cpython-3.14-b487ace80849153303b46f272ac485be9c0aed81c558d6c8946b21460b3dece7-`.

**Cause and correction.** Hypothesis 6.170.17 loads its built-in `ci` settings, with `database=None`, when `CI` or `GITHUB_ACTIONS=true` is set. The project `dev` and `ci` profiles had no parent and inherited that, so CI never wrote a database. `tests/conftest.py` now passes `database=DirectoryBasedExampleDatabase(".hypothesis/examples")` to both. Effective settings of `dev`, `ci` and `mutation` were compared before and after locally, under `CI=true` and under `GITHUB_ACTIONS=true`: only the `dev` and `ci` database changed, and `mutation` is identical, including `database=None`.

**Experiment.** A human pushed the temporary branch `verify/hypothesis-cache` at `a923e56` (`089c710` plus the correction and one intentionally failing probe). [Attempt 1](https://github.com/Alysseum17/MiniFrame/actions/runs/48806567044/attempts/1) of run 48806567044 failed only on the probe, saved `<prefix>48806567044-1` (1,256 B, cache id 11973472321). [Attempt 2](https://github.com/Alysseum17/MiniFrame/actions/runs/48806567044/attempts/2), a rerun of the same commit, restored that key and replayed `x=1000` with `Phase.reuse` only, reproducing the failure. Details in the [testing audit](testing-audit.md#remote-hypothesis-cache-verification).

**Status.** EF-072 and EF-073 are DONE. EF-093 was PARTIAL until the correction was merged to `main` and CI passed there; see [final release reconciliation](#final-release-reconciliation). The final mutation campaign predates the correction; production code, mutation configuration, test cases and effective mutation-profile settings are unchanged. The probe was never added to `dev` or `main`.

## Final release reconciliation

**Release.** [Pull request #6](https://github.com/Alysseum17/MiniFrame/pull/6) merged `dev` (`48e3715`) into `main` as `770f902` on 2026-12-11. [Main CI run 48812298987](https://github.com/Alysseum17/MiniFrame/actions/runs/48812298987) on `770f902` passed: ruff check, ruff format, mypy, 4,557 tests and 99.44% combined coverage. `770f902` is the release HEAD. Later documentation-only commits do not change it.

**Mutation evidence.** The final campaign at `e4c8fe3` stands as recorded (strict 84.66%, inclusive 96.81%). The later `tests/conftest.py` correction changes only the `dev` and `ci` example database.

**Commit column.** Entries reading "pending human-reviewed commit" record the state when each row closed. All of that work is in `770f902`.

**Totals.** 96 rows, EF-001 to EF-096: 94 DONE, 1 DONE (decision: defer) (EF-078), and 1 DONE (technical release; Classroom submission pending) (EF-093). None are PARTIAL, TODO or DECISION REQUIRED.

**Human-only obligations.** The Classroom submission and the video defense. Neither is recorded as done.

## Report coverage

| Source | Tracker disposition |
| --- | --- |
| §1, executive summary (lines 34–57) | EF-001–EF-012, EF-016–EF-025, EF-029–EF-038, EF-043, EF-079, EF-084–EF-086. The estimated grade is historical context. |
| §2, changes since midterm (lines 58–91) | EF-005–EF-015, EF-033–EF-038, EF-065–EF-066, EF-072–EF-076, EF-084, EF-092. Preserve the approved shift to operation counts with opt-in timings, PP1–PP6, and accepted scope. |
| §3, remediation quality (lines 92–106) | EF-005, EF-007–EF-015, EF-039–EF-042, EF-071. The instructor traced two removed tests to deliberate contract changes. `test_checked_prefix_and_unbounded_mean` became final-bounds/mean checks, and `test_read_filesystem_error` became `test_missing_mf_file`. `test_base_handler_preserves_error_category_and_message` raised its own exceptions without exercising the library. Current source mappings for the other four are recorded individually. |
| §4, metrics (lines 107–115) | EF-001–EF-002, EF-068, EF-090–EF-092. [Local and historical measurements](final-baseline.md#historical-and-local-metrics). |
| §5, scope and standards (lines 116–122) | EF-002, EF-013, EF-083, EF-086, EF-090. Preserve the pure Python sort-merge oracle and use independent references. |
| §6, architecture and API (lines 123–155) | EF-010–EF-012, EF-021, EF-026, each §6 decision in EF-044–EF-055, and the three API observations in EF-056–EF-058. Five AST consumers and safe defaults in EF-059/EF-068. |
| §7, idioms (lines 156–169) | EF-012, EF-059–EF-063, EF-069–EF-071. Preserve historical style fixes without unrelated churn. |
| §8, exclusions and claims (lines 170–193) | EF-013, EF-015, EF-016–EF-028, EF-075–EF-076, EF-079–EF-082, EF-091–EF-092. Locally ran mypy and both suites. Benchmarks are opt-in. |
| §9, tests, costs and oracles (lines 194–251) | EF-013, EF-029–EF-038, EF-083, EF-086. Distinct concerns are shared production models, kernel/schema drift, cost seams and C-level work. |
| §10, randomized testing (lines 252–281) | EF-013, EF-037–EF-038, EF-072–EF-074, EF-083, EF-086. Preserve previously improved generator reach and keep CI counterexamples. |
| §11, readability (lines 282–299) | EF-015, EF-064–EF-066. Preserve meaningful stateful phases and exact negative assertions. |
| §12, negative scenarios (lines 300–320) | EF-016–EF-028, EF-044–EF-055, EF-066, EF-084. Prior cells and new negative matrix have separate preservation and fix gates. |
| §13, mutations (lines 321–369) | EF-014, EF-043, EF-067–EF-071, EF-075–EF-082, EF-089. |
| §14, sabotage evidence (lines 370–459) | S01–S68 above. Missed S58 owned by P03 and missed S53/S54/S59/S60/S61 by P04 (EF-035–EF-036 and EF-094–EF-096). EF-084–EF-085 cover known and fresh campaigns. |
| §15, confirmed defects (lines 460–537) | EF-003, EF-016–EF-027, EF-051–EF-052. [Expected and actual outcomes](final-baseline.md#confirmed-defects). |
| §16, further feedback (lines 538–543) | EF-005–EF-013, EF-033–EF-036, EF-075–EF-077, EF-082–EF-083, EF-086, EF-092. |
| §17, action items (lines 544–551) | EF-016–EF-038, EF-043–EF-082, EF-084–EF-093. Use the specific earlier sections and test gates for acceptance. |
| Appendix A (lines 552–590) | EF-002, EF-090. Count rules and local per-file breakdown in baseline. |
| Appendix B (lines 591–794) | EF-003, EF-016–EF-027, EF-029–EF-031, EF-035–EF-036. Executed H6/H7 only. Appendix B sabotage checks remain future replay evidence. |
| Appendix C (lines 795–1798) | Every supplied diff linked by S-ID above. Check-only applicability recorded. EF-084 owns execution. |
| Appendix D (lines 1799–1824) | EF-043 requires the exact equals survivor and its clean controls. EF-081 covers general survivor classification. |
