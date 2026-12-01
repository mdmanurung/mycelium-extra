# Backward-read fixtures, format 1.0

These files are the records mycelium-extra **0.39.1** wrote, built from commit `0f2434e`. `tests/test_compat_fixtures.py` runs today's readers on them, so a change that stops reading an old record fails a test. They answer RC-26 and UD-62.

**Never regenerate them.** They are what that release wrote. A later format needs a new folder (`compat-1.1/`), and the old folder stays. `make_fixtures.py` records how they were made. No test runs it.

## What is here

`project/` is the end-to-end fixture project after one session, without its `.git/` folder. One session wrote every record: real hook events through `hooks/py.sh --hook hooks/gate_run.py`, then `verify write`. No model and no host ran, and nothing was sent anywhere.

The state folder is saved as `project/state/`, because the repository's `.gitignore` drops every folder named `.mycelium-extra/`. The test renames it back in a temporary copy.

| Record | Fixture file | Reader the test runs |
|---|---|---|
| `gate.json` | `state/gate.json` | `gate.load_config` |
| approval | `state/approvals/84bb5fce.json` | `gate.read_approval`, `gate.active_approvals` |
| approval instance | `state/approval-instances/84bb5fce/` | `track_changes.py` |
| plan entries | `state/pending/compat-session.json` | the `card <hash> full` prompt |
| receipts | `state/receipts.jsonl` | `verify status`, the post hook, `track_changes.py` |
| re-pin journal | `state/repins/84bb5fce.jsonl` | `gate.read_repins` |
| review consent | `state/review-consent/` | `review_packet.py verify` |
| change snapshot | `state/track-changes/analysis__vaccine-response/` | `track_changes.py` |
| provenance bundle | `analysis/vaccine-response/provenance/` | `verify stale`, `status`, `runs`, `refs`, `crate`; `provenance.bundle_state` |
| script pins | `state/script-pins/84bb5fce.json` | `gate.read_script_pins` |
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
- `lint-84bb5fce.txt` held a tool path, so its sha256 in `complete-84bb5fce.json` was recomputed. The marker keeps the layout `provenance.record` writes.

`verify runs` finds no `run_<date>_<slug>` folder here, so it reports none. The test asserts that line.
