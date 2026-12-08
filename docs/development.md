# Development

[Back to README](../README.md)

Mycelium Extra sits between a plan and its execution. A small change to command
recognition or a hook payload can change which runs are allowed, so development
starts with the behavior you intend to change and the checks that demonstrate
it. The shared gate should keep the same meaning in Claude Code, Codex, and OpenCode.

## Testing a change

Use `python3.12` for everything below (CI runs 3.12 and 3.14; on RHEL 8 the bare `python3` is 3.6, which the hooks reject). Run the affected skill's tests and the gate tests first:

```bash
python3 skills/<skill>/tests/test_<name>.py
python3 hooks/tests/test_gate.py
```

For the OpenCode adapter (`opencode/index.js`), run `python3 hooks/tests/test_opencode_gate.py` and
`node --test opencode/tests/gate.test.js` (CI uses Node 22; `package.json` has no `test` script). The
adapter spawns `hooks/py.sh`, so the Node tests need Python 3.12 or later on `PATH` or in
`MYCELIUM_EXTRA_PYTHON`, and their spawn cases skip without it.

Then run `python3 tests/test_end_to_end.py` on the fixture project (about two
minutes) and `python3 tests/test_fixture_data.py`. The 17 ablations in
`python3 tests/e2e/ablate.py` remove individual guards (verify, gate and launcher, including the consent guards) to check that the defect
cases actually depend on them; each ablation must turn its named test red, and a new guard gets one. See the [fixture design](archive/design/c1-fixture-project.md).

Two more files under `tests/` cover the edges of the checks. `tests/test_contract_compatibility.py`
runs a fixed corpus of small tables through Extra's data-contract checker and, when a Mycelium
checkout is available, through Mycelium's `skills/core/scripts/data_contract_check.py`; set
`MYCELIUM_UPSTREAM` to that checkout (the default is a local path, so on CI only the local half runs).
Each case must give the same pass, gap, or block outcome in both, and the test never writes into the
checkout. `tests/test_eval_score.py` tests the scorer and leakage rules of the evaluation scaffold in
`tests/eval/`, using synthetic adjudications only; it checks the scorer, not the product.
`hooks/tests/test_gate_diff.py` checks that the gate-comparison oracle rejects a missing, new, or
changed difference.

`docs/examples/track-changes-report.html` is generated too, from a synthetic analysis with no real data: run `python3 tests/e2e/make_track_changes_example.py` when the track-changes report changes shape.

`docs/example.md` is generated: with a real `scilintr` and an `Rscript` whose R has it, run
`MX_E2E_SCILINTR=<path> MX_E2E_RSCRIPT=<path> python3 tests/e2e/make_example.py` when an output format
changes (the gate it runs needs Python 3.12 or later: on RHEL 8, use `python3.12`). `python3 tests/test_example.py` checks that what it quotes still exists in the code.

`python3.12 tests/test_versions.py` checks that the four manifests (the Claude Code and Codex plugin manifests, the marketplace entry, and `opencode/package.json`), `CITATION.cff` and the newest `CHANGELOG.md` heading name the same version, and `python3.12 tests/check_links.py $(git ls-files '*.md')` that every relative link and anchor resolves.

CI (`.github/workflows/ci.yml`) runs on every push to `main`, every pull request, and manual dispatch. It has three jobs.

**`tests`** runs in two official, non-slim Python images (the slim images have no `git`, so the git tests would skip instead of fail), with `fail-fast` off:

| Image | `LC_ALL` |
|---|---|
| `python:3.12-bookworm` | `C` (the oldest supported; as on a bare HPC shell; PEP 538 switches Python to UTF-8 there, as it does for users) |
| `python:3.14-bookworm` | `C.UTF-8` |

Each leg first installs `h5py` and sets `MX_REQUIRE_H5PY=1`, so the 21 `.h5ad` tests in `skills/data-contract-check/tests/test_data_contract_check.py` run and a missing h5py fails the file instead of skipping them. Then it runs, in order: every `hooks/tests/test_*.py`, `skills/*/tests/test_*.py`, and `tests/test_*.py` file with `python3` (a failure is reported and the loop goes on, then the step fails); the `.h5ad` test classes again with `-v`, so the log lists each test and an h5py skip fails the step (the one anndata round-trip test still skips there, as expected); `python3 tests/e2e/ablate.py`; `python3 tests/adversarial_audit.py` (every locked contract; the run prints the count); and `tests/check_links.py` over the tracked Markdown files. Files outside those patterns, such as `tests/integration_workflows.py`, are not run by CI. The tests that need the gitignored convention pack under `plans/` or a Mycelium checkout (`MYCELIUM_UPSTREAM`) cannot run on CI or in a fresh clone; their skip reason starts with `local-only:`, and `tests/test_ci_pins.py` keeps it so. The Sphinx build is a separate workflow, `docs.yml`.

