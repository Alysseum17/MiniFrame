# Mutation campaign runbook

This is the procedure the P11 release campaigns followed. The first ran all 6,843 mutants of the
26-module scope at `b1e6b655eefc172d3905d0a52a186a959b2499d6`; its results and triage are in the
[release mutation audit](release-mutation-audit.md). The final confirmation campaign (P11D) reused
the same scripts, inventory and partition against `e4c8fe36e7a36e5f296eecaaac8e47a3246abc34`; see
the [final mutation report](final-mutation-report.md). Any further campaign follows the same steps.
**Every mutation command below needs separate human authorization before it
runs.** That includes `mutmut run`, a smoke run on a few mutants, and the instrumented clean and
statistics phases that `mutmut run` performs first. Reading the installed mutmut source and running
ordinary pytest are not mutation commands.

## Canonical configuration

`[tool.mutmut]` in `pyproject.toml` is the only module list. It names 26 modules:

- the 25 modules of the instructor's campaign;
- `miniframe/expr_schema.py`, the expression metadata validator added after that campaign.

The package has 32 Python files. The 6 that are not mutated are 5 `__init__.py` files and
`errors.py`:

- **`miniframe/__init__.py`, `miniframe/io/__init__.py` and `miniframe/lazy/__init__.py`** only
  import and re-export names.
- **`miniframe/kernels/__init__.py` and `miniframe/ops/__init__.py`** hold only a docstring.
- **`miniframe/errors.py`** declares exception classes with no methods or logic.

None of them has a function body, so none offers behavior to mutate. Every module with a function
body is in scope, including the `Series` wrappers and the lazy frame builders, which the algorithmic
line count excludes. `tests/test_mutation_configuration.py` fails if a package module is added
without updating the list.

To print the list, run:

```sh
uv run --locked python -c "import tomllib; print(*tomllib.load(open('pyproject.toml', 'rb'))['tool']['mutmut']['only_mutate'], sep='\n')"
```

The other settings were checked against the installed mutmut 3.8.1 source:

| Setting | Value | Effect in mutmut 3.8.1 |
| --- | --- | --- |
| `source_paths` | `miniframe/` | Every file below it is copied to `mutants/`. Only paths that `fnmatch` matches against `only_mutate` are mutated. |
| `only_mutate` | 26 exact paths | Matched against paths such as `miniframe/ops/sort.py`. |
| `process_isolation` | `forkserver` | Mutants run in children forked from a server process. |
| `forkserver_warmup` | `none` | The server does not import or collect tests in advance. |
| `pytest_add_cli_args_test_selection` | `["tests/"]` | Whole test directory. `addopts` still ignores `tests/benchmarks`. |
| `also_copy` | `["docs"]` | The deviation-registry test reads `docs/design-doc.md`. mutmut also copies `tests/`, `pyproject.toml` and `uv.lock` by default. |
| `type_check_command` | unset | No static filtering. See below. |
| `mutate_only_covered_lines` | default `false` | Uncovered lines are mutated too. |

### Optional type-check filtering is deferred

mutmut 3.8.1 accepts `type_check_command`, a command list such as `["mypy", ..., "--output", "json"]`.
When it is set, `mutmut run` behaves as follows:

1. It runs the command once, inside `mutants/`, after generation.
2. It maps each reported error to the mutated function that contains it.
3. It records those mutants with exit code 37, "caught by type check".

Those mutants remain in the total, but they are not runtime kills.

The canonical campaign leaves the option unset, so its result stays comparable with the instructor's
runtime-only method. mypy remains a separate CI gate. A type-filtered run may happen later only as a
separately authorized diagnostic. Its exit-37 count must be reported apart from the killed count, and
the two runs' results must not be combined.

P08 reduced the number of `typing.cast` calls from 28 to 13. That number does not predict the
type-only survivors, and no cost or filtering figure has been measured.

### Recursion limit under instrumentation

Each instrumented call adds a trampoline frame. The instructor's statistics run failed with a
`RecursionError` in `test_deep_plans_are_optimized_without_extra_recursion`. Without instrumentation,
that test passes at a recursion limit of 803 and fails at 799.

mutmut sets `MUTANT_UNDER_TEST` before each pytest session it starts:

- `""` for the clean run;
- `"fail"` for the forced-failure check;
- `"stats"` for statistics;
- `"list_all_tests"`;
- a mutant name in each forked worker.

