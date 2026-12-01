# Backward-read fixtures, format 1.0

These files are the records mycelium-extra **0.39.1** wrote, built from commit `0f2434e`. `tests/test_compat_fixtures.py` runs today's readers on them, so a change that stops reading an old record fails a test. They answer RC-26 and UD-62.

**Never regenerate them.** They are what that release wrote. A later format needs a new folder (`compat-1.1/`), and the old folder stays. `make_fixtures.py` records how they were made. No test runs it. The set was built once more before it reached main, to add the validation record, `env-`, `pip-` and `rule-envs-` files and a run folder. That build ran `make_fixtures.py` from a `git archive 0f2434e` tree, so the writers are the 0.39.1 ones and no file holds a `schema_version` marker from the next commit.

## What is here

`project/` is the end-to-end fixture project after one session, without its `.git/` folder. One session wrote every record: real hook events through `hooks/py.sh --hook hooks/gate_run.py`, then `verify write`. No model and no host ran, and nothing was sent anywhere.

The state folder is saved as `project/state/`, because the repository's `.gitignore` drops every folder named `.mycelium-extra/`. The test renames it back in a temporary copy.

| Record | Fixture file | Reader the test runs |
|---|---|---|
| `gate.json` | `state/gate.json` | `gate.load_config` |
| approval | `state/approvals/fe7b4d89.json` | `gate.read_approval`, `gate.active_approvals` |
| approval instance | `state/approval-instances/fe7b4d89/` | `track_changes.py` |
| plan entries | `state/pending/compat-session.json` | the `card <hash> full` prompt |
| receipts | `state/receipts.jsonl` | `verify status`, the post hook, `track_changes.py` |
| re-pin journal | `state/repins/fe7b4d89.jsonl` | `gate.read_repins` |
| review consent | `state/review-consent/` | `review_packet.py verify` |
| change snapshot | `state/track-changes/analysis__vaccine-response/` | `track_changes.py` |
| provenance bundle | `analysis/vaccine-response/provenance/` | `verify stale`, `status`, `crate`; `provenance.bundle_state` |
| validation record | `provenance/validation-fe7b4d89.json` | `verify refs` (a pinned test file found by its SHA256) |
| conda env, pip list | `provenance/env-fe7b4d89.txt`, `pip-fe7b4d89.txt` | `provenance.bundle_state` (member checksums); the test reads their format |
| rule envs | `provenance/rule-envs-fe7b4d89.json` | `provenance.bundle_state`; the test reads its schema and rows |
| labelled run folder | `analysis/vaccine-response/run_20261201_paired-test/` | `verify runs analysis/vaccine-response` (a row of the runs table) |
| script pins | `state/script-pins/fe7b4d89.json` | `gate.read_script_pins` |
| kept scripts | `state/scripts/` | the re-pin check (a copy under its hash) |
| open launch | `state/launches/` | the post hook |
| gate errors | `state/gate-errors.jsonl` | `verify.gate_error_gaps` |
| `tools.json` | `state/tools.json` | `gate.lint_tools` |
| focus | `state/focus/compat-session.json` | `focus.read` |
| review packet | `state/review-packets/<digest>/` | `review_packet.py verify` |
| loop guard hash cache | `state/loop_guard_hashes.json` | `loop_guard.evaluator_hasher` |

## What the test changes in its copy

The copy gets the file times the receipts record, so size-and-time checks read the files as the session left them. The copy's `gate.json` gets a very long `approval_hours`, so the approval is inside its window whatever the date, and the open launch gets a fresh time (the gate calls a launch older than a day abandoned). No other time moves, so the order of approval, re-pin and launch stays as written. The loop guard cache keys are absolute paths, so the copy rewrites them to its own root. The fixture files stay as written.

## Two edits made after the session

- The temporary root of the session is replaced by `/FIXTURE_ROOT` in every file. No fixture file holds a machine path or a user name.
- `lint-fe7b4d89.txt` held a tool path, so its sha256 in `complete-fe7b4d89.json` was recomputed. The marker keeps the layout `provenance.record` writes.

The plan has five steps: three analysis scripts, a snakemake run (`--use-conda`, a stub binary; nothing runs a workflow) and a check script bound by a `validation-bindings` block. A fake conda env (`conda-meta` records and pip `dist-info` folders, no real packages) gives `env-`, `pip-` and `rule-envs-`. The run folder holds a copy of one output and a `RUN.txt` label that names the plan. It has no `kind:` line, because `verify.py` and `hooks/analysis_paths.py` accept different sets of kinds. `verify runs` prints no plan hash, so the label carries it.