**`gate-diff`** runs on pull requests and on demand (`gh workflow run CI`, or the Actions button), in `python:3.14-bookworm` with full history. It compares the working tree's gate against the **fixed** base `267d9e244d1f50abef2d024c9632c50df1911823` (the 0.10.2 release), not the pull request's base commit. The pin must name the same commit as `hooks/tests/gate_diff_expected.json`; `tests/test_ci_pins.py` fails if the two drift apart:

```bash
python3 hooks/tests/gate_diff.py --base 267d9e244d1f50abef2d024c9632c50df1911823 --expect hooks/tests/gate_diff_expected.json
python3 hooks/tests/gate_diff.py --self-check
```

The first command fails unless every difference from that base matches `hooks/tests/gate_diff_expected.json` exactly (the old and new exit status, output, and state for each case), the base, fuzz count, seed, and case count match, and no case differs that is not listed. The second compares the current source with itself and requires no differences. Because the base is fixed, the listed differences are expected on every pull request, and any other change in a decision turns the check red until the oracle is updated and reviewed.

`gate_diff.py` starts both gates through a small launcher that lifts the gate's 3 s git timeout and its 5 to 8 s hashing budget to 60 s for the comparison only (the gate itself keeps 3 s, and `hooks/tests/test_gate_diff.py` checks both). Without it a stalled `git` on a loaded host recorded `dirty: null` on both sides and failed the run with no change in the code. A failing case prints its whole difference as a unified diff.

The comparison skips `denies.jsonl` (the deny log records no decision), so a new line there is never a difference.

**`opencode-plugin`** runs `node --test opencode/tests/gate.test.js` and the two track-changes viewer tests with `MX_REQUIRE_NODE=1` on Node 22 (`actions/setup-node`). The runner's `python3` is recorded in `MYCELIUM_EXTRA_PYTHON` by the test, so the gate runs even where the default `python3` is too old.

Before changing `hooks/gate.py`, also run `python3 hooks/tests/gate_diff.py`: with no options it compares the committed gate (`HEAD`) with the working tree and must report every case identical, except the decisions you meant to change. To reproduce the CI result locally, run the two commands above.

### Real end-to-end smoke test

`python3.12 tests/e2e_real.py` scaffolds an analysis in a temporary git repository, runs it with real Snakemake, Rscript, Python and Quarto, and reads the results back. The fake-tool tests cannot catch a scaffold whose stubs or rules do not run, which is how two 0.25 bugs got through. It takes about 3 to 10 minutes on a quiet machine and longer on a busy one.

It is opt-in. The name does not start with `test_`, so no CI loop picks it up, and CI images have no R, Snakemake or Quarto. A missing tool fails the run with a message and is never skipped. Tools come from `MX_RSCRIPT`, `MX_SNAKEMAKE`, `MX_QUARTO` and `MX_PYTHON`; each falls back to `Rscript`, `snakemake`, `quarto` or `python3` on `PATH`, and no machine path is built in. Pass an absolute `quarto`, because the shim in the R4_51 env is broken. Set `MX_E2E_KEEP=1` to keep the temporary folder. The tiny working scripts are in `tests/fixtures/smoke/`.

Each stage prints its name. The run checks that:

- step folders and `outputs/<stem>/<stem>.html` exist, with no `run_*` folder and no `RUN.txt`;
- an edit adds a second `logs/CHANGES.md` entry that names only the edited script;
- `-n` and `-pn` log nothing, `-Rstep01_scan` logs, and a failing step keeps the code hashes;
- a plain rerun with a step still failing exits non-zero and logs `failed` (the stage `plain-rerun-fails`);
- `where` reads not run, current, stale and failed correctly;
- `verify runs` and `analysis_report` run on the result.

The `new-analysis --migrate` tests (`skills/new-analysis/tests/test_migrate.py`) use the trimmed run-folder analysis in `tests/fixtures/migrate/`. They copy it to a temporary folder first, and the real `04-timepoint-hto` is never touched. Where Snakemake is on PATH, they also dry-run `Snakefile.new` with `-n`.

### Gate classifier benchmark

`tests/bench/` scores the gate's command classifier (`gate.analyse_command`) against labelled commands: a false pass is a covered run it misses, a false deny is a benign command it gates. [`tests/bench/card.md`](../tests/bench/card.md) is the authority: metric, splits, protected files, guardrails and the baseline. Score the dev corpora with:

```bash
python3.12 tests/bench/score_gate.py tests/bench/gate_corpus/seeds.jsonl tests/bench/gate_corpus/mined.jsonl
```