`tests/conftest.py` raises the limit to 4,000 whenever the variable is present, even when it is
empty. It never lowers a higher limit. Ordinary runs keep Python's default of 1,000, and importing
`miniframe` changes nothing.

These checks used ordinary processes with the variable set by hand. They do not reproduce the real
instrumentation frames, so the real statistics run remains a required preflight check.

### Interaction with the instruction counters

`tests/instruction_monitor.py` counts the instructions whose code file lies under the imported
`miniframe` package. Under mutmut, the relevant code behaves like this:

- **Trampoline dispatch** lives in `mutmut/mutation/trampoline.py`, outside the package, so it is
  not counted.
- **The original copies (`x_*__mutmut_orig`) and the mutants** are compiled from
  `mutants/miniframe/*.py`. They are counted when `miniframe` is imported from `mutants/`.
- **mutmut 3.8.1 does not use `sys.monitoring`**, so it competes for no tool ID.
- **`tests/test_complexity.py` patches module and class attributes** such as `join._hash_key`,
  `sort._precedes` and `_IntegerTotal.update`. Under mutmut these attributes are trampolines, and the
  original copies still find them by name, so the counters still intercept.
- **The growth checks compare counts between sizes.** A constant per-call overhead in counted code
  leaves a ratio unchanged only if the mix of calls stays the same as the input grows. If the mix
  changes with size, for example a fixed setup cost against a per-row loop, the measured ratio can
  shift. Trampoline dispatch itself is not counted, but this is one more reason the clean
  instrumented run must pass these tests first.

The open risk is environmental. If the tests imported a different `miniframe` from the code being
executed, the counts would be zero and the growth tests would fail. The clean instrumented run must
therefore pass the complexity and instruction tests before any mutant result is trusted. The
mutation profile has no Hypothesis deadline, and no test sets a finite deadline of its own.

## Preflight

Record every output.

1. **Source identity.** Record `git rev-parse HEAD`, the tree hashes from `git rev-parse HEAD:miniframe`
   and `git rev-parse HEAD:tests`, and the hash of `pyproject.toml`. `git status --short` must be empty.
2. **Versions.** Record the output of `uv --version` and `uv run --locked python -VV`.
   For the packages, record the output of:
   ```sh
   uv run --locked python -c "import importlib.metadata as m; print({p: m.version(p) for p in ('pytest', 'hypothesis', 'mypy', 'mutmut', 'coverage')})"
   ```
3. **Configuration.** Run `uv run --locked pytest -q tests/test_mutation_configuration.py`, and save
   the printed module list.
4. **Machine.** Record `nproc`, `free -h`, `df -h` for the campaign filesystem, `uname -sr`, and the
   process isolation in use: Linux fork through a forkserver.
5. **Ordinary clean runs.** Both of these must pass:
   ```sh
   env HYPOTHESIS_PROFILE=dev uv run --locked pytest -q
   env HYPOTHESIS_PROFILE=mutation uv run --locked pytest -q
   ```
6. **Authorization required: instrumented clean control and statistics.** `mutmut run` performs these
   phases before any mutant. A "Failed to run clean test" message, or any statistics error, stops the
   campaign. Record the clean-run test count and confirm that no `RecursionError` occurred.
7. **Authorization required: smoke run.** Run a handful of named mutants from two modules in the
   disposable copy described below. Check that the result rows and exit codes are recorded as expected.

## Running the campaign

- **Use a disposable copy.** Extract the reviewed commit outside the repository with
  `git archive <sha> | tar -x -C <dir>`, then run `uv sync --locked` there. Run with
  `HYPOTHESIS_PROFILE=mutation`. `mutants/` and the mutmut state stay in that copy, and the main
  working tree is never touched.
- **Keep results separate.** Store results under `~/.local/state/miniframe/mutation/<sha>/`, using the
  new commit SHA. Never write into the `276fd03afa3acf9b798d9e0be604035a2350ebc1` root.
- **Keep what a resume needs.** Keep `mutants/`, which holds the per-mutant result files. Also keep
  the exact command lines, worker counts, start and end times and logs. An interrupted run then
  resumes the same mutant IDs.
- **Partitions, if resources require them.**
  - Derive the groups from `only_mutate`: `miniframe/ops/sort.py` becomes the mutant pattern
    `miniframe.ops.sort.*`.
  - Record the exact groups. They must be disjoint and together cover all 26 modules.
  - Every partition uses the same commit, versions, profile and settings.
  - Merge results by mutant ID, so no mutant is counted twice.
  - Do not write a launcher with its own module list.

