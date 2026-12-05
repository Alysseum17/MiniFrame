# Final mutation audit

Frozen production and baseline tests at `276fd03afa3acf9b798d9e0be604035a2350ebc1`. The per-mutant review uses the saved diffs from `results/survivors.json` in `~/.local/state/miniframe/mutation/276fd03afa3acf9b798d9e0be604035a2350ebc1/`. [Campaign integrity, scores and runner analysis](testing-audit.md#final-frozen-mutation-campaign) records the original results. The focused detections below are additional evidence.

## Survivor classifications

Each ID below refers to one frozen survivor. Shared rationales apply only to the IDs in the same bullet.

| Classification | A | B | C | Total |
| --- | ---: | ---: | ---: | ---: |
| Genuine testing gap | 6 | 3 | 31 | 40 |
| Genuine production correctness issue | 0 | 0 | 0 | 0 |
| Semantically equivalent mutant | 38 | 57 | 35 | 130 |
| Non-contractual change | 7 | 3 | 5 | 15 |
| Unreachable under documented invariants | 13 | 11 | 8 | 32 |
| Unresolved or insufficient evidence | 0 | 0 | 0 | 0 |
| Total | 64 | 74 | 79 | 217 |

## Genuine testing gap

- Dropping the opener uses ordinary creation permissions. A replacement temporary must remain private before the final chmod, including under umask 022. `miniframe.io._atomic.x__create_temporary__mutmut_9`.
- Choosing 0600 for a new file fails the documented ordinary-open mode under umask 022. `miniframe.io._atomic.x_atomic_write__mutmut_10`.
- Choosing 0666 for a replacement temporary allows group and other read bits before chmod under umask 022. `miniframe.io._atomic.x_atomic_write__mutmut_11`.
- Decimal 439 is octal 0667. It leaves an extra execute bit on a new file under umask 022. `miniframe.io._atomic.x_atomic_write__mutmut_12`.
- Reversing the condition changes both new-file mode and the replacement temporary's privacy under umask 022. `miniframe.io._atomic.x_atomic_write__mutmut_13`.
- Decimal 385 is octal 0601. The replacement temporary has an extra execute bit before chmod. `miniframe.io._atomic.x_atomic_write__mutmut_14`.
- When comparing an untyped null with a String scalar, the two-row materialization can exceed the offset limit even when a single cell fits. The typed-null comparison must succeed. `miniframe.eval.x__binary__mutmut_48`.
- Casting a String scalar back to String needs only one cell. The mutant duplicates its bytes and can exceed the storage offset limit before the identity cast. `miniframe.eval.x__elementwise__mutmut_14`.
- Filling a non-null String scalar must retain the value. Duplicating the scalar in the temporary column can exceed the offset limit before fill runs. `miniframe.eval.x__elementwise__mutmut_22`.
- The separator becomes XX punctuation between multiple rename pairs. A public explain line must describe all pairs in the established operation format. `miniframe.lazy.explain.x__format_node__mutmut_34`.
- The optimizer must still fold a successful scalar subexpression inside a predicate that cannot move. The mutant leaves the original unfurled subtree. `miniframe.lazy.optimizer.xǁ_Optimizerǁ_rewrite_filter__mutmut_17`.
- Inverting the membership check loses the safety proof when a crossed safe filter is rebuilt over a new child. A subsequent safe predicate cannot reach the lower filter and merge. `miniframe.lazy.optimizer.xǁ_Optimizerǁ_rewrite_filter__mutmut_69`.
- Adding None loses the same proof for the rebuilt filter. A third predicate then stays above the projection. `miniframe.lazy.optimizer.xǁ_Optimizerǁ_rewrite_filter__mutmut_70`.
- A bare name is a valid with_columns argument. Sending it to output_name raises TypeError during projection analysis for a valid query. `miniframe.lazy.optimizer.xǁ_Optimizerǁ_requirements__mutmut_42`.
- An invalid rename with a known child schema must remain a barrier. Otherwise pruning can remove the column that causes the rename collision and hide the original error. `miniframe.lazy.optimizer.xǁ_Optimizerǁ_rename_requirements__mutmut_3`.
- A cast has its declared target dtype when successful. Without that case the schema cannot infer it. `miniframe.lazy.schema.x_result_dtype__mutmut_4`.
- Successful arithmetic must infer the documented promoted numeric type. Removing the case sends it to the generic Boolean branch. `miniframe.lazy.schema.x_result_dtype__mutmut_5`.
- A partitioned aggregate preserves the reduction's result dtype. Dropping the Over case reports it as unknown. `miniframe.lazy.schema.x_result_dtype__mutmut_8`.
- These patterns no longer recognize the negation opcode. Negation preserves numeric dtype rather than producing Boolean. `miniframe.lazy.schema.x_result_dtype__mutmut_11`, `miniframe.lazy.schema.x_result_dtype__mutmut_12`.
- The arithmetic case no longer matches addition. It infers Boolean for a numeric result. `miniframe.lazy.schema.x_result_dtype__mutmut_17`, `miniframe.lazy.schema.x_result_dtype__mutmut_18`.
- The arithmetic case no longer matches subtraction. It infers Boolean for a numeric result. `miniframe.lazy.schema.x_result_dtype__mutmut_19`, `miniframe.lazy.schema.x_result_dtype__mutmut_20`.
- The arithmetic case no longer matches multiplication. It infers Boolean for a mixed numeric result. `miniframe.lazy.schema.x_result_dtype__mutmut_21`, `miniframe.lazy.schema.x_result_dtype__mutmut_22`.
- The arithmetic case no longer matches division. It infers Boolean for a Float64 result. `miniframe.lazy.schema.x_result_dtype__mutmut_23`, `miniframe.lazy.schema.x_result_dtype__mutmut_24`.
- A proper subset excludes the valid mixed Int64/Float64 pair. Its successful result must be Float64. `miniframe.lazy.schema.x_result_dtype__mutmut_35`.
- Forcing Float64 loses the documented Int64 type of integer addition. `miniframe.lazy.schema.x_result_dtype__mutmut_36`.
- Forcing Int64 loses numeric promotion for mixed operands. `miniframe.lazy.schema.x_result_dtype__mutmut_37`.
- Replacing and with or assigns Int64 to mixed nondivision operations and integer division. `miniframe.lazy.schema.x_result_dtype__mutmut_38`.
- Reversing the division check assigns Int64 to integer division. `miniframe.lazy.schema.x_result_dtype__mutmut_39`.
- Comparing against a misspelled division opcode assigns Int64 to integer division. `miniframe.lazy.schema.x_result_dtype__mutmut_40`, `miniframe.lazy.schema.x_result_dtype__mutmut_41`.
- Negating the all-integer operand check makes integer addition Float64 and can mark mixed addition Int64. `miniframe.lazy.schema.x_result_dtype__mutmut_42`.
- The partitioned aggregate must infer from its actual reduction. Passing None yields an unknown dtype. `miniframe.lazy.schema.x_result_dtype__mutmut_56`.
- Dropping every column is legal and leaves a known empty schema with the same height. Rejecting equal sets prevents later safe filters from merging. `miniframe.lazy.schema.xǁSchemasǁ_derive__mutmut_38`.
- Renaming every column is legal with unique targets. Requiring a proper subset loses the derived schema and prevents safe filter merging. `miniframe.lazy.schema.xǁSchemasǁ_derive__mutmut_49`.
- Two unknown key dtypes must not certify join metadata merely because both are represented by None. The mutant prunes the join inputs without proof of the key types. `miniframe.lazy.schema.xǁSchemasǁjoin_layout__mutmut_22`.

## Semantically equivalent mutant

- Comparison reaches the assertion only after both validity checks succeed. Both retrieved cells are therefore non-null. `miniframe.kernels.compare.x__compare__mutmut_48`.
- The sort flag helper returns exactly one direction and one null-placement flag per key, so strict zip cannot detect unequal lengths here. `miniframe.ops.sort.x_argsort__mutmut_54`, `miniframe.ops.sort.x_argsort__mutmut_58`, `miniframe.ops.sort.x_argsort__mutmut_59`.
- Each merge pass writes every destination index before swapping buffers. The filler is unread. `miniframe.ops.sort.x_argsort__mutmut_65`.
- The right-row marker is read only as truthy or falsy. Both 1 and 2 record a matched row. `miniframe.ops.join.x__ordered_pairs__mutmut_21`.
- The hash index excludes keys with null components. Looking up None yields the same empty tuple. `miniframe.ops.join.x_hash_join_pairs__mutmut_20`.
- Both comparator key tuples come from the same validated join key counts. `miniframe.ops.join.x__compare__mutmut_3`, `miniframe.ops.join.x__compare__mutmut_6`, `miniframe.ops.join.x__compare__mutmut_7`.
- The sort-merge oracle branches on the comparator's sign and zero. Each mutation keeps the sign. `miniframe.ops.join.x__compare__mutmut_18`, `miniframe.ops.join.x__compare__mutmut_22`, `miniframe.ops.join.x__compare__mutmut_29`, `miniframe.ops.join.x__compare__mutmut_34`.
- The sort-merge oracle first eliminates all rows with a null key component. `miniframe.ops.join.x__compare__mutmut_23`.
- Key counts are checked before constructing the two dtype lists. The lists have equal lengths. `miniframe.ops.join.x_join_layout__mutmut_44`, `miniframe.ops.join.x_join_layout__mutmut_47`, `miniframe.ops.join.x_join_layout__mutmut_48`.
- Each change replaces the first argument to typing.cast. Python returns the second argument unchanged. Generated code retains the same values and control flow. `miniframe.ops.join.x_gather__mutmut_3`, `miniframe.ops.join.x__materialize__mutmut_15`, `miniframe.ops.window.x_rolling__mutmut_31`, `miniframe.column.x__build_storage__mutmut_14`, `miniframe.column.x__build_storage__mutmut_23`, `miniframe.column.x__build_storage__mutmut_31`, `miniframe.column.x__build_storage__mutmut_51`, `miniframe.column.x__build_storage__mutmut_67`, `miniframe.kernels.arithmetic.x__values__mutmut_5`, `miniframe.kernels.arithmetic.x__binary__mutmut_88`, `miniframe.kernels.cast.x_cast_column__mutmut_49`, `miniframe.kernels.cast.x_cast_column__mutmut_55`, `miniframe.kernels.aggregate.xǁ_IntegerTotalǁupdate__mutmut_4`, `miniframe.kernels.aggregate.xǁ_IntegerTotalǁremove__mutmut_4`, `miniframe.kernels.aggregate.xǁ_FloatTotalǁupdate__mutmut_4`, `miniframe.kernels.aggregate.xǁ_Welfordǁextend__mutmut_2`, `miniframe.kernels.aggregate.xǁExtremeǁdominates__mutmut_4`, `miniframe.kernels.aggregate.xǁReductionSpecǁreduce__mutmut_7`, `miniframe.kernels.aggregate.x_aggregate_sum__mutmut_1`, `miniframe.kernels.aggregate.x_aggregate_mean__mutmut_1`, `miniframe.kernels.aggregate.x_aggregate_count__mutmut_1`, `miniframe.kernels.aggregate.x_aggregate_len__mutmut_1`, `miniframe.kernels.aggregate.x_aggregate_n_unique__mutmut_1`, `miniframe.kernels.aggregate.x_aggregate_var__mutmut_1`, `miniframe.kernels.aggregate.x_aggregate_std__mutmut_1`, `miniframe.eval.x__reduce_within_groups__mutmut_14`, `miniframe.eval.x__reduce_within_groups__mutmut_35`, `miniframe.expr.x_with_children__mutmut_23`.
- The layout validates the left and right key counts before pairing the key names. `miniframe.ops.join.x_join_columns__mutmut_30`, `miniframe.ops.join.x_join_columns__mutmut_33`, `miniframe.ops.join.x_join_columns__mutmut_34`.
- The only production caller yields one result for every partition group. There is no difference in zip behavior under that invariant. `miniframe.ops.groupby.xǁPartitionǁscatter__mutmut_6`, `miniframe.ops.groupby.xǁPartitionǁscatter__mutmut_9`, `miniframe.ops.groupby.xǁPartitionǁscatter__mutmut_10`.
- Rolling passes a freshly constructed Extreme with value None. Its finish method returns that value. `miniframe.ops.window.x__rolling_extreme__mutmut_4`.
- UTF-8 spelling is case insensitive in Python's codec lookup. `miniframe.io.mf_format.x__encode_text__mutmut_3`, `miniframe.io.mf_format.x__text__mutmut_6`, `miniframe.column.xǁ_StringStorageǁcheck_invariants__mutmut_49`, `miniframe.column.x__utf8_chunks__mutmut_8`, `miniframe.column.xǁColumnǁ_get_at__mutmut_9`, `miniframe.io.csv_io.x__decode_csv__mutmut_4`, `miniframe.io.csv_io.x__encode_record__mutmut_6`, `miniframe.io.csv_io.x__check_null_value__mutmut_13`.
- Signed and unsigned byte views expose identical raw bytes to write and CRC operations. No consumer interprets these views as numeric elements. `miniframe.io.mf_format.x__physical_buffers__mutmut_8`, `miniframe.io.mf_format.x__physical_buffers__mutmut_14`, `miniframe.io.mf_format.x__physical_buffers__mutmut_24`.
- The header parser supplies a fixed descriptor count per type and nullability, matching the size list that layout validation constructs. `miniframe.io.mf_format.x__validate_layout__mutmut_10`, `miniframe.io.mf_format.x__validate_layout__mutmut_13`, `miniframe.io.mf_format.x__validate_layout__mutmut_14`.
- An integer count exceeds n/4 exactly when it exceeds floor(n/4) for these bounded byte lengths. The binary fraction has no rounding ambiguity at the MF1 limits. `miniframe.io.mf_format.x__dictionary__mutmut_13`.
- The comparison is true only for the exact trailer ending at EOF. Either read detects every nonempty suffix. `miniframe.io.mf_format.x__decode_mf__mutmut_30`.
- The branch is reached for infinity. Multiplying or dividing by signed unit magnitude, or multiplying by signed two, preserves the infinite sign and magnitude. `miniframe.kernels.arithmetic.x__divide__mutmut_11`, `miniframe.kernels.arithmetic.x__divide__mutmut_20`.
- Arithmetic validates equal column lengths and broadcasts each scalar to that same length before zipping. `miniframe.kernels.arithmetic.x__binary__mutmut_55`, `miniframe.kernels.arithmetic.x__binary__mutmut_58`, `miniframe.kernels.arithmetic.x__binary__mutmut_67`.
- The regex mantissa group has no X, so the additional character in the strip set has no effect. `miniframe.kernels.cast.x_to_float__mutmut_24`.
- If the old and new denominators are equal, the extra rescaling multiplies by one. `miniframe.kernels.aggregate.xǁ_FloatTotalǁupdate__mutmut_12`.
- NaN and infinity counters are used for presence. Changing addition to subtraction flips the relevant counter's sign for both insertions and removals and preserves zero. `miniframe.kernels.aggregate.xǁ_FloatTotalǁupdate__mutmut_24`, `miniframe.kernels.aggregate.xǁ_FloatTotalǁupdate__mutmut_28`, `miniframe.kernels.aggregate.xǁ_FloatTotalǁupdate__mutmut_30`.
- Both alternative positive tests occur after rejecting finite values and NaN. Only positive or negative infinity reaches them. `miniframe.kernels.aggregate.xǁ_FloatTotalǁupdate__mutmut_25`, `miniframe.kernels.aggregate.xǁ_FloatTotalǁupdate__mutmut_26`.
- This branch handles overflow when converting the rational total. A numerator of zero or one cannot reach this branch. `miniframe.kernels.aggregate.xǁ_FloatTotalǁfinish__mutmut_15`, `miniframe.kernels.aggregate.xǁ_FloatTotalǁfinish__mutmut_16`.
- The Decimal constructor accepts these case variants as the same quiet NaN. `miniframe.kernels.aggregate.xǁ_Welfordǁextend__mutmut_17`, `miniframe.kernels.aggregate.xǁ_Welfordǁextend__mutmut_18`.
- Sign reversal leaves Welford's second central moment unchanged. Round-half-even is sign symmetric, and the variance or standard deviation has the same value. `miniframe.kernels.aggregate.xǁ_Welfordǁextend__mutmut_21`.
- This integer-sum fast path can include canonical zero placeholders for nulls or skip them. The sum is unchanged and the valid count comes from the bitmap. `miniframe.kernels.aggregate.x__valid_numeric_values__mutmut_2`, `miniframe.kernels.aggregate.x__valid_numeric_values__mutmut_3`.
- Scalar construction infers the same Boolean dtype from the exact bool result. `miniframe.eval.x__elementwise__mutmut_33`, `miniframe.eval.x__elementwise__mutmut_35`.
- Negation and Boolean not are row-local fixed-width operations. The scalar branch reads only index zero, whose typed value or error is unchanged. `miniframe.eval.x__elementwise__mutmut_48`, `miniframe.eval.x__elementwise__mutmut_57`.
- The private dictionary's only value is unpacked. The synthetic output name is discarded. `miniframe.eval.x_evaluate_expr__mutmut_105`, `miniframe.eval.x_evaluate_expr__mutmut_106`.
- Both optimizer callers build the replacement children by mapping the expression's own children, preserving arity. `miniframe.expr.x_with_children__mutmut_5`, `miniframe.expr.x_with_children__mutmut_8`, `miniframe.expr.x_with_children__mutmut_10`.
- The private tail flag is consumed only for truthiness. None and False both select the head. `miniframe.frame.xǁDataFrameǁhead__mutmut_3`.
- The CRLF state is only tested for truthiness. None and False clear it identically. `miniframe.io.csv_io.x__parse_records__mutmut_6`, `miniframe.io.csv_io.x__parse_records__mutmut_19`.
- After a comma, None and FIELD_START take the same parser branches. At EOF the completed field already makes record truthy, so both finish the last empty field. `miniframe.io.csv_io.x__parse_records__mutmut_37`.
- Each CSV record is checked to have the header width before pairing its fields with the width-sized column list. `miniframe.io.csv_io.x__collect_cells__mutmut_11`, `miniframe.io.csv_io.x__collect_cells__mutmut_14`, `miniframe.io.csv_io.x__collect_cells__mutmut_15`.
- The cell collector allocates exactly one list for each validated header name. `miniframe.io.csv_io.x__decode_csv__mutmut_26`, `miniframe.io.csv_io.x__decode_csv__mutmut_29`, `miniframe.io.csv_io.x__decode_csv__mutmut_36`.
- The display builds exactly one label per child, or two explicit labels for a binary node. `miniframe.lazy.explain.x_explain__mutmut_28`, `miniframe.lazy.explain.x_explain__mutmut_31`, `miniframe.lazy.explain.x_explain__mutmut_32`.
- Every admitted fold has literal operands and a scalar evaluation path. Fixed height one or two is irrelevant to that value. `miniframe.lazy.optimizer.x__fold_node__mutmut_11`.
- The folded tuple is created by mapping the input tuple and has the same length. `miniframe.lazy.optimizer.x__fold_operands__mutmut_13`, `miniframe.lazy.optimizer.x__fold_operands__mutmut_16`, `miniframe.lazy.optimizer.x__fold_operands__mutmut_17`.
- The ordered output map has one entry for each input item. Duplicate output names return early before zipping. `miniframe.lazy.optimizer.x__without_unused__mutmut_10`, `miniframe.lazy.optimizer.x__without_unused__mutmut_13`, `miniframe.lazy.optimizer.x__without_unused__mutmut_14`.
- For a Join, a derived output schema exists exactly when its key layout was validated. Both values are absent together or present together, so this connective has the same result. `miniframe.lazy.optimizer.xǁ_Optimizerǁ_join_sources__mutmut_5`.
- Each requirements branch supplies exactly one entry per child in children order. The first pass produces one input per pair for the second zip. `miniframe.lazy.optimizer.xǁ_Optimizerǁpush_projections__mutmut_13`, `miniframe.lazy.optimizer.xǁ_Optimizerǁpush_projections__mutmut_16`, `miniframe.lazy.optimizer.xǁ_Optimizerǁpush_projections__mutmut_18`, `miniframe.lazy.optimizer.xǁ_Optimizerǁpush_projections__mutmut_26`, `miniframe.lazy.optimizer.xǁ_Optimizerǁpush_projections__mutmut_29`, `miniframe.lazy.optimizer.xǁ_Optimizerǁpush_projections__mutmut_30`.
- All explicit source keys are unioned into the requirement set anyway. For every other valid source name, both lookups return the original name. `miniframe.lazy.optimizer.xǁ_Optimizerǁ_rename_requirements__mutmut_8`.
- A non-null validated join layout already implies both input schemas are known. `miniframe.lazy.optimizer.xǁ_Optimizerǁ_join_requirements__mutmut_6`.
- Falling off the match returns None just like the explicit fallback. `miniframe.lazy.schema.x_total_dtype__mutmut_9`, `miniframe.lazy.schema.x_result_dtype__mutmut_9`.
- When only one input schema is missing, the weakened guard calls join_layout, whose attempt to subscript None raises TypeError. That exception is caught and the helper still returns None. `miniframe.lazy.schema.xǁSchemasǁjoin_layout__mutmut_4`.
- Obtaining a non-null layout already required both cached input schemas, so weakening the redundant guard cannot expose a missing schema. `miniframe.lazy.schema.xǁSchemasǁ_join__mutmut_6`.

## Non-contractual change

- The range mask discards every extra bit. Reading the whole suffix can allocate more memory for a small slice. The documented slice contract gives bounds and results without a bound on this allocation. `miniframe.bitmap.xǁBitmapǁslice__mutmut_19`.
- At a power-of-two length the additional merge pass copies the already sorted run, including tie order. It adds one linear copy within the existing complexity bound. `miniframe.ops.sort.x_argsort__mutmut_68`.
- The generated name remains random, exclusive, in the destination directory, and subject to the same retry policy. Token length is private. `miniframe.io._atomic.x__create_temporary__mutmut_4`, `miniframe.io._atomic.x__create_temporary__mutmut_5`.
- If another actor has already removed the temporary, cleanup still preserves the primary exception and destination. Only the optional secondary error note differs. `miniframe.io._atomic.x_atomic_write__mutmut_42`, `miniframe.io._atomic.x_atomic_write__mutmut_43`.
- Reading to EOF and reading a trailer plus one byte accept the same exact trailer and reject extra bytes. The difference is work if data was appended beyond the declared end. `miniframe.io.mf_format.x__decode_mf__mutmut_28`.
- For valid owned storage the result is identical. The flag adds invariant checks on trusted construction paths. File decoding already passes verify=True for untrusted buffers. `miniframe.column.xǁColumnǁ_init_storage__mutmut_1`, `miniframe.column.xǁColumnǁfrom_storage__mutmut_1`.
- Fallthrough through take gives the same values, dtype, validity and storage ownership. It changes the implementation used to copy fixed-width scalars, with the same output-size order of work. `miniframe.eval.x_broadcast_scalar__mutmut_13`.
- Valid explain parameters are supported expressions, strings, integers, Booleans, or structured tuples of these. Differences occur only in generic display of malformed options, whose placeholder spelling or representation is unspecified. `miniframe.lazy.explain.x__format_item__mutmut_3`, `miniframe.lazy.explain.x__format_item__mutmut_5`.
- Python defers evaluation of the generic constraint. No production caller reads it. The change affects introspection of a private helper. `miniframe.lazy.optimizer.x__fold_operands__mutmut_1`.
- An unchanged name reconstructs an equivalent column reference instead of preserving object identity. Public results and the rendered tree agree. `miniframe.lazy.optimizer.x__rename_references__mutmut_2`.
- When every item is retained, a new tuple contains the same nodes in the same order. Input-tuple identity is internal. `miniframe.lazy.optimizer.x__without_unused__mutmut_22`.

## Unreachable under documented invariants

- The evaluator checks that each window result has exactly the group's height before scatter receives it. `miniframe.ops.groupby.xǁPartitionǁscatter__mutmut_12`, `miniframe.ops.groupby.xǁPartitionǁscatter__mutmut_13`, `miniframe.ops.groupby.xǁPartitionǁscatter__mutmut_14`.
- A partition evaluates the same window expression against groups with the same input schema. The window dtype depends on that schema and operation, so successful groups agree. `miniframe.ops.groupby.xǁPartitionǁscatter__mutmut_18`, `miniframe.ops.groupby.xǁPartitionǁscatter__mutmut_19`, `miniframe.ops.groupby.xǁPartitionǁscatter__mutmut_20`.
- The grouped window evaluator returns directly for an empty partition. Scatter has no other production caller. `miniframe.ops.groupby.xǁPartitionǁscatter__mutmut_25`, `miniframe.ops.groupby.xǁPartitionǁscatter__mutmut_26`, `miniframe.ops.groupby.xǁPartitionǁscatter__mutmut_27`.
- The label appears only on a short read of the four checksum bytes. The header bound and initial file size already reserve those bytes for a size-stable file. Concurrent truncation is outside that invariant, and the public error class remains CorruptedFileError. `miniframe.io.mf_format.x__read_header__mutmut_89`, `miniframe.io.mf_format.x__read_header__mutmut_93`, `miniframe.io.mf_format.x__read_header__mutmut_94`, `miniframe.io.mf_format.x__read_header__mutmut_95`.
- These messages require a negative accumulated squared deviation. The accumulator starts at zero, handles NaN explicitly, and ordered mean updates give nonnegative products. `miniframe.kernels.aggregate.xǁ_Welfordǁfinish__mutmut_6`, `miniframe.kernels.aggregate.xǁ_Welfordǁfinish__mutmut_7`, `miniframe.kernels.aggregate.xǁ_Welfordǁfinish__mutmut_8`.
- All supported window nodes return a column of exactly the evaluation height. The guard and messages protect against internal invariant violations, not a distinct public input. `miniframe.eval.x__window_within_groups__mutmut_19`, `miniframe.eval.x__window_within_groups__mutmut_22`, `miniframe.eval.x__window_within_groups__mutmut_23`, `miniframe.eval.x__window_within_groups__mutmut_24`.
- Leaves return during the identical-child check, known nonleaves match a rebuilding case, and unknown expressions fail earlier in child_expressions. `miniframe.expr.x_with_children__mutmut_14`, `miniframe.expr.x_with_children__mutmut_34`, `miniframe.expr.x_with_children__mutmut_35`, `miniframe.expr.x_with_children__mutmut_36`.
- Every parsed header has at least one field, even a blank header record. Empty input is handled separately and every other decode assigns height before reading it. `miniframe.io.csv_io.x__decode_csv__mutmut_22`, `miniframe.io.csv_io.x__decode_csv__mutmut_23`.
- Lazy construction validates expression trees and accepts only the node kinds traversed by format_expr. Publicly constructible valid expressions cannot reach its fallback. `miniframe.lazy.explain.x_format_expr__mutmut_16`, `miniframe.lazy.explain.x_format_expr__mutmut_46`, `miniframe.lazy.explain.x_format_expr__mutmut_47`, `miniframe.lazy.explain.x_format_expr__mutmut_48`.
- A successful fold of the selected literal-only binary, unary, fill or cast operation returns Scalar. A frame-derived result never enters this branch. `miniframe.lazy.optimizer.x__fold_node__mutmut_13`.
- Predicate movement starts with a known schema and follows only verified inputs. A projection with an unknown input schema or duplicate outputs has an unknown output and cannot be entered along that path. Public invalid-plan tests verify the surrounding error contract. `miniframe.lazy.optimizer.xǁ_Optimizerǁ_projection_sources__mutmut_4`.

## Focused detections

Each test passed against instrumented original code. Each listed mutant was activated individually from the saved generated tree in its own writable copy and the named pytest selection failed with exit 1. Tests used Python 3.14.10, the mutation Hypothesis profile and C’s instrumentation recursion limit of 4,000. The three String cases lower the existing offset limit in the test so the boundary can be exercised with short text. The two existing POSIX assertions were strengthened by setting and restoring umask 022 in-process. The frozen in-process assertions went green on all six affected atomic mutants when launched with umask 077. Under that same launch mask, the strengthened assertions killed all six. Subprocess-only creation tests were not associated with these mutmut functions by the baseline stats collector.

The table records every killed ID and its detector. There are 17 new pytest items and two strengthened items. The bare-name `with_columns` and rename-collision cases assert optimized versus unoptimized public outcomes. The remaining optimizer tests assert documented plan rules or the inferred dtype against independently expected eager results.

| Mutant ID | Pytest detector | Clean → mutant |
| --- | --- | --- |
| `miniframe.io._atomic.x__create_temporary__mutmut_9` | [`test_replacement_is_private_until_its_permissions_are_set`](../tests/test_mf_format.py) | pass → fail |
| `miniframe.io._atomic.x_atomic_write__mutmut_10` | [`test_new_file_matches_an_ordinary_file`](../tests/test_mf_format.py) | pass → fail |
| `miniframe.io._atomic.x_atomic_write__mutmut_11` | [`test_replacement_is_private_until_its_permissions_are_set`](../tests/test_mf_format.py) | pass → fail |
| `miniframe.io._atomic.x_atomic_write__mutmut_12` | [`test_new_file_matches_an_ordinary_file`](../tests/test_mf_format.py) | pass → fail |
| `miniframe.io._atomic.x_atomic_write__mutmut_13` | [`test_new_file_matches_an_ordinary_file`](../tests/test_mf_format.py) | pass → fail |
| `miniframe.io._atomic.x_atomic_write__mutmut_14` | [`test_replacement_is_private_until_its_permissions_are_set`](../tests/test_mf_format.py) | pass → fail |
| `miniframe.eval.x__binary__mutmut_48` | [`test_scalar_text_needs_only_one_cell_of_string_storage[compare]`](../tests/test_eval.py) | pass → fail |
| `miniframe.eval.x__elementwise__mutmut_14` | [`test_scalar_text_needs_only_one_cell_of_string_storage[cast]`](../tests/test_eval.py) | pass → fail |
| `miniframe.eval.x__elementwise__mutmut_22` | [`test_scalar_text_needs_only_one_cell_of_string_storage[fill]`](../tests/test_eval.py) | pass → fail |
| `miniframe.lazy.explain.x__format_node__mutmut_34` | [`test_schema_inferred_after_renaming_every_column`](../tests/test_lazy_optimizer.py) | pass → fail |
| `miniframe.lazy.optimizer.xǁ_Optimizerǁ_rewrite_filter__mutmut_17` | [`test_folds_scalar_subexpression_in_unpushable_predicate`](../tests/test_lazy_optimizer.py) | pass → fail |
| `miniframe.lazy.optimizer.xǁ_Optimizerǁ_rewrite_filter__mutmut_69` | [`test_rebuilt_safe_filter_allows_further_pushdown`](../tests/test_lazy_pushdown.py) | pass → fail |
| `miniframe.lazy.optimizer.xǁ_Optimizerǁ_rewrite_filter__mutmut_70` | [`test_rebuilt_safe_filter_allows_further_pushdown`](../tests/test_lazy_pushdown.py) | pass → fail |
| `miniframe.lazy.optimizer.xǁ_Optimizerǁ_requirements__mutmut_42` | [`test_projection_keeps_column_named_literal_beside_bare_with_columns_name`](../tests/test_lazy_pushdown.py) | pass → fail |
| `miniframe.lazy.optimizer.xǁ_Optimizerǁ_rename_requirements__mutmut_3` | [`test_projection_does_not_hide_a_rename_collision`](../tests/test_lazy_pushdown.py) | pass → fail |
| `miniframe.lazy.schema.x_result_dtype__mutmut_4` | [`test_inferred_dtype_matches_successful_projection[cast]`](../tests/test_lazy_optimizer.py) | pass → fail |
| `miniframe.lazy.schema.x_result_dtype__mutmut_5` | [`test_inferred_dtype_matches_successful_projection[add]`](../tests/test_lazy_optimizer.py) | pass → fail |
| `miniframe.lazy.schema.x_result_dtype__mutmut_8` | [`test_inferred_dtype_matches_successful_projection[partitioned-sum]`](../tests/test_lazy_optimizer.py) | pass → fail |
| `miniframe.lazy.schema.x_result_dtype__mutmut_11` | [`test_inferred_dtype_matches_successful_projection[negate]`](../tests/test_lazy_optimizer.py) | pass → fail |
| `miniframe.lazy.schema.x_result_dtype__mutmut_12` | [`test_inferred_dtype_matches_successful_projection[negate]`](../tests/test_lazy_optimizer.py) | pass → fail |
| `miniframe.lazy.schema.x_result_dtype__mutmut_17` | [`test_inferred_dtype_matches_successful_projection[add]`](../tests/test_lazy_optimizer.py) | pass → fail |
| `miniframe.lazy.schema.x_result_dtype__mutmut_18` | [`test_inferred_dtype_matches_successful_projection[add]`](../tests/test_lazy_optimizer.py) | pass → fail |
| `miniframe.lazy.schema.x_result_dtype__mutmut_19` | [`test_inferred_dtype_matches_successful_projection[subtract]`](../tests/test_lazy_optimizer.py) | pass → fail |
| `miniframe.lazy.schema.x_result_dtype__mutmut_20` | [`test_inferred_dtype_matches_successful_projection[subtract]`](../tests/test_lazy_optimizer.py) | pass → fail |
| `miniframe.lazy.schema.x_result_dtype__mutmut_21` | [`test_inferred_dtype_matches_successful_projection[mixed-multiply]`](../tests/test_lazy_optimizer.py) | pass → fail |
| `miniframe.lazy.schema.x_result_dtype__mutmut_22` | [`test_inferred_dtype_matches_successful_projection[mixed-multiply]`](../tests/test_lazy_optimizer.py) | pass → fail |
| `miniframe.lazy.schema.x_result_dtype__mutmut_23` | [`test_inferred_dtype_matches_successful_projection[divide]`](../tests/test_lazy_optimizer.py) | pass → fail |
| `miniframe.lazy.schema.x_result_dtype__mutmut_24` | [`test_inferred_dtype_matches_successful_projection[divide]`](../tests/test_lazy_optimizer.py) | pass → fail |
| `miniframe.lazy.schema.x_result_dtype__mutmut_35` | [`test_inferred_dtype_matches_successful_projection[mixed-multiply]`](../tests/test_lazy_optimizer.py) | pass → fail |
| `miniframe.lazy.schema.x_result_dtype__mutmut_36` | [`test_inferred_dtype_matches_successful_projection[add]`](../tests/test_lazy_optimizer.py) | pass → fail |
| `miniframe.lazy.schema.x_result_dtype__mutmut_37` | [`test_inferred_dtype_matches_successful_projection[mixed-multiply]`](../tests/test_lazy_optimizer.py) | pass → fail |
| `miniframe.lazy.schema.x_result_dtype__mutmut_38` | [`test_inferred_dtype_matches_successful_projection[mixed-multiply]`](../tests/test_lazy_optimizer.py) | pass → fail |
| `miniframe.lazy.schema.x_result_dtype__mutmut_39` | [`test_inferred_dtype_matches_successful_projection[divide]`](../tests/test_lazy_optimizer.py) | pass → fail |
| `miniframe.lazy.schema.x_result_dtype__mutmut_40` | [`test_inferred_dtype_matches_successful_projection[divide]`](../tests/test_lazy_optimizer.py) | pass → fail |
| `miniframe.lazy.schema.x_result_dtype__mutmut_41` | [`test_inferred_dtype_matches_successful_projection[divide]`](../tests/test_lazy_optimizer.py) | pass → fail |
| `miniframe.lazy.schema.x_result_dtype__mutmut_42` | [`test_inferred_dtype_matches_successful_projection[add]`](../tests/test_lazy_optimizer.py) | pass → fail |
| `miniframe.lazy.schema.x_result_dtype__mutmut_56` | [`test_inferred_dtype_matches_successful_projection[partitioned-sum]`](../tests/test_lazy_optimizer.py) | pass → fail |
| `miniframe.lazy.schema.xǁSchemasǁ_derive__mutmut_38` | [`test_schema_inferred_after_dropping_every_column`](../tests/test_lazy_optimizer.py) | pass → fail |
| `miniframe.lazy.schema.xǁSchemasǁ_derive__mutmut_49` | [`test_schema_inferred_after_renaming_every_column`](../tests/test_lazy_optimizer.py) | pass → fail |
| `miniframe.lazy.schema.xǁSchemasǁjoin_layout__mutmut_22` | [`test_projection_stays_above_join_with_unproven_key_dtypes`](../tests/test_lazy_pushdown.py) | pass → fail |

## Patch 21 matched survivors

Patch 21 source was `ccc3d25f09fe13711d856af6c9eb5eeffc3ade9a`. Its review classified 33 genuine, 114 equivalent, four non-contractual and 24 unreachable survivors. The focused Patch 21 rerun had already killed the 33 genuine cases after adding tests. Matching the saved changed lines and their function, including reviewed renames, confirms those 33 are killed in the new frozen export as well. The original IDs below all still match the same changed lines and have frozen exit 1. Two comparator changes have a duplicate same-body mutation in the new export, also killed.

| Historical genuine group | Shared ID prefix | Mutant numbers killed in the final frozen campaign |
| --- | --- | --- |
| Symlink replacement mode | `miniframe.io._atomic.x__replaced_mode__mutmut_` | 5 |
| Exhausted-name diagnostics | `miniframe.io._atomic.x__create_temporary__mutmut_` | 23, 25, 26, 28, 29, 31 |
| Header bound | `miniframe.io.mf_format.x__read_header__mutmut_` | 4 |
| Byte-aligned bitmap | `miniframe.io.mf_format.x__bitmap__mutmut_` | 2 |
| Dictionary bounds | `miniframe.io.mf_format.x__dictionary__mutmut_` | 14, 32 |
| Inclusive size and header trailer boundary | `miniframe.io.mf_format.x__decode_mf__mutmut_` | 2, 3, 17 |
| Sort-merge NaN oracle | `miniframe.ops.join.x__compare__mutmut_` | 15, 17, 21 |
| Bitmap invariant diagnostics | `miniframe.column.x__check_bitmap__mutmut_` | 2, 3, 4, 5 |
| Storage invariant diagnostics | `miniframe.column.xǁColumnǁ_init_storage__mutmut_` | 3, 4, 5, 6 |
| Int64 invariant diagnostics | `miniframe.column.xǁColumnǁint64_storage__mutmut_` | 2, 6, 7, 8 |
| Float64 invariant diagnostics | `miniframe.column.xǁColumnǁfloat64_storage__mutmut_` | 2, 6, 7, 8 |

132 final A+B survivors match historical survivors: 104 historically equivalent, four historically non-contractual, and 24 historically unreachable. The exact correspondences are below. In this review, two of the historical equivalents are filed under non-contractual extra work (the longer bitmap read and redundant sort merge). Five matches required a closer look: the bitmap byte bound was moved to packed_size, and the rolling, arithmetic and two cast mutants still change only typing.cast after identifier changes. All ten unmatched historical survivors were equivalent: eight changed the magnitude of the retired sort comparator result, one changed ASCII spelling in the retired custom dtype hash, and one added a redundant upper bitmap byte before packed_size replaced that expression.

The six remaining final A+B survivors are the atomic permission gaps above. They were killed in the Patch 21 raw inventory at the same IDs, and the implementation is byte-identical across the two commits. The controlled umask replay explains how the verdict can change without a production refactor. No genuinely new A+B survivor was attributable to a production refactor. The 79 C survivors are all newly measured: CSV reader/writer 14, explain 10, optimizer 26, schema 29, path and plan zero.

### Retained A+B IDs

`Same` means the historical and final IDs are identical. The pairing is based on changed lines and implementation context, since identical mutant numbers alone do not establish identity.

| Final mutant ID | Historical mutant ID |
| --- | --- |
| `miniframe.bitmap.xǁBitmapǁslice__mutmut_19` | Same |
| `miniframe.column.x__build_storage__mutmut_14` | `miniframe.column.xǁColumnǁ__init____mutmut_16` |
| `miniframe.column.x__build_storage__mutmut_23` | `miniframe.column.xǁColumnǁ__init____mutmut_25` |
| `miniframe.column.x__build_storage__mutmut_31` | `miniframe.column.xǁColumnǁ__init____mutmut_33` |
| `miniframe.column.x__build_storage__mutmut_51` | `miniframe.column.xǁColumnǁ__init____mutmut_53` |
| `miniframe.column.x__build_storage__mutmut_67` | `miniframe.column.xǁColumnǁ__init____mutmut_69` |
| `miniframe.column.x__utf8_chunks__mutmut_8` | Same |
| `miniframe.column.xǁColumnǁ_get_at__mutmut_9` | Same |
| `miniframe.column.xǁColumnǁ_init_storage__mutmut_1` | Same |
| `miniframe.column.xǁColumnǁfrom_storage__mutmut_1` | Same |
| `miniframe.column.xǁ_StringStorageǁcheck_invariants__mutmut_49` | Same |
| `miniframe.eval.x__binary__mutmut_48` | Same |
| `miniframe.eval.x__elementwise__mutmut_14` | Same |
| `miniframe.eval.x__elementwise__mutmut_22` | Same |
| `miniframe.eval.x__elementwise__mutmut_33` | Same |
| `miniframe.eval.x__elementwise__mutmut_35` | Same |
| `miniframe.eval.x__elementwise__mutmut_48` | Same |
| `miniframe.eval.x__elementwise__mutmut_57` | Same |
| `miniframe.eval.x__reduce_within_groups__mutmut_14` | Same |
| `miniframe.eval.x__reduce_within_groups__mutmut_35` | Same |
| `miniframe.eval.x__window_within_groups__mutmut_19` | Same |
| `miniframe.eval.x__window_within_groups__mutmut_22` | Same |
| `miniframe.eval.x__window_within_groups__mutmut_23` | Same |
| `miniframe.eval.x__window_within_groups__mutmut_24` | Same |
| `miniframe.eval.x_broadcast_scalar__mutmut_13` | Same |
| `miniframe.eval.x_evaluate_expr__mutmut_105` | Same |
| `miniframe.eval.x_evaluate_expr__mutmut_106` | Same |
| `miniframe.expr.x_with_children__mutmut_10` | Same |
| `miniframe.expr.x_with_children__mutmut_14` | Same |
| `miniframe.expr.x_with_children__mutmut_23` | Same |
| `miniframe.expr.x_with_children__mutmut_34` | Same |
| `miniframe.expr.x_with_children__mutmut_35` | Same |
| `miniframe.expr.x_with_children__mutmut_36` | Same |
| `miniframe.expr.x_with_children__mutmut_5` | Same |
| `miniframe.expr.x_with_children__mutmut_8` | Same |
| `miniframe.frame.xǁDataFrameǁhead__mutmut_3` | Same |
| `miniframe.io._atomic.x__create_temporary__mutmut_4` | Same |
| `miniframe.io._atomic.x__create_temporary__mutmut_5` | Same |
| `miniframe.io._atomic.x_atomic_write__mutmut_42` | Same |
| `miniframe.io._atomic.x_atomic_write__mutmut_43` | Same |
| `miniframe.io.mf_format.x__decode_mf__mutmut_28` | Same |
| `miniframe.io.mf_format.x__decode_mf__mutmut_30` | Same |
| `miniframe.io.mf_format.x__dictionary__mutmut_13` | Same |
| `miniframe.io.mf_format.x__encode_text__mutmut_3` | Same |
| `miniframe.io.mf_format.x__physical_buffers__mutmut_14` | Same |
| `miniframe.io.mf_format.x__physical_buffers__mutmut_24` | Same |
| `miniframe.io.mf_format.x__physical_buffers__mutmut_8` | Same |
| `miniframe.io.mf_format.x__read_header__mutmut_89` | Same |
| `miniframe.io.mf_format.x__read_header__mutmut_93` | Same |
| `miniframe.io.mf_format.x__read_header__mutmut_94` | Same |
| `miniframe.io.mf_format.x__read_header__mutmut_95` | Same |
| `miniframe.io.mf_format.x__text__mutmut_6` | Same |
| `miniframe.io.mf_format.x__validate_layout__mutmut_10` | Same |
| `miniframe.io.mf_format.x__validate_layout__mutmut_13` | Same |
| `miniframe.io.mf_format.x__validate_layout__mutmut_14` | Same |
| `miniframe.kernels.aggregate.x__valid_numeric_values__mutmut_2` | Same |
| `miniframe.kernels.aggregate.x__valid_numeric_values__mutmut_3` | Same |
| `miniframe.kernels.aggregate.x_aggregate_count__mutmut_1` | Same |
| `miniframe.kernels.aggregate.x_aggregate_len__mutmut_1` | Same |
| `miniframe.kernels.aggregate.x_aggregate_mean__mutmut_1` | Same |
| `miniframe.kernels.aggregate.x_aggregate_n_unique__mutmut_1` | Same |
| `miniframe.kernels.aggregate.x_aggregate_std__mutmut_1` | Same |
| `miniframe.kernels.aggregate.x_aggregate_sum__mutmut_1` | Same |
| `miniframe.kernels.aggregate.x_aggregate_var__mutmut_1` | Same |
| `miniframe.kernels.aggregate.xǁExtremeǁdominates__mutmut_4` | `miniframe.kernels.aggregate.xǁ_Extremeǁdominates__mutmut_4` |
| `miniframe.kernels.aggregate.xǁReductionSpecǁreduce__mutmut_7` | Same |
| `miniframe.kernels.aggregate.xǁ_FloatTotalǁfinish__mutmut_15` | Same |
| `miniframe.kernels.aggregate.xǁ_FloatTotalǁfinish__mutmut_16` | Same |
| `miniframe.kernels.aggregate.xǁ_FloatTotalǁupdate__mutmut_12` | Same |
| `miniframe.kernels.aggregate.xǁ_FloatTotalǁupdate__mutmut_24` | Same |
| `miniframe.kernels.aggregate.xǁ_FloatTotalǁupdate__mutmut_25` | Same |
| `miniframe.kernels.aggregate.xǁ_FloatTotalǁupdate__mutmut_26` | Same |
| `miniframe.kernels.aggregate.xǁ_FloatTotalǁupdate__mutmut_28` | Same |
| `miniframe.kernels.aggregate.xǁ_FloatTotalǁupdate__mutmut_30` | Same |
| `miniframe.kernels.aggregate.xǁ_FloatTotalǁupdate__mutmut_4` | Same |
| `miniframe.kernels.aggregate.xǁ_IntegerTotalǁremove__mutmut_4` | Same |
| `miniframe.kernels.aggregate.xǁ_IntegerTotalǁupdate__mutmut_4` | Same |
| `miniframe.kernels.aggregate.xǁ_Welfordǁextend__mutmut_17` | Same |
| `miniframe.kernels.aggregate.xǁ_Welfordǁextend__mutmut_18` | Same |
| `miniframe.kernels.aggregate.xǁ_Welfordǁextend__mutmut_2` | Same |
| `miniframe.kernels.aggregate.xǁ_Welfordǁextend__mutmut_21` | Same |
| `miniframe.kernels.aggregate.xǁ_Welfordǁfinish__mutmut_6` | Same |
| `miniframe.kernels.aggregate.xǁ_Welfordǁfinish__mutmut_7` | Same |
| `miniframe.kernels.aggregate.xǁ_Welfordǁfinish__mutmut_8` | Same |
| `miniframe.kernels.arithmetic.x__binary__mutmut_55` | Same |
| `miniframe.kernels.arithmetic.x__binary__mutmut_58` | Same |
| `miniframe.kernels.arithmetic.x__binary__mutmut_67` | Same |
| `miniframe.kernels.arithmetic.x__binary__mutmut_88` | Same |
| `miniframe.kernels.arithmetic.x__divide__mutmut_11` | Same |
| `miniframe.kernels.arithmetic.x__divide__mutmut_20` | Same |
| `miniframe.kernels.arithmetic.x__values__mutmut_5` | Same |
| `miniframe.kernels.cast.x_cast_column__mutmut_49` | Same |
| `miniframe.kernels.cast.x_cast_column__mutmut_55` | Same |
| `miniframe.kernels.cast.x_to_float__mutmut_24` | `miniframe.kernels.cast.x__to_float__mutmut_24` |
| `miniframe.kernels.compare.x__compare__mutmut_48` | Same |
| `miniframe.ops.groupby.xǁPartitionǁscatter__mutmut_10` | Same |
| `miniframe.ops.groupby.xǁPartitionǁscatter__mutmut_12` | Same |
| `miniframe.ops.groupby.xǁPartitionǁscatter__mutmut_13` | Same |
| `miniframe.ops.groupby.xǁPartitionǁscatter__mutmut_14` | Same |
| `miniframe.ops.groupby.xǁPartitionǁscatter__mutmut_18` | Same |
| `miniframe.ops.groupby.xǁPartitionǁscatter__mutmut_19` | Same |
| `miniframe.ops.groupby.xǁPartitionǁscatter__mutmut_20` | Same |
| `miniframe.ops.groupby.xǁPartitionǁscatter__mutmut_25` | Same |
| `miniframe.ops.groupby.xǁPartitionǁscatter__mutmut_26` | Same |
| `miniframe.ops.groupby.xǁPartitionǁscatter__mutmut_27` | Same |
| `miniframe.ops.groupby.xǁPartitionǁscatter__mutmut_6` | Same |
| `miniframe.ops.groupby.xǁPartitionǁscatter__mutmut_9` | Same |
| `miniframe.ops.join.x__compare__mutmut_18` | Same |
| `miniframe.ops.join.x__compare__mutmut_22` | Same |
| `miniframe.ops.join.x__compare__mutmut_23` | Same |
| `miniframe.ops.join.x__compare__mutmut_29` | Same |
| `miniframe.ops.join.x__compare__mutmut_3` | Same |
| `miniframe.ops.join.x__compare__mutmut_34` | Same |
| `miniframe.ops.join.x__compare__mutmut_6` | Same |
| `miniframe.ops.join.x__compare__mutmut_7` | Same |
| `miniframe.ops.join.x__materialize__mutmut_15` | Same |
| `miniframe.ops.join.x__ordered_pairs__mutmut_21` | Same |
| `miniframe.ops.join.x_gather__mutmut_3` | `miniframe.ops.join.x__gather__mutmut_3` |
| `miniframe.ops.join.x_hash_join_pairs__mutmut_20` | Same |
| `miniframe.ops.join.x_join_columns__mutmut_30` | Same |
| `miniframe.ops.join.x_join_columns__mutmut_33` | Same |
| `miniframe.ops.join.x_join_columns__mutmut_34` | Same |
| `miniframe.ops.join.x_join_layout__mutmut_44` | `miniframe.ops.join.x_join_layout__mutmut_52` |
| `miniframe.ops.join.x_join_layout__mutmut_47` | `miniframe.ops.join.x_join_layout__mutmut_55` |
| `miniframe.ops.join.x_join_layout__mutmut_48` | `miniframe.ops.join.x_join_layout__mutmut_56` |
| `miniframe.ops.sort.x_argsort__mutmut_54` | `miniframe.ops.sort.x_argsort__mutmut_48` |
| `miniframe.ops.sort.x_argsort__mutmut_58` | `miniframe.ops.sort.x_argsort__mutmut_52` |
| `miniframe.ops.sort.x_argsort__mutmut_59` | `miniframe.ops.sort.x_argsort__mutmut_53` |
| `miniframe.ops.sort.x_argsort__mutmut_65` | `miniframe.ops.sort.x_argsort__mutmut_59` |
| `miniframe.ops.sort.x_argsort__mutmut_68` | `miniframe.ops.sort.x_argsort__mutmut_62` |
| `miniframe.ops.window.x__rolling_extreme__mutmut_4` | Same |
| `miniframe.ops.window.x_rolling__mutmut_31` | Same |