The mined anchors must stay at 0 and 0. The held-out set lies outside the tree and is scored only with `--sealed`, at the end of a round; every sealed look is logged in `tests/bench/results/heldout_looks.log`. A classifier change adds a seed case first and records its dev and held-out counts in [roadmap 19](archive/roadmap/19-benchmark-refinement.md). `tests/bench/plot_gate_baseline.R <dir>` draws the per-family figure for a results folder. Hook faults that are not classification (time limits, lock races, pin precision) are tested by fault injection in `hooks/tests/test_gate_faults.py`.

### Parallel test runner

`python3.12 tests/run_suite.py` runs the CI test files as parallel shards and prints one line per shard with its seconds. Each hook call starts a Python that recompiles `gate.py` or `verify.py`, so the 30-minute files are slow because of process spawns. On four cores the gain comes from running files and shards side by side, not from threads.

- It finds the files with CI's globs, runs the longest shards first (from `tests/.suite_timings.json`, ignored by git) and uses `-j` workers (default `min(4, cpus)`).
- `hooks/tests/test_gate.py` and `skills/verify/tests/test_verify.py` split into one shard per `TestCase` class.
- Stages: `unit` (the test files), `ablate`, `audit`, `links`, `gate-diff` and `all`. `--only PATTERN` keeps shards whose name contains or globs the pattern; `--list` prints the shards.
- Failed shards print the tail of their output. The exit code is 0 when all shards pass and 1 otherwise.
- It restarts itself under a newer Python when run with one older than 3.12.

CI still runs its own loop. Switch it to the runner only after one full green comparison.

### Oracle and mutation tests

A check that has never failed is untested. These rules keep the evidence for a checker (gate, verify, data-contract-check, manuscript-audit, a validation recipe) honest. They are adapted from the `grader-mutation-evidence` skill.

- **A red case and its control.** Show a check works with a mutated fixture it rejects and the unmutated one it accepts. Mark the control `# control for ...` (`tests/test_recipes.py::test_a_mutated_copy_fails_and_the_original_passes_recipe_8`, `tests/test_end_to_end.py::test_the_unmutated_baseline_passes_every_declared_check`). A new guard also gets an ablation in `tests/e2e/ablate.py` (`test_removing_the_guard_lets_the_red_fixture_pass`).
- **Never relax the assertion to fit the artifact.** When a test fails on code you believe is right, decide which side states the intent, the test or the fixture, and change that side. A defective fixture is the plainest form of the bug; a compliant one may be as indirect as real code.
- **Assert the specific finding.** A verdict alone can pass for the wrong reason. Assert the finding that should fire, and that the one that should not fire is absent (`tests/test_end_to_end.py::test_a_declared_check_that_is_not_run_is_a_gap_not_a_pass`).
- **The checker does not move during the test.** If the change edits the checker and its test together, the detection may come from the edit. Pin what the check runs by hash (`tests/test_manuscript_native_grader.py::test_an_edited_contract_in_the_bundle_fails_the_project_check`, `tests/test_ci_pins.py::test_gate_diff_base_matches_the_committed_oracle`).
- **A check that cannot see its input reports a gap.** It never reports clean ([Gaps and passes](concepts/gaps-and-passes.md)). A subprocess test asserts the child's exit code and puts its stderr in the failure message (`Base.hook` in `skills/track-changes/tests/test_track_changes.py`), because an empty result reads the same as a crash.
- **Report counts as before and after.** Give a suite result as `310 -> 332, +22`, not the new total alone, and show the new case failing before the fix.

### Changing the gate's behaviour on purpose

An intended gate behaviour change needs a named regression test that fails before the change and passes after it, and a reviewed, case-specific rationale for each oracle entry it changes. Never regenerate `gate_diff_expected.json` blindly to turn a red comparison green: the file is the record of which decisions changed and why, and the comparison matches observed output only. It does not read the `rationale` text, so reviewing that each entry still describes its own case is a human step.

The oracle procedure:

1. In a worktree, make the change and run `python3.12 hooks/tests/gate_diff.py --base 267d9e244d1f50abef2d024c9632c50df1911823 --expect hooks/tests/gate_diff_expected.json`. It lists every case whose decision differs from the pinned base and is not in the oracle.
2. Read each listed difference (old and new exit status, output and state). Show the human a plain before and after of the changed output, and have them approve it.
3. Write the observed differences for review with `--write-expect <file>`, check that each entry's `rationale` describes its own case, then replace `hooks/tests/gate_diff_expected.json`.
4. Re-run the `--expect` command and `python3.12 hooks/tests/gate_diff.py --self-check`; both must pass. Commit the oracle on its own, named for the reviewed change.

The base stays the 0.10.2 release; `python3.12 tests/test_ci_pins.py` fails if `ci.yml` and the oracle name different commits.

#### Oracle regeneration, 2026-11-12