## Outcomes and scores

Keep the raw exit code of every mutant. mutmut 3.8.1 (`stats.py`) maps codes to labels as follows:

| Label | Exit codes |
| --- | --- |
| killed | 1, 3 |
| survived | 0 |
| no tests | 5, 33 |
| skipped | 34 |
| suspicious | 35 and any unlisted code |
| timeout | 36, ±24 and 152 (SIGXCPU), and 255 |
| caught by type check | 37 |
| segfault | −11, −9 |
| interrupted | 2 |
| not checked | no result |

Report exit 255 separately. It is a runner error, such as a mutant that breaks test collection, not
a time limit. Do not count a timeout or a runner error as a demonstrated semantic kill.

The scores use these definitions:

- **Strict score:** killed / total.
- **Inclusive score (instructor method):** (killed + timeout + runner error) / total.

Here, "timeout" means mutmut's timeout label without exit 255, and "runner error" means exit 255.
The total is every mutant generated for the 26 modules. Report unchecked, untested, skipped and
suspicious mutants by count and ID; never remove them from the total.

Neither earlier campaign gives the expected total: the code and the scope have both changed since.

## Survivor triage

Classify every survivor by evidence into one of these classes:

- a genuine test gap, with the test that now kills it;
- equivalent, with the argument;
- type-only;
- unreachable under documented invariants;
- a noncontractual change;
- a mutation tool limitation, with the existing test that detects the mutant once it is activated;
- unresolved.

**Import-time code.** mutmut 3.8.1 activates a mutant before its forked worker imports the package,
so a factory called at import time does run mutated. Its statistics, however, attribute every
trampoline hit made during collection to the first test that runs, so such a mutant is checked
against that single test only. In P11 this affected the 59 reduction-registry factory survivors in
`kernels/aggregate.py`.

## Diagnostic and targeted replays

These are bounded follow-ups. They never write into the frozen campaign root and never replace its
outcomes.

- **Isolation.** Copy the owning campaign's work directory elsewhere (a reflink copy is enough),
  delete its `.venv` and run `uv sync --locked --offline` in the copy, so the editable install
  points to the copy. Check that `miniframe.__file__` lies under the copy's `mutants/`.
- **Worker-equivalent replay.** Call `set_mutant_under_test(id)` and then
  `PytestRunner().run_tests` with `tests_for_mutant_names([id])` from the copy's statistics, as the
  forkserver worker does. An exception escaping pytest is what the worker records as exit 255.
- **Manual activation.** The same, with an explicit test list. Label the result as a manual
  targeted fault replay; it is never a mutmut verdict.
- **Targeted mutmut replay after new tests.** Put the strengthened tests into a fresh copy and run
  `mutmut run <explicit IDs>`. mutmut lists the tests, reports the new ones and collects statistics
  for them before it runs the named mutants. Check that the new tests are mapped to the mutated
  function in `mutants/mutmut-stats.json`.
- **Possible nontermination.** Run the smallest witness under `timeout` and `prlimit` (CPU and
  address space) in the copy; never change machine-wide limits.

## Historical scopes

The current result is the P11D confirmation campaign: `e4c8fe3`, 26 modules, 6,843 mutants,
4,557 tests, 5,793 killed, 218 survived, 13 timeouts (exit −24) and 819 runner errors (exit 255);
84.66% strict and 96.81% inclusive ([final mutation report](final-mutation-report.md)). The P11B
campaign at `b1e6b65` had the same production code and mutants with 4,540 tests: 5,787 killed, 226
survived, 11 timeouts and 819 runner errors; 84.57% strict and 96.70% inclusive. The results below
describe earlier code and scopes. None of them covers `expr_schema.py` or the P08 code.

| Campaign | Source | Modules | Mutants | Result |
| --- | --- | ---: | ---: | --- |
| Patch 21, campaign A | `ccc3d25` | 9 | 1,894 | 88.5% strict |
| Patch 21, campaign B | `ccc3d25` | 8 | 2,741 | 73.7% strict |
| Frozen student campaign A+B+C | `276fd03` | 23 | 5,905 | 4,940 killed, 217 survived, 748 timeouts (736 exit 255); 83.66% strict, 96.33% inclusive |
| Instructor | graded snapshot | 25 | 6,393 | 5,431 killed, 184 survived, 9 timeouts, 769 runner errors; 85.0% strict, 97.1% inclusive |

Details: [testing audit](testing-audit.md#final-frozen-mutation-campaign).