The `gate-diff` job runs only on pull requests, so the oracle went stale unnoticed: 95 of 173 cases were identical and 15 listed differences had changed. All 15 changed in one way. Each now also leaves an empty `.mycelium-extra/locks/pending-<session>.lock` in its state, and nothing else differs. Exit status and output are the same as in the old oracle.

| Difference | Cause commit | Why intended |
|---|---|---|
| fuzz #12, #20, #24, #30, #35, #51, #59 (`pending-s1.lock`), fuzz #84, #106 (`pending-s2.lock`) | `87d6392` | The Stop hook now writes `pending/<session>.json` under `state_lock`, which creates the lock file. |
| stop big plan, stop plan with inputs, stop plan without table, stop procedure card, stop procedure card with a later plan that changes a choice, stop procedure card with a later plan that only adds a step | `87d6392` | Same: these are the Stop cases that write a pending plan. |

The plan card's `Coverage` line and the `approve` wording were not behind these changes. Those decisions are already in the oracle. The oracle was rewritten with `--write-expect`, and the JSON diff is 60 added lines, 15 lock-file entries and no removals.

#### Oracle check for 0.28.0, 2026-11-13

The 0.28.0 gate edits are the post-run notice (M1) and the `planning_line` write at approval (M3). `gate_diff.py --base 267d9e24... --expect hooks/tests/gate_diff_expected.json` on python3.11 reports 95 of 173 identical and 78 listed differences, each matching the oracle exactly. No case is new, missing or changed, so the oracle file is unchanged. No fixed or fuzz case runs `bash run.sh`, `snakemake` or `sbatch` with the notice on, and none sets `.living/` with an analysis doc, so neither edit shows. The regression tests are `hooks/tests/test_gate_mycelium.py` and `test_runs_mycelium_misses_get_a_post_action_reminder` in `hooks/tests/test_gate.py`.

#### Oracle regeneration for 0.36.3, 2026-11-24

The B8 fixes made 45 of the 78 listed differences change, all in one way. File pins and receipt lockfile records now hold an `mtime_ns` key (fixed at `1700000000000000000` in the harness), and nothing else differs. Against 0.36.2 (`gate_diff.py --base afda6d3`), 128 of 173 cases are identical and the other 45 differ in state only; no exit status or output changed. The oracle was rewritten with `--write-expect`. Its JSON matches the old one in every case once `mtime_ns` is removed, and the same 78 cases are listed. The regression tests are in `hooks/tests/test_gate_faults.py`. This before and after was shown to the user in the 0.36.3 report before the push.

#### Oracle regeneration for the RS-09 first-use messages, 2026-11-30

RS-01 and RS-03 changed no decision in the 173 cases (`gate_diff.py` against `HEAD`: 173 of 173 identical, each time). RS-09 changed the text of 14 of the 78 listed differences and nothing else; the same 78 cases are listed, none is new or missing, and no exit status or decision changed. Against `HEAD` before RS-09, 159 of 173 were identical and these 14 differed:

| Difference | Why intended |
|---|---|
| tool approval from another session | The deny adds a line naming approvals given in another session (UD-09: approvals stay session-bound) |
| stop procedure card, the same with a later plan that changes a choice, fuzz #24 | The card's lint note keeps its action ("`scilintr` not found. See init --tools.") instead of a cut at 90 characters, and a note shared by several steps prints once ("steps 1, 2: ..."); the pending plan's stored card text changes with it (state) |
| stop procedure card with a later plan that only adds a step | The same lint note, in the stored card (state only) |
| post event exit code, fuzz #50 | The post notice says `failed (exit N)` for a run with a non-zero exit status |
| fuzz #4, #15, #16, #76, #79, #95, #98 | A deny line names a target once: `analysis/x.py,w`, not `analysis/x.py,w analysis/x.py,w` |

The oracle was rewritten with `--write-expect` and reviewed with a script that prints the changed lines of each case; every other case is byte-identical. The regression tests are `test_rs09_*` in `hooks/tests/test_gate_scan_fixes.py`.
#### Oracle change for the round-3 gate fixes, 2026-11-18

One entry changed: `fuzz #5` (`cd analysis ls --wrap=python analysis/x.py | papermill`). The old gate named `papermill analysis/analysis/x.py` in its deny, because it carried the `cd` of the first pipe stage into the second. A `cd` in one stage of a pipe now stays in that stage, so the deny names `papermill analysis/x.py`. Exit status, decision and state are unchanged; only the path in the deny text moved. Cause: `d578d31` (a `cd` in a pipe stage or subshell stays local). Run against `7b75871` the case is identical to 0.36.1; at `d578d31` it differs. The run's before and after are the gate at 0.36.1 and the gate with the round-3 fixes. The other 77 entries are byte-identical to the oracle.

#### Oracle regeneration for the schema_version marker (RC-23), 2026-12-01

RC-23 changed 24 of the 78 listed differences, all in one way. The gate's frozen records in new state gain one key, `"schema_version": 1`: pending plan entries, launch records and repin lines. No exit status, output or decision changed, and no case is new or missing. Against the pinned base, 95 of 173 cases stay identical and the 78 listed differences match the oracle exactly; `--self-check` passes. Cause: `9ab979e` (integer schema_version 1 on the gate's frozen records). The oracle commit is `5e1925c`.

The UD-10 dry-run allow (`2978df8`, narrowed in `91e7f29`) changed no case, because no fixed or fuzz case holds a `snakemake -n` or `run.sh -n` token. Its regression tests are in `hooks/tests/test_gate_dry_run.py`; the marker's are in `hooks/tests/test_gate_schema_version.py`.

#### Oracle check for the Mycelium plugin-root pointer, 2026-12-01

`mycelium_pointer` in `hooks/gate.py` resolves `$(cat .mycelium/plugin-root)/...` before the expansion check. `gate_diff.py` against the pinned base gives 95 of 173 identical and 78 listed differences, the same as before the change, and 173 of 173 against `HEAD`: no fixed or fuzz case holds the pointer form, so the oracle is unchanged. The regression test is `test_mycelium_plugin_root_pointer_is_read_like_a_plugin_variable` in `hooks/tests/test_gate.py`.

## Gate module map

`hooks/gate.py` is the entry point and holds the decisions. Two stdlib-only modules beside it hold code that has no decision in it. `gate.py` imports every public name from both, so `gate.tokenize` and the rest still work for tests and other modules.

- `hooks/shellwords.py`: the shell tokenizer (`tokenize`, `segments`, `scoped_segments`), folder moves (`move_folder`, `cd_target`, `UnknownFolder`), the word tables (`RUNNERS`, `SHELLS`, `WRAPPERS`, `WRAPPER_OPTIONS`, `MYCELIUM_SEES`) and the helpers that turn a word into a repository path (`repo_relative`, `gated_rel`, `paths_in_text`). `classify` stays in `gate.py`.
- `hooks/exitrule.py`: whether a Bash call succeeded (`exit_status`, `is_background`), for the gate receipts and the task tracker; imported on first use.
- `hooks/plantable.py`: the plan table's grant cells (`plan_table`), the paths and commands they name (`plan_paths_in`, `path_in_plan`, `plan_grants`), the rows (`plan_rows`, `table_cells`) and `covered_scripts`.

Keep both modules free of imports that cost time: `gate_run.py` loads `gate` on every hook call, and `hooks/tests/test_hook_limits.py` holds the latency. Their tests are `hooks/tests/test_shellwords.py` and `hooks/tests/test_plantable.py`.

## Skill descriptions and invocation

A skill's `description:` loads into the agent's context on every turn in every host, so it is a pointer, not a summary. Keep it to one line (OpenCode reads it with a one-line regex) and at most about 60 words: a first sentence that says what the skill does and when it fires, within 150 characters (OpenCode shows only that sentence, cut at 150), then one sentence for the boundary. The body carries everything else.

A skill only a human types is user-invoked in both hosts, and the two flags stay in sync: `disable-model-invocation: true` in the frontmatter (Claude Code) and `policy.allow_implicit_invocation: false` in `agents/openai.yaml` (Codex). Its description is then human-facing: a one-line summary. OpenCode ignores the flag; its `/mycelium-extra:<skill>` commands are typed by the user anyway. The list is `USER_INVOKED` in `tests/test_skill_frontmatter.py`. A skill another skill tells the model to run (grill runs `track-changes`) stays model-invoked. `tests/test_skill_frontmatter.py` checks all of this.

## Release steps

1. Work in a worktree and land on `main`; do not edit `hooks/` in a tree that live sessions run from.
2. Run the whole CI set with `python3.12`: every `hooks/tests/test_*.py`, `skills/*/tests/test_*.py` and `tests/test_*.py`, `python3.12 tests/e2e/ablate.py`, `python3.12 tests/adversarial_audit.py --output /tmp/audit.json`, `python3.12 tests/check_links.py $(git ls-files '*.md')`, `node --test opencode/tests/gate.test.js`, and the Sphinx build in [Documentation website](#documentation-website). With a gate change, add the `gate_diff` commands above. `tests/run_suite.py` sets `MYCELIUM_EXTRA_TEST_HOOK_SCALE=3`, which triples the hooks' watchdog limits in tests only, so a loaded machine does not fail `LauncherTest` or ablation A-10; a host session never sets it.
3. One feature, two commits: the change, then the version bump. Bump `version` in the four manifests and `CITATION.cff` together and add the `CHANGELOG.md` entry in the same commit; `python3.12 tests/test_versions.py` checks they agree.
4. Run `python3.12 tests/run_suite.py release --verdict release-verdict.json --tag vX.Y.Z` on the commit to tag. It runs every stage, checks versions and the tag, and writes the verdict file; quote it in the release notes.
5. Push and tag only on request. The installed plugin follows `origin/main`, so a push is a release.
6. 1.0.0 is tagged from branch `release/1.0` (at `v1.0.0-rc.1`), where `hooks/`, `skills/` and `opencode/` must match the study tag. `main` heads to 1.1.0.

## Python compatibility and versions

The plugin needs Python 3.12 or later. Hooks go through `hooks/py.sh`, which delegates to `mxpy`. Skill commands run through `hooks/mxpy`, which uses `MYCELIUM_EXTRA_PYTHON` if set, else `python3` when it is 3.12 or later (hooks skip this probe), else the newest `python3.N` on `PATH`; on RHEL 8, bare `python3` is 3.6. `hooks/gate_run.py` up to its version check stays parseable by Python 3.6, so an old interpreter is not a SyntaxError: a hook registration from before 0.9.76 (`python3 gate_run.py`, which a directory marketplace keeps until the plugin is updated) first hands the event to `py.sh --hook` once (guarded by `MYCELIUM_EXTRA_REEXEC`), and only if that also lands on an old Python is it reported through `on_error`; `hooks/tests/test_py_launcher.py` runs it under `/usr/bin/python3.6` when that exists.

Bump `version` in `.claude-plugin/plugin.json`, `.codex-plugin/plugin.json`, `.claude-plugin/marketplace.json`, and `opencode/package.json` together with `CITATION.cff`, so `claude plugin update` picks up the change and every host reports the same version. The same commit adds a [CHANGELOG.md](../CHANGELOG.md) entry for the new version.

## Cross-host checks

Passing a Python test does not show that a host loaded the plugin or dispatched
its hooks. Check both layers: the shared behavior in the test suite, and the
installed plugin in a real host session.

`python3 hooks/tests/test_codex_gate.py` checks the Codex entrypoint's approval
flow, receipts, missing exit status, and state protection for patches and moves.
`hooks/hooks.json` is Claude's configuration; the Codex manifest points to
`hooks/codex.json`. Keep host decoding at the launcher boundary and reuse the
shared gate. Codex may send the shell tool as `Bash`, `exec_command`, `shell_command` or `shell`; the launcher remaps each to `Bash` and reads `tool_input.cmd` or `.command`.
Do not assume a Codex post event means exit 0.

Validate Claude's marketplace and plugin separately:

```bash
claude plugin validate .
claude plugin validate .claude-plugin/plugin.json
```

For Codex, install the checkout in a disposable `CODEX_HOME`, check the cached
files against the source, and test discovery. Real host tests need trusted,
enabled hooks; invoking the Python launcher alone does not prove dispatch.

OpenCode V2 loads the adapter from `opencode/` as a plugin directory; on 2.0.32
a `plugins` entry naming a `.js` file draws a `configured plugin path must be a
directory` warning, so ship and test the directory form. `node --test
opencode/tests/gate.test.js` checks payload mapping, handler wiring, the event
envelope (`data.sessionID`, `data.text`), location filtering, the
`/mycelium-extra:<skill>` commands, and the spawn contract against the real
`gate_run.py`; `hooks/tests/test_opencode_gate.py`
checks the launcher's mapping, approvals, receipts, and state protection; CI
runs the first as the `opencode-plugin` job. The 2.0.32 server event stream is
service-wide — a plugin instance receives every location's session events — so
the adapter filters to its own location, and a test covers that. A passing
suite does not show the plugin loaded or dispatched: install it in a disposable
location, confirm it appears in the host's plugin list, and run the denied-run
→ card → approval → receipt journey before claiming OpenCode support.

### Validated on 2026-10-06

Version 0.9.43 was checked with Claude Code 2.1.291 and Codex CLI 0.160.0.
Both live hosts denied an unapproved fixture run, registered a plan through
Stop, accepted its hash through UserPromptSubmit in the same session, allowed
the approved run, and wrote a receipt. Claude's receipt recorded exit 0;
Codex's recorded `unknown`, matching its missing hook exit metadata. A failed
Codex run also left an `unknown` receipt rather than a success claim.

Codex discovered nine skills and four hooks without hook configuration errors;
62 installed hook and skill files matched the source. All 14 test files passed
on Python 3.6.8; the Python 3.12.14 suite and corrected heading checks passed
as well. Optional-tool cases retained their skips. Gate comparison was 160/160
identical and all three ablations caught their missing guards. The Sphinx build
had no warnings; Markdown links and generated HTML paths had no broken targets.
These checks validate the local candidate, not a published installation or a
GitHub Pages deployment.

### Validated on 2026-10-17 (OpenCode V2 2.0.32)

The OpenCode adapter was qualified with OpenCode 2.0.32 and
`opencode-go/deepseek-v4-pro` in a disposable repository. The plugin loaded from
a `plugins` entry naming the `opencode/` directory, and the skills loaded from
the `skills` entry. An unapproved `python analysis/x.py` was denied and the
model quoted the gate's reason word for word. The plan pinned at the turn's
`session.execution.succeeded` event — 2.0.32 delivers no `session.idle` — the
approval card arrived as a synthetic message, a `approve plan c260d4cc` user
prompt registered the approval (a quote-wrapped `"approve plan c260d4cc"` was
refused with "nothing approved"), and the approved `python3 analysis/x.py` ran
and wrote a receipt with `host: opencode`, the plan credited, and
`launch_match: matched`. A `write` into `.mycelium-extra/` was denied and left
no file. The first attempt recorded `exit_status: unknown` for both a failed run
(`python` missing) and the successful run; a review pass then found the code in
the shell result's `metadata.exit` (mirrored in `output.exit`), a launcher
mapping gap rather than a host gap, and the adapter maps it to `exit_code`.
Re-running recorded `exit_status: 127` and `exit_status: 0`, both
`exit_source: response`. The plugin's `/mycelium-extra:<skill>` commands
registered and listed, the same names Claude Code uses, and invoking
`/mycelium-extra:verify status` submitted the skill-loading prompt for that
skill. The shell tool reports the outcome `completed` even for
a nonzero exit, so no status is ever inferred from that word. Notices delivered
as synthetic messages persist in the transcript and
are visible to the model as well as the user, and the model may proceed to run
an approved plan immediately after the approval. The `plan-review` OpenCode
route (Codex CLI for the engineering review, Biomni MCP for the biomedical one)
is implemented but was not exercised here: both legs send material off the
machine and need the user's consent, so qualifying them is the user's call.
`python3.12
hooks/tests/test_opencode_gate.py` (8 tests), `node --test
opencode/tests/gate.test.js` (11 tests), the 421-test gate suite, `gate_diff`
168/168, and the 103-test end-to-end suite passed. These checks validate the
local candidate, not a published installation.

## Usage measurement (the ~2026-10-31 review)

The opt-in features shipped between 0.11.0 and 0.13.2 were released on the
understanding that they would be reviewed after a measurement window: the
`card_coverage` row, the coverage exceptions, the decision trace, the correction
lookup and the evidence assistance. (`card_coverage` was turned on by default on 2026-10-19, before the review, at the user's request; the new `focus_notices` is off by default.) The last two landed in 0.13.2, so they have
the shortest exposure before the ~2026-10-31 review and a low reading for them
says more about the calendar than about the feature. Nothing in the gate records a "feature was
used" event, and none of the state files is written for this purpose, so the
measurement is assembled read-only from what the gate already keeps. Run it
against each live project that has a `.mycelium-extra/` folder; the two in use
are `/exports/para-lipg-hpc/mdmanurung/bmv_pilot_cytof_integration` and
`/exports/para-lipg-hpc/mdmanurung/scale`.

There is no pre-0.11.0 baseline in either project. Take a reading now and again
at the review: a before/after over a window you define is worth more than the
absolute numbers, which only say how busy a project was.

```bash
P=/exports/para-lipg-hpc/mdmanurung/bmv_pilot_cytof_integration   # then the same for .../scale
cd "$P"

# Approvals per day, and the latency between a plan being shown and approved.
# approvals.jsonl holds one line per approval: shown_ts, approved_ts, latency_s,
# plan_chars and plan_rows — how big the plan was is part of the cost of approving one.
jq -r '.approved_ts | strftime("%Y-%m-%d")' .mycelium-extra/approvals.jsonl 2>/dev/null | sort | uniq -c
jq -s '{n: length, median_latency_s: (map(.latency_s // 0) | sort | .[length/2 | floor]),
        mean_plan_rows: (map(.plan_rows) | if length > 0 then add / length else 0 end)}' .mycelium-extra/approvals.jsonl 2>/dev/null

# A second, independent approval count: one frozen plan per approval.
ls .mycelium-extra/approvals/ 2>/dev/null | wc -l

# Denials the gate made, and why. The file only exists once a denial has happened.
{ wc -l < .mycelium-extra/denies.jsonl; } 2>/dev/null || echo "no denial recorded yet"
jq -r .reason .mycelium-extra/denies.jsonl 2>/dev/null | sort | uniq -c | sort -rn

# Re-pins and freezes per plan (one line per re-pin), and plans frozen without one.
wc -l .mycelium-extra/repins/*.jsonl 2>/dev/null || echo "no re-pin recorded yet"
ls .mycelium-extra/approvals/ 2>/dev/null | wc -l

# A gate that could not decide. Anything here is a gate bug or a host problem, not a denial.
{ wc -l < .mycelium-extra/gate-errors.jsonl; } 2>/dev/null || echo "no gate errors"
jq -r '.reason // .error // "?"' .mycelium-extra/gate-errors.jsonl 2>/dev/null | sort | uniq -c | sort -rn

# Read-only work: explore grants, and the runs a launch hook recorded.
ls .mycelium-extra/explore-grants 2>/dev/null | wc -l
ls .mycelium-extra/launches 2>/dev/null | wc -l

# Reportable work that was verified. `verify` itself leaves no record — it is read-only
# by design — so the only trace of verification is the provenance folder `verify write`
# creates. Keep the depth bounded: a full-tree find is slow on a large project.
find . -maxdepth 6 -type d -name provenance -newermt 2026-07-01 2>/dev/null | wc -l
```

Two things this cannot measure, and should not be read as measuring. **`verify`
runs are not recorded anywhere.** Every `verify` subcommand except `write` is
read-only, so a project that reads the report daily and a project that never
opens it look identical in the state files; the `provenance/` count above is a
lower bound on `verify write` only. **`card_coverage` use is not recorded
either**: it changes what is printed, not what is stored, so the row's effect
has to be judged from the transcript that asked for it and from whether a
coverage exception was approved, which shows up as a `plan_rows`/`plan_chars`
change and, for the placement question, as a `denies.jsonl` reason.

A first reading on 2026-10-19, as a baseline (both projects predate 0.11.0's
last release, so this is a starting point, not a before):

| Project | `approvals.jsonl` | `approvals/` | `receipts.jsonl` | `launches` | `denies.jsonl` | `repins/` | `gate-errors.jsonl` | `explore-grants` | `provenance/` |
|---|---|---|---|---|---|---|---|---|---|
| `bmv_pilot_cytof_integration` | 1 | 99 | 379 | 0 | absent | 0 | 21 | 3 | 42 |
| `scale` | absent | 45 | 196 | 0 | absent | 0 | absent | 0 | 3 |

The `bmv` approvals log has one line because it was added in 0.11.0; the 99 files
in `approvals/` are the real approval count, which is why the folder is counted
separately. `scale` has no `approvals.jsonl` at all, so its summary line reports
`n: 0` and a null median rather than failing — worth knowing before reading a
zero as "no approvals". The 21 gate errors are 20 hosts where the hook ran a
Python older than 3.12 and 1 `No module named 'gate'` — the reason strings are
specific enough to triage, which is the point of keeping them.

## Documentation website

The website and repository use the same Markdown pages. You can improve a
guide without maintaining a second copy, and Sphinx checks the links when it
builds the site.

Use Python 3.12 for the website tooling. Every page is listed in `include_patterns` in `docs/conf.py`, and the site navigation is the toctrees in `index.md`; add a new page to both.

```bash
python3.12 -m venv /tmp/mycelium-extra-docs
/tmp/mycelium-extra-docs/bin/python -m pip install -r docs/requirements.txt
/tmp/mycelium-extra-docs/bin/python -m sphinx -b html -W --keep-going -c docs . docs/_build/html
/tmp/mycelium-extra-docs/bin/python -m http.server 8000 --directory docs/_build/html
```

Open `http://localhost:8000/`. The build treats warnings as errors and checks
internal document links. Developer instructions, decisions, roadmap, changelog, design notes, and the
repository README are excluded from the website and its search index; the site links to the first three on GitHub.
Generated HTML is ignored by Git.

Diagram style: on a new machine, copy `docs/archive/design/diagram-profile.md` to `~/.diagram-design/profiles/mycelium-extra.md`; the repo's `.diagram-design` marker then selects it for the diagram-design skill.

The Documentation workflow builds every pull request and publishes pushes to
`main`. In GitHub repository **Settings → Pages**, choose **GitHub Actions**
as the source before the first deployment. The published URL will be
`https://mdmanurung.github.io/mycelium-extra/`. A local build does not publish it.
See [Sphinx's deployment guide](https://www.sphinx-doc.org/en/master/tutorial/deploying.html).

### Journal regression and demonstration

`python3.12 skills/track-changes/tests/test_journal.py` runs through the normal
CI skill-test glob. It drives the real gate hooks on synthetic records and checks
full history, manifest parity/publication faults, checkpoint concurrency and
relocation, malformed sources, note containment and no-write behavior.
Regenerate `docs/examples/analysis-journal.html`, its missing-source companion
and the portable `journal-demo/` fixture with
`python3.12 tests/e2e/make_journal_example.py`. Keep Journal browser acceptance
separate from DOM-only smoke tests; record viewport, zoom, keyboard, navigation,
search, coverage and presentation/export invariance checks honestly.
