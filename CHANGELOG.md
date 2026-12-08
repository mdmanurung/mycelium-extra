# Changelog

All notable changes to mycelium-extra are listed here, newest first. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions are the `version` in the four plugin manifests. Entries from 0.9.16 to 0.9.29 were rebuilt from `git log`.

## [Unreleased]

The 1.0.0 release is tagged from `release/1.0`; what follows is for 1.1.0.

### Removed

- `docs/day.md`, two unused screenshots, and the tracked copy of the generated Journal demo.

### Added

- Task tracker and lab notebook (Claude Code, on in every git or Mycelium project): the first file change after a request files `todo/<date>-<slug>.md`, commands and edits are logged as evidence, a ticked line must cite a successful one, and finished tasks go to `labbook/`. Typed words: `accept`, `note:`, `tracker off`.
- `engine-loop` (user-invoked): drives `tusoskill`, `auto-optimize-code`, or one after the other on a package, asks the plan rows once, and brings the winner back through an approved re-run and `verify`. `--ultracode` adds a Workflow review of the winner and an arena of siblings.

### Changed

- One rule decides whether a command succeeded, for receipts and task evidence: a zero exit code counts only when nothing says the call failed, was interrupted or only started. A `Monitor` start is recorded as `unknown`. In the task tracker, `cmd &` and `! cmd` no longer prove a line.
- `verify multiplicity` and `track-changes` report a damaged approval record instead of skipping it silently.
- `decision-status` is typed only; skills that used it read its file.
- A new session does not list open tasks while a handoff is armed.
- Task tracker: an interrupted or backgrounded command no longer counts as evidence.
- `grill` no longer stops to ask for your question and claim. It quotes your question from what you typed; the claim is an optional line it never drafts.
- `data-contract-check` runs Mycelium's checker when `.mycelium/plugin-root` names Mycelium 0.11 or later, and the bundled one otherwise or for Extra-only kinds and `--result-json`; one stderr line says which ran and why.

### Fixed

- Task tracker: its `git status` could leave a stale `.git/index.lock` when killed on timeout; it no longer takes the lock. Reading its log with a redirect such as `2>/dev/null` is no longer refused.
- Gate: Mycelium 0.10+ runs its helpers as `python3 "$(cat .mycelium/plugin-root)/skills/..."`. The gate reads that pointer and treats a plugin folder outside the repository like `${CLAUDE_PLUGIN_ROOT}`, so Mycelium's once-per-session `setup_workflow.py status` is no longer denied. A missing, relative or in-repository pointer is still read as an unresolved expansion.
- `where` no longer lists Mycelium 0.11's `numbers.json.lock` and `outputs/access.json` as loose files.
- Tested Mycelium versions are now 0.9.3 and 0.11.0 (`TESTED_MYCELIUM`, installation and integration docs); the coexistence test uses Mycelium 0.11's `last-session.md` headings.
- Tests: the test runner triples the hooks' watchdog limits through `MYCELIUM_EXTRA_TEST_HOOK_SCALE`, so `LauncherTest` and ablation A-10 no longer fail on a loaded machine. Real hook limits are unchanged.
- Verify: receipts join to Mycelium 0.11 lineage by `observation_id` (its tool_use_id against the receipt's `call_id`), and a redacted `<v>` in `bash_cmd` matches one word, so the allowlist no longer drops the `lineage-record` join.

## [1.0.0-rc.1] - 2026-12-01

First release candidate for 1.0.0. The human benefit of Extra is untested; the human study (claim C) comes before 1.0.0.

First wave of the 1.0 plan: the rows that need no open user decision.

### Fixed

- Gate: `.mycelium-extra` counts as the state folder only as a whole name, so inline code that writes `.mycelium-extra-artifacts/` is no longer denied.
- Benchmark: sealed scoring prints totals only, with no per-family counts (UD-28). The card states six held-out looks, and the held-out path left the round-2 freeze manifest.
- `verify disclose` cites the committed bundle files, but only when they hold the numbers it prints; after a later run or a new environment it cites `receipts.jsonl` as before.
- Docs: the plan-review consent and handoff redaction claims are narrowed to what the code does.

### Added

- Eval scorer: one row per defect scenario (trials, detected, proportion, majority, ties shown as ties). A partly adjudicated split exits 2 with `INCOMPLETE`; `--counts-only` prints coverage only. Fifteen planted-fault cases prove each check bites.
- A schema registry page (`docs/reference/schemas.md`) with a test, and a test that every `gate.json` key the code reads is documented.
- Release checks fail on a planted version mismatch and on broken links; CI runs the tests and gate-diff on every tag push. `CONTRIBUTING.md` and `.mailmap` added.
- `tests/test_docs_limits.py` keeps the three untraced-forms lists in step; `tests/test_reference_index.py` checks the reference index.

### Changed

- Walkthrough: the whole brief, the full approval card, the `Rscript` need and a report-and-handoff step. `make_figures.py` and `make_example.py` exit with a clear message on Python older than 3.9.
- Untraced-forms lists add `pixi run`, `just` and `npm run` tasks, `at` and `batch`; Monitor is gated like Bash on Claude Code; the hook watchdog limits and the hourly fail-open message are described.
- `new-analysis --panels` prints each panel's source-data table for the plan's `Outputs:` line; analysis-report labels a flat layout `run: not labelled (flat layout)`.
- `resume.json` is in the state-files reference; check-first examples use `SEED`.

Second wave of the 1.0 plan: the rows the 2026-12-01 decisions unblocked.

### Changed

- **Python 3.12 is the floor.** The launcher, the hook's version check and the OpenCode probe refuse an older Python; CI runs 3.12 and 3.14.
- Gate: a `-n` dry run of `snakemake` or of an analysis `run.sh` passes without a plan (UD-10) and still leaves a receipt with `plans: []`. Long forms (`--dry-run`, `--dryrun`), env prefixes, `env`, a script named `snakemake`, `bash -s/-c/-o`, `-- -n` and unresolved expansions or globs stay denied.
- Frozen records carry an integer `schema_version: 1`: approvals, pending plans, repin and launch records, `gate-errors.jsonl` lines, the completion marker, `tools.json` and bench summaries (RC-23, UD-63). Readers accept records with or without it.
- Eval: `detected` means the defect-specific finding appears in the final output (UD-46); the README states H1, H2 and the exploratory secondaries.
- Docs lead with the design statement; manifests describe the plugin by the researcher's decisions; model-invoked skill descriptions state a boundary.

### Added

- Track R record kinds: eight declared kinds in `docs/reference/schemas.md` with a validator (`records.py`) that refuses missing seeds, model ids, unknown fields and wrong types.
- `CITATION.cff` with open placeholders, checked against the manifests; a release stage that writes a verdict file.
- Reference pages: platform (floor, CI images, Node, hosts, Mycelium versions), compatibility (state files frozen for 1.x) and a jobs page that maps every skill.
- Backward-read fixtures under `tests/fixtures/compat-1.0/`: records as 0.39.1 wrote them, read by each current reader.
- A draft human-study protocol and participant materials for claim C (unhashed, placeholders open).

## [0.39.1] - 2026-11-30

Two `xargs` gate fixes and a re-sealed round-2 benchmark freeze.

### Fixed

- Gate: `echo analysis.x | xargs python3 -m` is denied. A trailing `-m`, `-c`, `-e` or `--eval` under `xargs` or `parallel` takes its module or code from stdin, which no plan can cover.
- Gate: `xargs python3 -V`, `--version`, `-h`, `--help` and `-VV`, and `xargs bash --version` / `--help`, are no longer denied, because the flag ends the run before it reads a script xargs appends. Any extra argument, and `Rscript`, `sh`, `perl`, `node` and the rest, stay denied.

### Changed

- Benchmark: the m0458 label in `mined.jsonl` is refreshed for the 0.39.0 tokenizer (the deny now names `` `ls analysis/y/*.py` ``), and the round-2 freeze manifest is re-sealed for `mined.jsonl`, `seeds.jsonl` and `card.md`. The held-out line is unchanged.

## [0.39.0] - 2026-11-30

The 2026-11-13 hardening sweep (branch round3-land), ported onto 0.38.0. Most fixes close ways a gated run or a gate-state write got past the gate.

### Fixed

- Gate: a Bash command is read as the shell reads it. A `cd` inside a `for`, `while`, `if` or `case` body, `$PWD/analysis/x/run.sh`, a `$(...)` that holds a quote, `bash -c -l` and `dash -c` no longer hide a gated run. A commit message with `python analysis/x.py` in backticks inside single quotes is no longer denied. A heredoc written to a file (`cat <<EOF > a.sh`) is not read as shell input, so `bash a.sh` after it passes.
- Gate: a pipe into a subshell, group, `if`, loop or `case` feeds the shell inside it; `sudo -nu`, `sudo -s`, `mpirun` options with two values and `sbatch -D` / `--chdir` (stdin runs in the job's folder) are read.
- Gate: a `cd` in a function body is scoped to the body and replayed where the function is called, so `f() { cd tools; }; python analysis/x.py` is no longer allowed by mistake. A `cd` inside a subshell or a pipe stage stays local, `function NAME` on its own line no longer crashes the hook, and `time --` moves no folder.
- Gate: after `card <hash>`, a bare `approve` takes the plan whose card was just shown, not the newest one.
- Gate: a shell-run `apply_patch` (Codex) whose patch names gate state is denied, so the heredoc form cannot forge an approval.
- Gate: the post hook survives an unreadable lockfile or script and symlinked output folders, a `run_in_background` call no longer claims observed outputs, and the notice says the call ran but no receipt was written.
- Gate: Stop survives invalid UTF-8 and odd lines in `explore.log` and `receipts.jsonl`. `lint_before_stop` resets its cap and marker after a clean stop, so a returning finding blocks again.
- `verify`: provenance bundles are saved as bytes, so a script with a non-UTF-8 byte or CRLF line ends is bundled as the file that was hashed, with the mode the umask gives.
- `verify`: a corrupt `gate.json` ends `list`, `status`, `runs`, `explore`, `multiplicity` and `report` in one `verify:` line, not a traceback.
- `where` reads symlinked step folders, skips a comment under Objective as the aim, ends Purpose at the next heading, and names a deleted focus folder with `focus switch`.
- Launcher: the shell fallback probes each Python candidate with `-V` (a pyenv shim that exits 127 is skipped), walks up from the event's folder to find `gate.json` when the host sets no `CLAUDE_PROJECT_DIR` (Codex), reads `on_error` across lines with shell builtins, so a bare `PATH` still denies, and says "needs Python 3.9 or later, found none" when no candidate runs. It still says nothing in a repository with no `gate.json`.
- OpenCode: two turns that end with the same text each run the stop gate.
- docs: `development.md` no longer hand-writes the locked-contract count (the audit prints it), and `init.md` names `gate off`. Tests check both, and that the key counts agree across the reference pages.

## [0.38.0] - 2026-11-30

The 12 release should-fix rows from the 1.0 review (RS-01 to RS-12).

### Fixed

- Verify (1.0 review RS-04, R1-03, R1-04, UD-18): `report` prints one `Tried before` line in Scope, "N earlier plan revision(s) and M explore run(s) before this approval", also at 0, as info; `disclose` states the same counts in one sentence. An `explain` figure is graded by its producer: one an explore run drew blocks, and one with no recorded producer, or written but not established by a run, is a gap.
- Verify (1.0 review RS-05, R1-09, R3a-06, R3b-04, R3b-07, UD-19): `report` compares each output with the SHA-256 saved in `outputs-<hash>.tsv` and makes a mismatch, or an output it could not hash in budget, a gap; `status` prints `qualified (stale)` and `not established (bundle interrupted)`; `stale` stays metadata by default and its note opens with "Not content-checked".
- Verify and track-changes (1.0 review RS-06, R3b-02, R3b-03, R3b-08, R3b-09, UD-21): Scope says `Not recorded: environment` when a run has no conda env, lock file or job-script env line (not a gap); every saved time carries its zone; the "metadata-only fingerprint" gap fires only when no SHA-256 was recorded; track-changes lists pinned inputs under `not_observed`.
- CI and tests (1.0 review RS-11, R6-01, R6-02, R6-17, UD-11): `gate_diff.py` runs both gates with lifted git and hashing timeouts for the comparison only and prints whole differences, so it holds under load (`GIT_TIMEOUT` stays 3 s); two timing tests use fixed receipt offsets; CI installs `h5py` and sets `MX_REQUIRE_H5PY=1`, so the `.h5ad` tests run; tests that need the local `plans/` pack or a Mycelium checkout say `local-only:`.
- Handoff (1.0 review RS-07, R3b-05, R3b-06): `handoff test` stages the figure path of each `Results:` line (`skills/handoff/scripts/stage_cold_reader.py`) and lists a pointer to a missing file in `MISSING.txt`; an offline fixture tests it.
- Iterate (1.0 review RS-08, R1-10, R1-11, R1-12, UD-23/24): replicates per node and the noise margin, and in method mode the sealed test split, are plan rows with no default; `stop-check` and the loop guard name the missing row. A tree made before this asks for them at stop. Grill says how to show a row with a convention but no package default.
- Analysis-report (1.0 review RS-10, R4-07): the scanner reads `scripts/` as well as the root and `code/`, so a Snakemake rule with `script="scripts/..."` fills the Methods tabs.
- Packaging (1.0 review RS-12, R6-05, R6-07, R6-09, R6-10, R6-11, UD-35): `THIRD_PARTY_NOTICES.md` carries Matt Pocock's MIT notice for the 13 skills `docs/mycelium-integration.md` lists as adaptations (and names `questionnaire`, which says it adapts `to-questionnaire`), linked from the README; the four manifests share one description and `"license": "MIT"`; the dead `mycelium-extra-improvements/**` exclude is gone from `ci.yml`, `tests/run_suite.py` and `docs/development.md`; the unused `take_launch` is removed; test defaults no longer hold machine paths: `MYCELIUM_UPSTREAM` (the upstream half of `test_contract_compatibility.py` skips with a message without it), `MX_SNAKEMAKE` and the `MX_*` tools of `tests/e2e_real.py`, each falling back to `PATH`. Not done: `docs/plans/evidence/` stays tracked, because `docs/plans/2026-10-16-audit-remediation.md` cites its files as the kept record.
- First-use messages (1.0 review RS-09, R4-02, R4-06, R4-09, R4-12, R4-13, R4-18, R2a N4): approvals stay tied to the session that gave them (UD-09), and the deny now says when one was given in another session ("Approved in another session (last 24 h): <hash>. ... the user types `approve` in this session"); the card and verify cut a text at a word, not in the middle of one (`record its pat)` is gone), the card's lint note keeps its action ("`scilintr` not found. See init --tools.") and prints once when several steps share it; `where` shows verify's own `Next` row under DO NEXT when the newest verify is `DOES_NOT_CONFORM`; the post notice says `failed (exit N)` for a run that exited with a non-zero status; a second bare `approve` says the plan is already approved; `focus demo` and a bare `focus` answer with the form `focus analysis/<name>` (and "Did you mean ..." when the folder exists) instead of nothing; a deny names its target once.
- Gate state (1.0 review RS-03, R2b-S1, S3, N2-N4, R6-14): `max_runs_per_approval` counts runs the gate let through whose Post has not arrived (open `launches/` records), so with a limit of 1 a second parallel call is denied (UD-07; two calls that start at the same instant can still both pass, since the check takes no lock); provenance copies in binary mode, so a CRLF `PROVENANCE.md` backup keeps its recorded hash and recovery after a crash works; a state lock that stayed busy for 2 s is written to `gate-errors.jsonl` (`state_lock`); the gate counts receipt lines that do not parse and says in the run-limit notice that the count may be low (`verify` already lists them as a gap); a loop-guard crash in `warn` or `block` mode returns a `systemMessage` instead of exiting silently, and the OpenCode adapter says so when the guard gave no reply; the limit's "first run was on a clean tree" line needs `dirty` to be `false`, not `null`.
- Claude Code and OpenCode: `Monitor` is gated like `Bash`. Its `command` carried a shell run that no hook saw; the PreToolUse, PostToolUse and PostToolUseFailure matchers now list it, the launcher reads a `Monitor` call that has a `command` as a Bash call (a `ws` source has none and is not read), and the loop guard reads its command too. An OpenCode shell `workdir` that is relative is now read against the session folder, not the plugin process's folder, so `python3 x.py` with `workdir: analysis` is read as `analysis/x.py` (1.0 review RS-02, R2b-S4, R2b-S6). Not done: whether Codex 0.160's `write_stdin` tool reaches hooks needs a live Codex, so `hooks/codex.json` is unchanged (R2b-S5).
- Gate: six spellings that ran a covered script and passed are now read (1.0 review RS-01, R2a F5-F10, F12). `trap 'python3 analysis/a.py' EXIT` reads its first operand as a command line; `bash <(cat analysis/run.sh)`, `source <(...)` and `Rscript <(...)` take the files the process substitution reads as the script; `bash -c "$(cat analysis/run.sh)"`, `sh -c` and `eval` read the file a `$(cat FILE)` prints as shell code; `~+` is the working folder and `~-` is read as unresolved; `PYTHONPATH=analysis python3 -c 'import a'` (also after `env`, or `export PYTHONPATH=...` earlier in the command) and `-m a` look the module up in those folders, and `importlib.import_module`, `__import__` and `runpy.run_module` with a string name are read like `import`; a gated script copied, moved, linked or written out (`cp`, `mv`, `ln -s`, `install`, `> FILE`) and run from the copy in the same command is read as a run of the original. ``x=`python3 analysis/a.py` `` now names `analysis/a.py`, not ``analysis/a.py` ``, so a plan that covers the script lets it through. A copy made in an earlier call is still not tracked. Dev seeds r2a03-r2a07, r2a12 and r2a13 now score correct (seeds: `false_pass=1 false_deny=0`, only `make -f` left, a documented limit); mined stays 0 and 0. `gate_diff` shows 173 of 173 identical: none of its cases uses these forms.

## [0.37.0] - 2026-11-30

The 13 release blockers from the 1.0 review (RB-01 to RB-13), the grill-visual skill, and a docs sync with the current code.

### Added

- Grill-visual: a skill you type that turns a grill's open decisions into one slide deck, with the options, their consequences, one saved figure per slide and a copy button per answer. The page grants and approves nothing; answers return as pasted lines in chat and grill records them.

### Fixed

- Docs: the README headline and `docs/concepts/control-model.md` now say the gate denies an unapproved covered run "of the command forms it reads", link to Limits for what it does not read (`make`, an unlisted `bash script.sh`, a host timeout, `on_error: allow`), and promise gaps only for what `verify` checks; `docs/approval-gate.md` says "of the command forms the gate reads" after "however they are started"; no rate is stated (UD-25; 1.0 review RB-13, R5-01, R7-01, R7-12).
- Analysis-report: the `artifact` page is written to top-level `.mycelium-extra-artifacts/<name>.html` (gitignored by `init`), so the gate no longer denies it as gate state in a gated repo; layout rule 8, the skill, `docs/commands.md` and `state-files.md` say so, and writes under `.mycelium-extra/` stay denied (UD-08; 1.0 review RB-12, R7-02, R7-11).
- Verify: `multiplicity` orders plan revisions by each plan's first freeze (`approval-instances/<hash>/*.json`), so a re-approval no longer hides `BH 0.05 -> BH 0.2` from the later plan's view, and a run whose receipt names this plan and a later-approved one is listed as `ambiguous` and counted under neither (1.0 review RB-11, R1-01).
- Verify: a claim that equals its cell only when the cell is cut to the claim's last digit (`0` for 0.93, `1.234` for 1.23456) is now `verified-truncated`, counted apart from a full match in the Claims, Coverage and Numbers match lines and listed as `info`; the docs say so (UD-15; 1.0 review RB-10, R3a-05, R3b-01). A claim of `0` for 0.016 is a rounded match and stays `verified`.
- Verify and gate: an `Outputs:` word with no `/` or `.` (`Outputs: figures`) is no longer read as `Outputs: none`. Verify adds a gap that names the word and keeps the lineage dimension applicable; the approval card says "Outputs not read: `figures`". Only the literal `none` means no output (UD-16; 1.0 review RB-09, R3a-03).
- Verify: a declared output folder or glob that holds only files from before the approval is now a gap per word, so a run with one fresh exact output next to a stale folder is no longer `qualified` (UD-14; 1.0 review RB-08, R3a-02).
- Verify: the gate stores each written output's size and mtime at the run's end as `outputs_after`, and verify downgrades a `supported` output whose file now differs, so a later write inside the 5 s tolerance (an explore run, another plan's run, a shell redirect) no longer leaves the run `qualified`. The owner is the latest attempt that saw the file change, and a run that started by the file's mtime counts as a rival. The 5 s tolerance stays (UD-13; 1.0 review RB-07, R3a-01, R3a-04, R3a-07).
- Launcher and OpenCode: `on_error: deny` now holds with no Python on every host (UD-06). `mxpy` searches parent folders for `gate.json` (Codex sets no `CLAUDE_PROJECT_DIR`) and says nothing in a repository with none; the adapter spawns the gate in the call's folder, and a reply that only says no interpreter was found counts as a failure for `on_error: deny`. The default stays `allow` (1.0 review RB-06, R2b-B2, R2b-N5).
- OpenCode: the adapter now spawns the gate on every tool call, also when the session folder is outside the repository; before, a write into `<repo>/.mycelium-extra/approvals/` or a run of `<repo>/analysis/x.py` by absolute path from a parent folder was never checked (1.0 review RB-05, R2b-B1, UD-05).
- Benchmark: the 13 cases from the 1.0 review (r2a01-r2a13, hand-written from reading the code, not from held-out) join the dev seeds, now 64; the held-out file stays sealed and `freeze-round2.sha256` is unchanged. With RB-01 to RB-04 applied the seeds score `false_pass=7 false_deny=1` (r2a03-r2a07, r2a11-r2a13 are known misses for later rows); mined stays 0 and 0 (UD-12).
- Gate: a Bash call that hands a consent phrase (`approve`, `gate off`, `allow explore`, `freeze <hash>`, `send packet`, `confirm write`, `/goal`, `hints on|off`) to `claude`, `codex` or `opencode` is denied, as an argument, a here-string, a heredoc (also piped through `cat`), text piped through several stages or a brace group, an `if`/`while`/`do` body, a `for` loop value, a file the same command wrote, or a `bash -c` payload; `$(...)`, other variables and files from an earlier call are listed in not-guaranteed; the five "the agent cannot type it" sentences now say what the gate reads (1.0 review RB-03, R2a F3, R7-03).
- Gate: a runner under `xargs` or `parallel` with no operand and no inline code (`xargs python3 < list.txt`, `find analysis -name '*.py' | xargs -n1 python3`) is denied, because its script arrives on stdin and no plan can cover it; this matches `docs/reference/gate.md`. `-c`, `-e`, `-m` and a script operand on the line still pass, and a redirect on the runner (`2>/dev/null`, `2> err.txt`) no longer hides it; the guide and Limits text no longer say `xargs python3` is untraced (1.0 review RB-02, R2a F2).
- Gate: a heredoc into a non-shell runner (`python3 - <<'EOF'`, `Rscript - <<'EOF'`) is read as that runner's inline code, like its `-c` form, so a gated run inside it is denied (1.0 review RB-01, R2a F1).
- Gate: a call from the folder above the repository that starts with `cd <repo>` or `pushd <repo>` (`cd proj && python3 analysis/a.py`) now finds that repository's gate. Before, no word held a `/`, so the hook found no `gate.json` and let the run through with no receipt; the launcher now follows the leading `cd` or `pushd` with `shellwords.cd_target` (RB-04).

## [0.36.3] - 2026-11-24

Fault-injection fixes for three hook review findings (roadmap 19, row B8).

### Fixed

- A slow pin re-check can no longer outrun the PreToolUse hook's 10 s timeout, which let the call through. A Bash call stops re-hashing at 8 s whatever `pin_seconds` says; a file it could not re-hash is compared by size and mtime and named as not re-checked.
- `freeze <hash>` no longer drops a plan that a parallel stop of the same session adds.
- A same-size edit to an input pinned without a sha256 is caught even within the same second: pins now record the mtime in nanoseconds. Pins written before 0.36.3 still compare by whole seconds.

## [0.36.2] - 2026-11-24

A gate fix found and measured by a new benchmark (roadmap 19).

### Fixed

- The gate now checks a covered script started through a launcher it did not name: `mpirun`, `mpiexec`, `torchrun`, `accelerate launch`, `sudo -u`, `doas`, `runuser`, `su -c`, `flock`, `numactl`, `taskset`, `strace`, `perf`, `script -c`, `systemd-run`, `valgrind`, `chrt`, `git bisect run`, `git rebase -x` and `builtin exec`. Before, these ran unapproved.
- `python -c 'import analysis.a'` and `from analysis import a` count as running `analysis/a.py`. `pypy`, `ipython`, `torchrun`, `deepspeed` and `accelerate` are runners.
- Readers stay allowed when a runner name appears as an option value: `bat -l python`, `pygmentize`, `highlight`, `shellcheck -s bash`, `source-highlight`, as do `echo`, `grep`, `git log` and `pytest`.

### Added

- `tests/bench/`: a scorer for the gate's command classifier, 51 hand-labelled dev cases, 567 regression cases mined from the hook tests, a sealed held-out set outside the tree, and a benchmark card. Dev false passes went from 22 of 29 to 0 of 37; held-out from 12 of 30 to 1 of 30.

## [0.36.1] - 2026-11-18

Fixes from a Fable review of 0.33.0-0.36.0.

### Fixed

- `tree.py freeze-evaluator --refreeze` without `--file` no longer drops the scorer, splits and labels the first freeze hashed. It keeps every earlier file and folder, hashes them again, and names any that is gone.
- A benchmark card changed with `plan --card` after the freeze now counts as evaluator drift until the user refreezes. A card that is a folder now reports files added to it.
- A frozen folder now follows symlinked subfolders, so linked label data is hashed and watched. A dangling link in a frozen folder ends with a clear message, not a traceback.
- `stop --reason rule` is refused before the iteration floor even after another stop was recorded.
- A stop rule recorded as user-approved words (`--stop-rule` with no `--stop-after`) now counts as the plan row. `stop-check` says it cannot judge the rule and tells the agent to ask the user; only `stop --reason rule` after the user says so ends the loop.
- A run now stores the status `tree.py` saw (`seen_status`), so a clone or worktree without `.mycelium-extra/receipts.jsonl` replays the same states. A receipt with no integer exit status gives `unknown`, not `failed`; it spends no repair and `status` shows `[unknown]`.
- `add --kind baseline|sanity` with no tree, and event lines missing a required field or holding a non-list `folders`, end with a clean message and exit 1 or 2, not a traceback.
- `loop-rules.md` now lists all eight event kinds in `tree.jsonl`.
- Loop guard: a `git checkout`, `git switch` (and `-b`, `-c`, `-B`, `-C`) earlier in one command now sets the branch the later commit lands on. `git checkout exp/a && git commit` is denied, and `git checkout main && git commit` or `git switch -c exp/b && git commit` from a frozen branch is no longer denied by mistake.
- Loop guard: `git branch -f/-m/-d`, `update-ref`, `push .` or `fetch .` into a frozen `exp/*` ref, `checkout -B`, `switch -C` and a `reset` of the frozen HEAD are denied. `rebase BASE exp/a` from another branch, `symbolic-ref` and `git worktree` are not covered.
- Loop guard: the Stop hook hashes frozen evaluator files inside its 7 s budget, with a size and mtime cache in `loop_guard_hashes.json`, and records a reported state only after the reply is out. A file it cannot hash in time is named once and left to `tree.py check-evaluator`. `evaluator_drift` in `tree.py` takes an optional `hasher`.
- Loop guard: a second drift of the same evaluator file is reported again, and a state noted under `loops: warn` is still blocked once after the switch to `block` (the seen key carries the mode, and the tusoskill key too).
- Loop guard: `env -i`, `sudo -u`, `time -p`, `xargs`, `srun`, `uv run`, `conda run`, container `exec` and a shell heredoc no longer hide a commit or an env-prefixed run command. `python -u code/run.py`, `cd code && python run.py` and an absolute script path match the fixed run command.
- Loop guard: a bare shell assignment (`LOG=run.log; python code/run.py`) and a subshell assignment no longer count as an env var in front of the run command unless the variable is already exported.
- Loop guard: `git commit --dry-run`, `--help`, `-h` and `git pull --help` are not treated as commits on a frozen branch.
- `check_summary.py` no longer reads a failed check as clean: a step that ends `... ERROR` (such as `creating vignettes`), a bare ` ERROR` line after a test run, and an `R CMD check` log with no `Status:` line (killed or cut short) now count, and `--exit-code` exits 1 for them.
- `check_summary.py` takes the last devtools summary when an input holds several, and `--notes` lists the NOTE headings of that counted run only.
- `check_summary.py` reads the `testthat` line `[ FAIL n | WARN n | SKIP n | PASS n ]` (`--kind testthat`), so `Rscript -e 'testthat::test_local()'` gives a readout.
- `check_summary.py` reads the old pytest `in 0.12 seconds` summary, counts the findings left by `ruff check --fix` (`Found 3 errors (1 fixed, 2 remaining).`), and treats a pytest run in which every test was deselected as no tests.
- `--exit-code` keeps `no tests ran` (pytest exit 5, all deselected, testthat with `PASS 0`) as a failure. SKILL.md, the script docstring and the reference page now say so; the 0.34.0 line that said exit 1 happens "only" for an ERROR, a failed test or a ruff finding was wrong.
- package-loop step 3 no longer pipes the check to `tee`, which hid its exit status. It writes the log, prints the real exit status in the same call, and records the run with `tree.py run --exit <status>`, because the check commands write no gate receipt. A run that exited 0 with no summary is no longer sent to `tree.py repair`, which refuses it.
- harden gives steps for a level 1 to 3 fix (show the change, prove it on the reproduction, record the changed file or lint rule), and its reference page no longer says it writes only one test file.
- `verify --resolve-citations` skips a `## Retrieval log` section, so a correctly logged id no longer reports a false `mismatch`.
- `research-note` `check_note.py` keeps parentheses inside a DOI (`10.1016/S0140-6736(20)30183-5`), so two Lancet-style DOIs no longer compare equal.
- `check_note.py` matches a DOI inside a publisher URL (bioRxiv `v1`/`v1.full`, OUP path, `?query`) against the bare DOI in the log.
- `check_note.py` reads ids on wrapped reference lines, old-style and `arxiv.org/abs/` arXiv ids, `PMID=` and PMID lists, and ignores backticks, bold and quotes around an id.
- README: `handoff-resume` is no longer called the only skill with hooks, since `iterate` registers `hooks/loop_guard.py`.
- `tree.py`: `find_receipts` stops at the repository root (the first folder with `.git` or `.mycelium-extra`), so `run NODE --receipt N` no longer reads another project's receipts file and records a false `failed`.
- Loop guard: a wrapper (`timeout`, `env`, `time`, `srun`, ...) followed by a `$NAME` word or a `( ... )` subshell no longer crashes the hook and lets the call through. An error inside the hook now goes to stderr, and under `loops: block` it denies a command that holds a git call or the fixed run command.
- Loop guard: `git checkout -` and `git switch -` are read from the checkouts earlier in the same command, `declare -x` and `typeset -x` count as `export`, and exports, assignments and `set -a` stay inside a `( ... )` subshell. The remaining limits are listed in the iterate reference page.
- Loop guard: the Stop hook marks an evaluator file as too big only when it had the whole hashing budget to itself, so a file cut off after an earlier one is hashed first at the next Stop. The unhashed-files note is keyed on the tree and evaluator state, so one state blocks once.
- `tree.py`: `find_receipts` now follows the gate's root rule (the nearest folder with `.mycelium-extra/gate.json`) and reads receipts there only. With no gate root, `run NODE --receipt N` fails and names the folder searched. This replaces the 0.36.1 stop at `.git`, which hid the gate's receipts in a nested repo or a non-git workspace.
- `check_note.py`: ids in references and in the log go through one cleaning step (Markdown marks, quotes, braces, query, fragment, trailing slash and punctuation) before they are read. A bioRxiv or medRxiv version is stripped for any DOI prefix, `PubMed ID` and PubMed URLs count, a PMID list ends at a date or a short number, and a URL DOI matches a logged DOI only exactly or with a publisher suffix listed in `lit-policy.md`.
- Loop guard: `git reset` on a frozen branch is denied only when it moves the branch. `reset HEAD~1 -- f`, `reset HEAD~1 f`, `reset -p`, `reset --hard exp/a` and `reset --hard @` pass again.
- Loop guard: HEAD is tracked per repository, so `git checkout exp/a && cd sub && git commit` and `git -C sub checkout exp/a && git commit` are denied. A git alias of `checkout` or `switch`, a `$VAR` set earlier in the command and `git switch -` (the previous branch) are followed too.
- Loop guard: `SEED=2; export SEED; python code/run.py` and `set -a; SEED=2; python code/run.py` are denied, because the variable reaches the run.
- Loop guard: the Stop hook hashes evaluator files for at most half of its budget, so a method run's stop-check is no longer starved by a big file. A file it cannot hash in that time is remembered by size and mtime and skipped at no cost at later Stops. Limit: a file changed with the same size and mtime is silent at Stop; `tree.py check-evaluator` still exits 3.
- `check_note.py`: a PMID list continues only with a labelled `PMID n` or a bare number of 7 to 9 digits, so `PMID 31178118 2019`, `PMID 31178118, 12 co-authors` and a log line `kept PMID 31178118, 10 results` no longer add phantom PMIDs or hide a missing year. `has_version` strips only the labelled PMID.
- `check_note.py`: a DOI taken from a publisher URL matches a logged DOI only when it adds a path segment (`.../gkaa1100/6012345`) or a file extension (`.full.pdf`). `10.1002/abc.123.456`, `abcv2` and `...30183-5` no longer match a logged shorter DOI, and `--ids` prints the logged DOI for the OUP form.
- `check_note.py`: a bioRxiv or medRxiv URL ending in `vN` inside parentheses or a Markdown link loses its version, so a correctly logged DOI passes.

## [0.36.0] - 2026-11-18

### Added

- `research-note`: `references/lit-policy.md`, a paper retrieval policy for the note agent. It rates difficulty to set 0, 1 or 2 follow-up rounds, uses one date window for every call, dedupes by id then DOI then normalised title, ranks 5 to 15 candidates and reads 3 to 5, quotes only text it read and never invents an id. The backends are the PubMed, bioRxiv and Consensus MCP tools. The note agent runs the searches itself. The date window is the user's choice, and `none` is allowed. Idea from OpenResearch orx-lit-review (MIT, alphaXiv).
- `research-note`: notes end with a `## Retrieval log`. When a log exists, `check_note.py` fails a note whose cited DOI, PMID or arXiv id is not in the log, whose log has no `Window:` line, or whose log comes before `## References`. A note with no log gets a warning and still passes, as in 0.32.1.
- `reflect`: a user-invoked skill that reads a work stretch (conversation, `logs/decisions.tsv`, the `tree.jsonl` summary, existing learnings), proposes learnings and skill edits, and records the accepted learnings in `.living/learnings.md` after you confirm. It edits no skill and never writes conventions. Idea from pstack `reflect` (MIT, cursor/plugins).
- `hooks/confirm_write.py`: `reflect` is a new `--kind`.

### Changed

- `research-note`: a PMID counts as logged only when the log writes `PMID <number>`. A bare number, such as a DOI suffix, no longer matches.

### Fixed

- `loop_guard.py`: the Stop handler has a 7 s total budget (the hook timeout is 10 s). Tusoskill runs not checked in time are named in the message. A tusoskill run is checked once per state of its `state/` folder, so an unchanged run is not rerun at every Stop. A check that times out is recorded too, so it costs the budget once per state, and the message says to run it by hand.
- `loop_guard.py`: two trees that share a run command no longer repeat the same deny sentence.
- `research-note`: a note with no `## Retrieval log` gets a warning instead of a failure, so 0.32.1 notes still pass.
- `package-loop`: `check_summary.py` writes `ruff: 1 error`, not `1 errors`.
- docs: `gate-json.md`, the reference index and `state-files.md` count 19 keys, matching the table.

## [0.35.0] - 2026-11-18

Method mode for the research loop, and a bridge to the tusoskill skill.

### Added

- **iterate:** `--mode method`. The root takes an iteration floor and a benchmark card as plan rows you approve; neither has a default. Ideas from tusoskill (no licence line), rewritten with no copied code or text: a hash-frozen evaluator, a baseline and a sanity node before candidates count, and a floor that stops the loop. tusoskill's floor of 50 is shown as one sourced option.
- **iterate:** `tree.py freeze-evaluator` writes SHA-256 hashes of the card and the protected files; `check-evaluator` compares them (exit 0 match, 3 changed or missing, 2 no tree). `add --kind baseline|sanity|candidate`. No node runs before the freeze, and a run or answer is refused while a hashed file differs. Only answered candidates count toward the floor.
- **iterate:** optional arena step. `plan --rubric` fixes the rubric before sibling candidates run, and `tree.py arena A B --winner A` records the comparison. Idea from pstack's `arena` (MIT, cursor/plugins).
- **hooks:** `hooks/loop_guard.py` refuses (`block`) or notes (`warn`) a Write, Edit, MultiEdit, NotebookEdit, apply_patch (Codex), or OpenCode edit, write or patch call on a hashed evaluator file, and reports a changed evaluator at turn end. Wired in `hooks/hooks.json`, `hooks/codex.json` and `opencode/index.js`.
- **hooks:** tusoskill bridge. When the repo holds a `state/state.json` of tusoskill's shape, the guard's Stop check runs that skill's own `biomni_method_state.py stop-check` (path overridable with `MYCELIUM_TUSOSKILL_SCRIPT`) and blocks while it exits 3. It is silent when the script is absent. The message names `record-blocker --kind user` as the escape, to run only when the user says to stop. No tusoskill file is copied.
- **iterate:** a frozen folder skips `__pycache__` and `.pyc` files, and `check-evaluator` reports a file added to a frozen folder as `added` (exit 3).
- **tests:** `tests/fixtures/tusoskill/` holds a state file and a stub script for the bridge tests.

## [0.34.0] - 2026-11-18

Ideas from the pstack plugin (MIT, `cursor/plugins`; see the `Idea from` lines in each skill), adapted to the plan gate.

### Added

- **package-loop:** a user-invoked skill that is `iterate` with a package check as the readout. The run command, the readout, which NOTEs count as failures, the repair cap and the stop rule are `user` plan rows. Each node is one verifiable unit that ends green; a blast-radius step runs before a release. Ideas from pstack (MIT): sequence-verifiable-units, test-behavior-not-implementation, blast-radius.
- **package-loop:** `scripts/check_summary.py` turns `R CMD check` and `devtools::check()` output (ERROR, WARNING, NOTE counts), the pytest summary line and the `ruff check` summary into one readout line for `tree.py run --readout-value`. `--notes` lists NOTE headings; `--exit-code` exits 1 only for an ERROR, a failed test or a ruff finding. Tested on saved outputs.

### Changed

- **harden:** a correct ladder runs before a test is written: structure, types, a lint whose message names the fix, a test, then docs, taking the highest level that works. Idea from pstack (MIT): correct.

## [0.33.0] - 2026-11-18

A research loop: a tree of experiments on one fixed command.

### Added

- **iterate:** user-invoked skill. Each variant is a git branch `exp/<slug>`, frozen once a run answers it and repaired in place up to a cap. The run command, readout, repair cap and stop rule are plan rows you approve; none has a default. Ideas from OpenResearch (MIT, alphaXiv): the experiment tree, the fixed command, the repair cap, the stop rule, reading results from logs, and one line per node each turn.
- **iterate:** `scripts/tree.py` keeps an append-only log, `plans/tree.jsonl` (`add`, `plan`, `run`, `answer`, `repair`, `stop`), and answers `status`, `summary`, `frozen` and `stop-check` (exit 0 when the stop rule is met or a stop is recorded, 3 when not, 2 with no tree). A run cites a line of `.mycelium-extra/receipts.jsonl`.
- **hooks:** `hooks/loop_guard.py`, off unless `gate.json` sets `"loops": "warn"` or `"block"`. It works with the gate on or off and leaves `hooks/gate.py` alone. It refuses or notes a `git commit` on a frozen `exp/*` branch and the fixed run command run behind an env var, and blocks the end of a turn once while the tree's stop rule is not met. Registered in `hooks/hooks.json`, `hooks/codex.json` and `opencode/index.js`.
- **init:** `loops` is a `gate.json` key that `--diagnose` checks.

### Changed

- **glossary:** `ITERATIONS.md` points to the tree for loops that have a metric and a fixed command.
- **ask-extra:** the router table lists `iterate` under "I am exploring".

## [0.32.1] - 2026-11-17

Fixes from a review of 0.32.0.

### Fixed

- **verify (F1):** the plan-evidence allowlist now needs the read-only git subcommand first, refuses `>` redirection hidden in operators like `>&2x`, bundled or prefix-spelled writer flags, and accepts a quoted `">"` as an argument.
- **verify (F2):** the decision log check ignores rows stamped before approval and counts them as info; an unparsable stamp is a gap.
- **verify (F3):** a decision row finds its plan row by ID when the plan has an ID column, else by position; a duplicate or missing ID is a gap.
- **gate (F4):** a repeated gate error is still written to the journal; only the shown message is deduped. `on_error deny` still denies every call.
- **verify (F5):** one info line lists user and inherited plan rows with no decision row, and says verify cannot tell which are impactful.
- **verify (F6):** reproduce lines keep a `|` inside the command, so pipelines parse and run.
- **verify (F7):** a quoted `">"` in an evidence command is no longer read as a redirection.
- **verify (F8):** output grading skips `logs/decisions.tsv`, so a log written after approval is not a gap.
- **verify (F9):** knob detection accepts single-letter, digit and annotated names, R `10L` values, and path-like values by shape; plan coverage by number only counts Choice cells of rows that name the script.
- **verify (F10):** an explain row whose third cell starts with `inconclusive` is its own info verdict.
- **verify (F11):** an explain figure must be an image or PDF file inside the repository, else a gap names why.
- **verify (F12):** reproduce says how many findings past the 40-entry cap were not run, and has a 300 s total time budget.
- **analysis-report (F13):** the verify record lines print the analysis folder path, count across all blocks and name malformed lines.
- **verify (F14):** the premise-stop line no longer claims a shared cause or a plan due date it cannot see.
- **gate (F15):** the seen file is keyed by session, capped at 40 stamps and written atomically.
- **verify (verifier pass):** the allowlist refuses an unquoted brace (`git log {--output=o,}` expands to a writer flag), checks git's `-O` and `--output` like the other writer flags (bundled `-nO'cmd'`, attached `-Ocmd`, abbreviated `--open-f=`), and refuses `rg --hostname-bin`.
- **verify (verifier pass):** a knob name matches a plan Choice only as a whole word, so `K` is no longer named by "knockout".
- **verify (verifier pass):** decision rows number only the step table (a header with Step or Choice); a Gate|Value table no longer shifts the positions.
- **verify (verifier pass):** a reproduce command keeps `||`; an explain figure named `inconclusive_pca.png` is checked as a figure; repeated gate errors of one kind and session are one gap with a count.
- **analysis-report (verifier pass):** a reproduce line counts as well formed by the same rule verify uses.

## [0.32.0] - 2026-11-17

Closer integration with lucid-coder and lucid-writer.

### Added

- **verify:** `knobs SCRIPT [SCRIPT ...]` lists the top-level `UPPER_SNAKE` values of R or Python scripts (the parameter block lucid-coder's house style keeps after the header). `report` adds one info line per planned script for a knob that no plan Choice names. Not enforced.
- **grill:** an existing script's impactful knobs become `inherited:` plan rows for the user's one-line confirm.
- **analysis-report:** the scan prints info lines for the decision log and for `<!-- reproduce -->` and `<!-- explain -->` blocks, and the skill says how the report uses them (Methods from the log, only reproduced findings in Key Findings).
- **docs:** `installation.md` lists nine lucid-coder integration points and the lucid-writer marker rows for `unreproduced`, `inconclusive` and `explain` factors.
- **tests:** `test_lucid_writer_contract.py` pins the decision-log columns and the new block names.

## [0.31.0] - 2026-11-16

Ideas from the pstack plugin (`cursor/plugins`), read in full and adapted to the plan gate.

### Changed

- **gate hooks:** a broken gate (for example an unreadable `gate.json`) logs and shows each error once per event kind, session and hour, not on every Pre/Post/Stop/Prompt call. The memory is `.mycelium-extra/gate-errors.seen.json`. A first error is still logged, `on_error: deny` still blocks every tool call, and an error with no session id is never treated as a repeat.

### Added

- **verify:** `## Decisions`: the run's decision log (`<analysis>/logs/decisions.tsv`) is checked against the plan. A row with no plan row blocks, a row linked to a `default:` row is info, a missing log is a gap when the plan has a `user` or `inherited:` row. Format in `skills/grill/references/decision-log.md`; `skills/verify/scripts/decision_log.py` appends a row.
- **verify:** `reproduce --analysis-dir DIR`: each `<!-- reproduce -->` line (finding, read-only command, expected output, intent) runs twice through the plan-evidence allowlist. Findings are `reproduced`, `unreproduced` (dropped, with the reason) or `inconclusive`. Read-only; nothing is fixed.
- **verify:** `## Explain the number`: each `<!-- explain -->` line cites a figure per limiting factor; a cited file that is missing is a gap.
- **verify:** an info line when a step has two failed attempts, naming the premise stop.
- **plot-first:** a new "Explain the number" section. Existing rules are unchanged.
- **grill:** the premise stop (two failed fixes sharing one premise: write the premise, propose one read-only test, ask one question; an unplanned impactful choice with no default); an arbiter and a decision-changing result for each headline estimate.
- **diagnose-result:** restate the problem before reading the user's theory of the cause; the same premise stop.
- **plan-review:** an optional post-run Attention review of the decision log and verify report, with the same packet checks and consent.

## [0.30.0] - 2026-11-13

### Changed

- **internals:** `hooks/gate.py` and `skills/verify/scripts/verify.py` are split into smaller modules: `hooks/shellwords.py`, `hooks/plantable.py` and `skills/verify/scripts/records.py`. Behaviour is unchanged; the gate-diff check still reports the same 78 intentional differences. The new modules use only the standard library.

### Added

- **check-first:** user-invoked skill that writes the check that would catch a wrong result before the analysis code, one step at a time, with the expected value taken from outside the code. Includes a red/green example.
- **diagnose-result:** user-invoked skill for a result that looks wrong, unstable or slow, or a step that fails: build a feedback loop, rank hypotheses, probe one at a time. Includes `scripts/diff_tables.py`.
- **improve-structure:** user-invoked, read-only skill that reviews how an analysis folder or lab repo is organised, shows up to five candidates and hands the pick to `grill`. Includes `scripts/scan_structure.py`.
- **glossary:** user-invoked skill that fixes the terms of one analysis in `GLOSSARY.md` and logs exploratory loops in `ITERATIONS.md`. Includes a read-only drift check, `scripts/check_terms.py`.
- **prototype-analysis:** user-invoked skill that builds a throwaway prototype answering one analytic question, then records the verdict.
- **research-note:** user-invoked skill that sends a sourced question to a background agent that writes one cited note. Includes `scripts/check_note.py`.
- **analysis-map:** user-invoked skill that charts a program too big for one session as decision tickets and resolves them one at a time. Includes `scripts/map_status.py`.
- **setup-wizard:** user-invoked skill that generates a bash wizard for cluster setup steps only you can do.
- **re-pitch:** user-invoked skill that rewrites the last message in short plain sentences without weakening a claim.
- **skill-style:** user-invoked reference and read-only audit for documents agents read. Includes `scripts/skill_audit.py`.
- **ask-extra:** user-invoked skill that names the skills that fit your situation. Its router table is generated by `scripts/make_router_table.py`.
- **handoff-resume:** user-invoked skill that writes the handoff, arms a marker and makes the next session read `HANDOFF.md` first. New `hooks/resume_run.py` and three new entries in `hooks/hooks.json`: `Stop`, `UserPromptSubmit` and `PostToolUse`. Codex and OpenCode have no resume hook.
- **handoff:** gains a Suggested skills section, redaction of secrets and personal identifiers before writing, and `handoff bg`, which prints a `claude --bg` command for you to run.
- **credits:** Adapted from Matt Pocock's skills (MIT, Copyright (c) 2026 Matt Pocock): `tdd`, `diagnosing-bugs`, `improve-codebase-architecture`, `grill-with-docs`, `prototype`, `research`, `wayfinder`, `chief-of-staff`, `wizard`, `wait-what`, `writing-for-agents`, `ask-matt`, `handoff` and `claude-handoff`.

## [0.29.0] - 2026-11-13

### Added

- **verify:** `verify crate <hash> --analysis-dir DIR` writes `provenance/crate-<hash>/ro-crate-metadata.json`, a Process Run RO-Crate (RO-Crate 1.3, Process Run Crate 0.6) built from the saved evidence bundle. It holds one run action per script run, with the script and its hash as instrument, the pinned inputs as objects and the outputs with size and SHA-256 as results. An output with no established producer stays in the crate as an explicit gap. It is a record write, so it asks first like `write`. Stdlib JSON-LD writer, no new dependency. Pinned versions and sources: `skills/verify/references/crate.md`.
- **grill:** an optional secondary-data block in `references/brief-format.md`, `scientific-conventions.md` and the `new-analysis` PLAN template. It is a comment block, so the plan table and the gate parse as before. It records prior exposure, target population, the estimand, what would change the interpretation, and sensitivity and supplementary analyses under separate labels. `verify` prints the block in its report when present, as written and not checked.
- **docs:** `docs/five-safes.md` maps the digest-bound `send packet` consent to the Five Safes idea of a separate disclosure decision. It states that access and export enforcement belong to the host or Trusted Research Environment, and why no hash chain is built.

## [0.28.0] - 2026-11-13

### Added

- **verify:** recipe R5, "paired donor-level pseudobulk contrast", in `docs/validation-recipes.md`. The fitting script calls `extract_design.R` or `extract_design.py` (in `tests/fixtures/sc-conventions/`) after the fit. They write the design matrix, the contrast and the sample-table hash the fit used (`mycelium-extra.fit_design.v1`). `method_fidelity.py` compares them with the approved `mycelium-extra.design_expectations.v1`: the contrast must match, sign included, be estimable, and not be aliased with batch. A fit output with no design gives exit `3` (a gap), never a pass. Four hand-written fixtures give pass, block (reversed), block (confounded with batch) and gap. `tests/test_method_fidelity.py` runs them through `verify.judge_check` and fits a small limma model when `Rscript` is available.
- **gate:** `planning_line` (default `true`) in `gate.json`. In a repository with `.living/`, approving a plan changes the analysis doc's single `**Planning**: pending` line to `**Planning**: discussed ...`, so Mycelium's `analyze` does not offer a second planning discussion. It edits only Extra's own analysis doc, never a Mycelium file, and stays silent on any failure.
- **where:** an analysis may be a folder with `scripts/` or with its own `<NAME>.md` (Mycelium's habit), so `where all` lists them. `where all` shows the `ANALYSIS_MANIFEST.md` status word. `analysis_paths.manifest_status` reads it in the prose and YAML forms. Watch-out lines name loose files next to `outputs/.layout`, a `scripts/` folder next to `code/`, and `numbers.json` keys whose script no longer exists.
- **where:** `where_mycelium` (default `false`) in `gate.json`. When `true`, LATER also lists open items of `todo/TODO_REGISTRY.md` that name the analysis and F-IDs from `FINDINGS_REGISTRY.md`. No topic file and no `decisions.md` is read.
- **new-analysis:** `--wrapper=NN_name:skill-name` adds `code/NN_name.sh`, a stub that calls a pipeline skill from inside the repository (the gate ignores scripts under the plugin root). `grill`'s `references/run-plans.md` names the pattern.
- **new-analysis:** when an active lucid-coder learned rule of kind `fig.theme` holds a `theme_set(...)` call, `theme.R` or `theme.py` uses it and the script prints which rule. Without one, the `theme_pubr(base_size = 8)` fallback stays and the script says why. The lookup fails open.
- **verify:** info lines only. Active lucid-coder learned rules that apply; `formatter: N files would change` when `air.toml` or `ruff.toml` and the tool exist; a causal or mechanism verb in a Key Findings bullet (once per bullet); `numbers.json` keys whose script is gone; a plan's "Decisions to record" bullet or plan hash missing from `.living/decisions.md`.
- **run.sh:** logs `numbers.json changed` when a run changes `outputs/numbers.json` and nothing else.
- **analysis-report:** loads `lucid-writer` when installed, adds a `<!-- claims -->` block, and runs `verify report <hash> --claims ... --resolve-citations` before hand-off. It embeds report figures as PNG and adds a scripted export step when only PDFs exist. The auditor agent is offered only on request.
- **grill:** with `contracts/<analysis>.yaml` from lucid-coder, grill runs `contract.js asks`, `data-contract-check` takes `contract.js mycelium --table`, and the brief cites `contract.js status` under Evidence.
- **tests:** `tests/test_mycelium_detector.py` asks Mycelium's own run detector (installed copy, or `MYCELIUM_UPSTREAM`) which command forms open its post-action cycle. `tests/test_lucid_writer_contract.py` pins the file names and columns lucid-writer reads. `hooks/tests/test_gate_mycelium.py` covers the post-run notice and the planning line.
- **docs:** "With lucid-writer" and "With Mycelium" sections in `docs/installation.md`, with the marker mapping and the deliverable versus record table.

### Changed

- **hooks, skills:** skill and doc helper calls run `<plugin>/hooks/mxpy ...` instead of `sh <plugin>/hooks/py.sh ...`. Mycelium 0.9.3 reads `sh <file>.sh` as a shell runner and opened its post-action cycle on every helper call; the extensionless `mxpy` is ignored (`tests/test_mycelium_detector.py`). `mxpy` holds the interpreter choice; `py.sh` delegates to it, so hook registrations are unchanged. The gate reads `mxpy`, with or without `sh`, as `python3` (`hooks/tests/test_gate.py`, `hooks/tests/test_mxpy.py`).
- **gate:** after `bash run.sh`, `snakemake` and `sbatch`, the post-run notice no longer says Mycelium's post-action protocol "did not fire". Mycelium has detected these runners since 0.8.2. For `sbatch` the notice says to follow the protocol once the job has finished. The tested range is Mycelium 0.9.x. The `gate_diff` oracle is unchanged: no fixed or fuzz case reaches the changed text.
- **new-analysis:** every stub opens with Purpose, Run, Inputs and Outputs, a `# Parameters ---` block and 80-column dividers, and writes session info last.
- **new-analysis, init:** a pixi repository set up by `/lucid-coder:align` (only `manager`, `name`, `prefix`) now resolves `<prefix>/bin/Rscript` and `<prefix>/bin/python`. `gate_init --diagnose` reads only the `env:` block and no longer reports a false problem; scilintr falls back from `tools.json` to `env`.
- **docs:** the `Open with Mycelium` item of roadmap 18 is closed. The `CHANGES.md` example in `docs/concepts/analysis-layout.md` shows `code changed:`, as `run.sh` writes it. `skills/plot-first/SKILL.md` puts `unsupported: no inspected figure` before the fact tag and no longer contradicts itself.

## [0.27.0] - 2026-11-13

### Added

- **tests:** `tests/e2e_real.py`, an opt-in smoke test that runs a scaffolded analysis with real Snakemake, Rscript, Python and Quarto in a temporary git repository. A missing tool is a failure, not a skip. Tools come from `MX_RSCRIPT`, `MX_SNAKEMAKE`, `MX_QUARTO` and `MX_PYTHON`. It checks step folders, `logs/CHANGES.md` entries, dry runs, a failing step, `where`, `verify runs` and `analysis_report`. Fixtures are in `tests/fixtures/smoke/`. CI does not run it.
- **tests:** `tests/run_suite.py` runs the CI test files in parallel, longest shard first, and splits `test_gate.py` and `test_verify.py` by `TestCase` class. It has stages `unit`, `ablate`, `audit`, `links`, `gate-diff` and `all`, plus `--only`, `--list` and `-j`. Timings go to `tests/.suite_timings.json` (ignored by git).
- **layout:** the scaffold writes `outputs/.layout` (`layout: steps`, `version: 1`). With a valid marker the resolver reads the analysis as `steps` before the first step folder exists. An unreadable or unknown marker is ignored; no marker changes nothing. `analysis_paths.step_dirs` is now the one list of step folders, used by `verify` and `analysis-report`, which now also reads `outputs/panels/`.
- **gate:** two optional `gate.json` keys. `scan_seconds` (default 5, capped at 8) sets the time limit for reading `approvals/`. `scan_mtime_filter` (default `false`) skips approval files older than `approval_hours` plus one day.
- **new-analysis:** `--migrate --dest=<analysis>` moves a run-folder analysis (a `Snakefile` with `RUN`, `OUT` and `BASE`, results in `outputs/run_*`) to step folders. It writes `Snakefile.new`, `run.sh.new`, `run.sbatch.new`, `_quarto.yml.new` and `MIGRATE.md` next to the originals and prints a diff. Paths it cannot map keep a `# MIGRATE: check` comment, and `MIGRATE.md` lists every cross-step read in `code/` as a `file:line` checklist. `--apply` renames each original to `*.pre-0.27` under the scaffold's lock. `--seed=step=run,...` copies each step's declared outputs from the named run, writes `outputs/.layout` and logs a `migrated` entry. It never edits `code/` or deletes a run folder.
- **where:** the card shows whether the analysis was verified since it last changed: `Verified <ago>`, `Changed since verify: code|outputs|log, <ago>`, `Verify was interrupted`, `Never verified` or `Verify record unreadable`. It reads the last row of the analysis's own `provenance/PROVENANCE.md` and `provenance/.transactions/pending.json`, and compares at the minute, so the same minute counts as verified. DO NEXT suggests `/mycelium-extra:verify` only when the record is changed, interrupted or missing.

### Changed

- **gate:** a hook call reads `approvals/` once and reuses the result; any approval write clears it. `focus status` makes one scan, not three. The time limit now covers the folder listing, and the timeout message gives the file count, the seconds used and the command that moves old approvals aside. The `gate_diff` oracle is unchanged.

### Fixed

- **run.sh, Snakefile:** a rerun after a failed step could exit 0 and log `ok` with that step's outputs missing, because `rule all` asked only for the last step's outputs and Snakemake saw nothing to do. `rule all` now also asks for the outputs of every step.
- **run.sh:** `outputs/panels/` is now in the list of rewritten folders in the log entry.
- **where:** a script with no Snakefile rule naming `outputs/<stem>/` (for example `12b_scar-thinned`, whose results sit in another folder) gets no mark, so it no longer shows `not run` for ever.

## [0.26.0] - 2026-11-12

### Added

- **where:** type `where` for a short card on one analysis: aim, where it stands, what to do next, the approach as a checklist, later items and things to watch. `where short` gives the name and five lines, and `where all` one line per analysis. The gate answers it (gate on; on OpenCode the reply still goes to the model); `/mycelium-extra:where` runs the same code. Walks stop at about 1.5 s or 5000 files per analysis and say so; a card that cannot be built is blocked with a one-line error. Every fact comes from files (`code/`, `outputs/<step>/`, `logs/CHANGES.md`, `plans/TRACKER.md`, the analysis doc). The full card is saved to `.mycelium-extra/now/<analysis>.md`; nothing is written into the analysis folder.

## [0.25.1] - 2026-11-12

### Fixed

- **resolver:** a scaffold whose steps wrote only an `.rds` and `logs/` was read as `flat`. A step folder now counts when it holds `logs/`, `figures/`, `source_data/` or `tables/`, and `outputs/panels/` is gathered too. A data folder such as `10x_counts/` is still no step.
- **run.sh:** a short flag with an `n` in it (such as `-Rstep01_scan`) was taken for a dry run and not logged; the match is now exact (`-n`, `-pn`, `-nr` and the like). Runs take a `flock` on `logs/.run.lock` for the hashes and the log. A new untracked script now marks the entry `dirty`.
- **new-analysis:** manuscript panels write to `outputs/panels/`, not into the last step's folder. `save_panel(p, dir, stem)` names its argument `dir`. The `reports/README.md` column is `From outputs`.
- **grill:** the brief writes `(overwrite)` for a step folder itself and asks only for other existing paths.

## [0.25.0] - 2026-11-12

### Changed

- **analysis layout:** each script owns one folder, `outputs/<script stem>/`, and a rerun overwrites it. Old outputs are not kept. New analyses have no `run_<date>_<slug>` folders, no slug, no `RUN.txt` and no `_vNN`. This supersedes decision 1 of the layout plan (a run is never overwritten) at the user's request; see `docs/roadmap/18-analysis-layout.md`.
- **new-analysis:** `run.sh` and `run.sbatch` take no slug and refuse nothing. A qmd step renders its HTML into its own folder, `outputs/<stem>/<stem>.html`, not `reports/site/`. Notebooks, qmd pages and figure scripts get `STEP_DIR` (the step's folder) and `OUTPUTS` (the `outputs/` root). `RUN_DIR` is retired for new analyses.
- **resolver:** `hooks/analysis_paths.py` has a layout `steps` and reads `figures/`, `source_data/` and `tables/` over all step folders. `change_log` and `last_change` read `logs/CHANGES.md`. Layouts `run_<date>` and `flat` are still read unchanged, and existing run folders stay in place.
- **verify, analysis-report, track-changes, plot-first, handoff, grill:** each reads the step folders and the newest `logs/CHANGES.md` entry. A steps layout needs no `RUN.txt`.
- **docs:** the layout contract has a new tree and rules 1, 2 and 4, a `logs/CHANGES.md` section and a "Legacy run folders" section for `RUN.txt`.

### Added

- **new-analysis:** `run.sh` appends one entry per real run to `logs/CHANGES.md` (heading `## <YYYY-MM-DD HH:MM> <git short hash>[ dirty] <ok|failed>`). It lists each `code/` file whose sha256 changed since `logs/.code-hashes.tsv` and each step folder written. A dry run logs nothing.

## [0.24.1] - 2026-11-08

### Changed

- **grill:** an impactful choice (one whose plausible alternative would change a headline estimate, a ranking, a selected feature or a conclusion) is never a `default`. It is `user`, `inherited: <path>` (a choice an earlier stage made, confirmed by the user in one line) or `repo:` for a closed repository decision. The confirmation table and `inherited:` confirms do not count toward the five-question cap, and an unplanned impactful choice during a run stops the run for a question.
- **plan-review, hooks:** `inherited:` is a known Source. `default_reasons` ends a default's reason at it, and the approval card marks an `inherited:` row with `*` and lists it under "To confirm" (the card line was "Defaults to confirm"; the `*` legend now reads "a default or inherited choice").
- **new-analysis:** the `PLAN.md` row placeholder lists `inherited:`.

### Fixed

- **hooks:** a watchdog in `gate_run.py` answers before the host timeout (prompt and tool 8 s, post 17 s, stop 27 s). It fails open, or denies a tool call when `on_error` is `deny`. A FIFO named under `Inputs:` no longer hangs the Stop hook, because `sha256_file` skips anything that is not a regular file.
- **hooks:** `lint_before_stop` blocks at most twice in a row per session, for hosts that send no `stop_hook_active`. `on_stop` writes `pending/<session>.json` under a lock, so parallel stops no longer drop each other's plan.
- **hooks:** a deleted working folder no longer crashes `gate_run.py`, and `py.sh` ignores a missing `MYCELIUM_EXTRA_PYTHON` in hook mode instead of exiting 126 or 127 on every call.
- **tests:** `hooks/tests/test_hook_limits.py`.

## [0.24.0] - 2026-11-04

### Added

- **layout:** one analysis layout for every skill, written once in `docs/concepts/analysis-layout.md`. A run is a folder, `outputs/run_<date>_<slug>/`, and `outputs/current` is the only link. Each run has a `RUN.txt` with `run`, `kind`, `status`, `why` and `plan`. A resolver in `hooks/analysis_paths.py` finds the run, its figures, tables and `numbers.json`, and names a flat `outputs/` as `flat`.
- **new-analysis:** the scaffold writes `code/theme.R` and `code/theme.py` (`theme_pubr(base_size = 8)`, a palette keyed by label), `reports/README.md` and `data/SOURCES.md`.
- **analysis-report, verify:** the analysis `README.md` Outputs table is the index of reports, verify records; skills append rows.
- **docs:** a roadmap tracker, `docs/roadmap/18-analysis-layout.md`, and host rows in `docs/installation.md` for `analysis-report artifact`, `explore` and `--session`, and `handoff test`.

### Changed

- **new-analysis:** `run.sh <slug>` is now required, and the Snakefile needs `--config run=`. This applies to new scaffolds only; existing folders keep their files. The default steps are renamed to `01_prepare.R, 02_fit.R, 03_show.R`; the `.py` and `.ipynb` defaults are gone.
- **verify:** `verify runs` reports a `kind` outside analysis | figures | scratch as a gap, and lists no runs for a flat `outputs/`.
- **analysis-report:** `artifact_check` splits comma lists before the number check.
- **track-changes:** the viewer filter labels now read Gap and Pass. A run status change `running` to `done` or `failed` to `running` is `routine`; every other change stays `attention`.
- **grill:** the Outputs line names `outputs/run_<date>_<slug>/` for a Snakemake or `run.sh` step, so `verify` can hash what the run writes. At a conflict between decisions it points to `decision-status`; at `READY` it offers `plan-review` once for scientific plans.
- **questionnaire:** a recipient's answer is tagged `[human-stated: <role>]`; the bare `[human-stated]` stays for the user's own words. Grill's brief format accepts both.
- **status words:** pages a person reads say `pass`, `gap`, `fail`, `stale` and `not verified`; `verify` keeps its machine words.
- **verify, track-changes:** each points to the other for the question it does not answer.
- **docs:** `idea` (model-invocable) and `idea-triage` (user only) have separate rows; the walkthrough shows the run folder.

## [0.23.0] - 2026-11-04

### Added

- **DESIGN.md** at the repository root: one colour and type token set, light and dark, for every page the plugin writes. The track-changes viewer, a new Quarto report theme (`reports/report.scss`, `report-dark.scss`, written beside each report and never replaced) and the docs figure script take their colours from it; `tests/test_design_tokens.py` fails when a copy drifts.
- **handoff:** `handoff test` has a fresh reader try `HANDOFF.md`, or a filled report, from a staged copy of the file and what it points to, and lists the gaps. Handoff and analysis-report end with a one-line offer; the test never runs unasked. It is an instruction to the reader, not a sandbox. The State block gains `Assumed, not run`; each open item carries `lean (not a decision)`.
- **analysis-report:** `analysis-report artifact <folder>` builds a one-off evaluation page from the filled report (answer first, each question with its figure, open items, methods folded), written to `.mycelium-extra/artifacts/<name>.html`. `scripts/artifact_check.py` checks the page contract, the banner (run, plan hash, report hash, "evaluation copy") and that every number on the page is in the report or `numbers.json`. Publishing asks first, every time, and runs in Claude Code only. The Quarto report stays the record.
- **tests:** `tests/slop_lint.py`, a static lint of generated HTML (gradients, shadows, emoji markers, web fonts, colours outside the tokens, a status with no word), with 16 rules credited to taste-skill, hallmark and DESIGN.md.

### Changed

- **track-changes:** the viewer shows every state as a word in a tinted pill (review rows, journal events, stale pins, failed checks). Empty reviews and zero-record journals say nothing was recorded instead of "no concerns". Long paths wrap; the detail view shows the full path. Keyboard tabs, visible focus, a `<main>` landmark, a live region for the copy result, and control borders at 3:1. The audit with its 30 findings is in `skills/track-changes/AUDIT-2026-11.md`. The example pages are regenerated; the PNG screenshots are not.
- **docs:** the 36 hand-written diagrams are restyled from the tokens, with dark mode kept and no node removed; the diagram-design profile is committed at `docs/design/diagram-profile.md`.
- **docs:** the website is three pages: Start here, a walkthrough of one analysis on the simulated vaccine fixture, and a commands page. Every page shows plots generated from that analysis by `docs/scenario/make_figures.py` (standard library only), which replays the real gate and `verify`. The Documentation build regenerates them and fails if the committed figures are stale; `tests/test_docs_figures.py` checks the same. The other pages stay in the repository and are linked from GitHub.

## [0.22.3] - 2026-11-03

### Changed

- **gate:** a bare `approve` approves the plan card shown last, even when older cards still wait. It approves nothing only when that card is already approved, invalid or not prepared. The checkpoint takes `approve <number>`. Cards and gate messages now lead with `approve`; `approve plan <hash>` still works and picks an older card.

## [0.22.2] - 2026-11-02

### Changed

- **new-analysis:** a new section 2 settles the aim before anything is written. The agent asks for the aim in your own words and shows a tidier restatement beside them. It checks the aim's assumptions by reading the repository (prior analyses, named data, overloaded terms), asks at most three questions, and waits for you to confirm. The Purpose keeps your words tagged `[human-stated]` beside the confirmed aim.
- **grill:** section 0 quotes the user's words from the target analysis doc's Purpose instead of asking again.
- **new-analysis:** the aim step also asks for the hoped-for claim, so grill has both. A step whose neighbour is another language hands off a `.tsv`; a notebook step writes a real `outputs/NN_*` table. Scaffolds add `logs/.gitkeep` and `outputs/.gitkeep`.

### Fixed

Found by a stress test of 0.22.1 (40 findings across five areas).

- **gate:** a `goal_status` line left by an earlier `/goal` no longer ends a new pause; the pause records where the transcript ended. Codex and OpenCode start no `/goal` pause, since they have no transcript to end it.
- **gate:** `off.json` and goal files can no longer be created through `env -C`, `make -C`, perl, awk, node or ruby programs, or `os.mknod`/`os.open`.
- **gate:** a `dev_packages` folder must be its own git repository, and untracked files count as dirty. A `gate.json` that is not a JSON object says so. `gate on` and `gate off` work when `gate.json` is broken.
- **new-analysis:** scaffolded folders get the umask's mode, not `drwx------`. The nearest `.living/` below the git toplevel is the root. A second `--panels` warns when a kept contract lacks a panel and refuses a second kind for one panel. `lucid-coder.yaml` is read only under `env:`, with paths resolved against the repository; a bad file or `gate.json` gives a note, not a traceback.
- **analysis-report:** a `Snakefile.d/` folder or `Snakefile.bak` copy is skipped; scripts named by `script=` and `notebook=` inputs appear in the step chain.
- **verify:** a non-UTF-8 byte or a malformed `dev_packages` or `pins` field in a receipt is counted as malformed, not a crash. The first `write` of a second plan no longer reports a legacy bundle. Read-only commands create no `.publish.lock`. `runs` falls back to `outputs/`. A `RUN.txt` version like `²` and a provenance mismatch on `write` give messages, not tracebacks.
- **track-changes:** non-text headings and a folder named like a report no longer abort the report.
- **data-contract-check:** duplicate JSON keys are refused. `--result-json` creates its folder and prints the report even when the write fails.
- **manuscript-audit, data-contract-check, plan-review:** deeply nested JSON reports as malformed. `default_reasons` keeps `| - | - |` rows as data. `presend_check` reads a packet with a BOM. `review_packet prepare` refuses without a `gate.json` unless `--root` is given.
- **init, idea:** a regular file named `.mycelium-extra` gives a one-line error; an idea title is capped at 200 characters.
- **skills:** `repo-setup` asks you to type `init` and `new-analysis`, which only you can start. Grill names its `gate off` exception. `decision-status` called from grill leaves the questions to grill. Docs say `gate.json` has 18 keys.

## [0.22.1] - 2026-11-02

### Changed

- **grill:** only `gate off` skips the wait for approval. With the gate on, grill waits for `approve` even under an active `/goal`.

## [0.22.0] - 2026-11-02

### Added

- **gate:** `gate off` and `gate on` switch the whole gate off and on for a repository (`.mycelium-extra/off.json`). While off, every hook stays silent, as if `init` never ran: runs need no approved plan, no plans are pinned and no receipts are written. Approvals given before survive the switch.
- **gate:** Claude Code's `/goal <condition>` pauses the gate for that session (`.mycelium-extra/goal/<session>.json`). The pause ends when the transcript's last `goal_status` says met or failed, or on `/goal clear`.
- **grill:** package plans (`references/package-plans.md`). In a package repository each row names its seam and a test that fails first, with an expected value from a hand-worked literal, a published example or a reference tool's fixture, never the code under test. A checklist covers the replication unit, shuffled order, missing levels, edge sizes, sparse versus dense and seeds. From Pocock's `tdd`.
- **grill:** glossary and ADRs, from Pocock's `domain-modeling`. Grill reads `GLOSSARY.md`, flags overloaded terms (sample, replicate, batch), and lists settled terms under Terms to record. Outside Mycelium repositories a decision becomes an ADR under `docs/adr/` only when it is hard to reverse, surprising and a real trade-off.
- **grill:** grill looks facts up itself, running slow lookups in a read-only sub-agent while it asks the rest. It checks the frontier before the brief and reports it in a `Frontier:` line. Under an active `/goal` or `gate off` it goes on to execute instead of waiting for approval.
- **gate, verify:** `dev_packages` in `gate.json` lists packages an analysis loads from a working copy. Each run receipt records their git commit and dirty flag, and `verify report` shows them under Packages in development.

## [0.21.0] - 2026-11-01

### Added

- **repo-setup:** a user-invoked skill sets up a new repository by running existing generators in order, each after a shown command and a yes: `git init`, Mycelium's init and `/mycelium-extra:init` for an analysis repository, or `cookiecutter gh:ericmjl/cookiecutter-python-project` for a Python package (it says first that the template's hook installs pixi and pre-commit and commits); then `/lucid-coder:align`, an optional `step_format`, and a first `new-analysis`.
- **new-analysis:** marimo steps. `NN_name.marimo.py`, or `--format=marimo` / `step_format: "marimo"`, scaffolds a marimo notebook in lucid-coder's notebook layout (docstring header, parameters in `with app.setup:`, named cells, markdown before and after each code cell); the Snakefile runs it headless with `PYTHON`, and the script prints the `marimo export html` line, which executes the notebook and so is a gated run. `analysis-report` quotes marimo steps as Python. The stub was run under marimo 0.25.2.
- **new-analysis:** the Snakefile's `RSCRIPT`, `PYTHON` and `JUPYTER` default to `env.r` and `env.python` in `lucid-coder.yaml` at the repository root (and `jupyter` beside that `python`), each only when the file exists; a dangling path keeps the bare name with a warning. `init --diagnose` reports the pointer and whether each path exists.

### Changed

- **grill:** a plan that runs code keeps one Evidence bullet naming its environment from `lucid-coder.yaml`, or `Environment: not recorded`. Long runs get a de-risk explore row first, and `llm-failure-modes.md` gains "figure from values not on disk".
- **plot-first:** an Exploring section (one plot at a time, the question and the decision first, one tagged line in the analysis doc, lucid-coder's `sc-qc`/`sc-embed` for AnnData); captions state what the reader should see; preliminary points are marked; the rendered image is inspected, not the code; style follows lucid-coder's `figure-style` when installed, and integrity rules never bend. From ericmjl's `scientific-eda`, `ml-experimentation`, `data-visualization-master` and `evident-charts`.
- **init:** `--diagnose` reports `step_format` as the new-analysis setting instead of flagging it as an unknown key.

## [0.20.0] - 2026-11-01

### Added

- **questionnaire:** a user-invoked skill writes the questions only a PI, core facility or collaborator can answer into `questionnaire-<slug>.md` (in the analysis's `plans/` or at the root): it asks who gets the file and what must come back, never the subject itself. Grill parks such a question as `answer from <role>` and names the skill. Adapted from Matt Pocock's `to-questionnaire` (MIT).
- **track-changes:** a `##` or `###` heading of `reports/*.qmd` present at the last snapshot and absent now is one attention item per report, and a deleted report is one too. The snapshot records the headings in a new `reports` field; the first snapshot says it had nothing to compare.
- **new-analysis:** `qmd` steps and a step format setting. `--format=R|py|ipynb|qmd` (or `step_format` in `.mycelium-extra/gate.json`) sets the extension of the default steps and of bare names in `--steps`; `--lang=r|python` picks knitr or jupyter for qmd. A qmd step computes and holds its own Methods and Results prose; the scaffold adds `_quarto.yml` (project at the analysis folder, `execute-dir: project`), the Snakefile runs `quarto render` per step and writes `reports/site/code/NN_name.html`, and no `reports/<name>.qmd` is written when every step is qmd. Stubs follow the lucid-coder layout. `analysis-report` reads qmd steps and writes nothing for an all-qmd folder.

- **gate:** `quarto render` or `quarto preview` of a `.qmd` whose front matter says `engine: markdown`, with no `_quarto.yml` between it and the project root, is not a run: no cell executes. Any other `.qmd`, a script operand or `quarto run` stays gated.
- **analysis-report:** `scripts/analysis_report.py` (stdin through `py.sh`, `--dest=<folder>`) reads any analysis folder, not only a `new-analysis` one: it prints an inventory (doc, numbered steps at the root or in `code/`, each `Snakefile*` with its rules, the script each shell line names and its `RUN` folder, dated runs and the `outputs/current` target, PNG figures, `*REPORT*.md`, `numbers.json`) and writes `reports/<name>.qmd` with one mermaid subgraph per Snakefile; it keeps an existing report unless `--overwrite`. First use: `bmv` stage 17 (`17_vaxresponse_dream`, four Snakefiles, six steps) rendered to a 5.5 MB self-contained HTML with the four reviewed figures embedded.
- **analysis-report:** a user-invoked skill fills the Quarto report that `new-analysis` now scaffolds at `reports/<name>.qmd`: Overview (Purpose, plan links, a mermaid `flowchart LR` of inputs → steps → outputs generated from the same step list as the Snakefile), Methods and Results as nested tabsets with one tab per step, and Reproducibility. The report is static (`engine: markdown`, `embed-resources: true`): code blocks are 5–15 verbatim lines per script with `filename=` and a line range, figures are PNGs under `outputs/`, and conclusions follow plot-first. `quarto render` is a gated run (an approved plan step, or the user runs it). Mycelium's `report` keeps writing `<name>-report.tex` beside it.

### Changed

- **analysis-report, new-analysis:** before a whole-file write over a filled report, list every heading and tab, carry each one forward, and compare `wc -l` and `git diff --stat` after; a failed Edit is retried with a shorter anchor, never replaced by a rewrite. From the `audit-before-rewrite` skill.
- **docs:** `docs/development.md` gains oracle and mutation test rules (a red case and its control, assert the specific finding, pin the checker, a blind check is a gap, before-and-after counts), each pointing at an existing test. The user-invoked list now names `analysis-report` and `questionnaire`.
- **docs:** revised against the code after an audit: `pin_scripts` re-pins with a notice rather than blocking; the gate type-checks `gated_paths`, `gated_commands` and `confirm_writes` at load; 16 settings, not 15; `init --hours 0` is accepted; the untraced-forms list drops `xargs`, `find -exec` and `eval "literal"` and names what is denied instead (`{}`, a `$VAR` command word, an `xargs` target not on the line); an unresolved expansion is denied, not "not traced"; the Codex matchers and remap; `.gitignore` lines `init` writes; `write-pending/` and `write-consent/` in the state-file table; `rule-envs-<hash>.json` and `evidence-<hash>.json` in the provenance tables; CI's adversarial-audit step and the viewer tests; verify's twelfth action `exercise` and which actions need no gate; `track-changes` `--journal`, `--save-checkpoint` and `--note`; fifteen skills, nine recipes; recipe and exercise commands stream scripts through `py.sh` instead of running them by path; `py.sh` interpreter order stated the same way on every page; a host timeout and a missing interpreter in the on_error pages; `card_coverage` default wording; the `plan-review` exception to stdin; the `@grill` mention claim for OpenCode removed (unverified).

### Fixed

- **tests:** `tests/test_manuscript_native_grader.py` failed in CI since the 0.18.1 runbook landed: it runs the runbook under a fresh `HOME`, which drops CI's global `safe.directory`, so git refused the root-owned checkout. The test sets `safe.directory=*` through `GIT_CONFIG_COUNT` for the runbook only.

## [0.19.1] - 2026-10-26

### Fixed

- **gate:** launchers that took a gated run elsewhere were unread, a silent allow: `xargs`, `parallel`, `watch` and `screen` are wrappers (a script piped to `xargs python` is that script's run); `find ... -exec CMD {} \;` reads CMD with `{}` as an unresolved operand, like `$f`; `tmux new -d '...'`, `tmux send-keys '...'` and `ssh HOST CMD` recurse on the command they carry (on a shared filesystem the remote run names this repository's paths); `$p analysis/x.py`, a variable command on a gated script, is unresolved and blocked.
- **opencode:** an `edit`/`write` call whose input had no path was read as a write to the current folder and allowed; the adapter now accepts `filePath` as well as `path`/`file_path`, and a missing path is reported as unreadable. The pending-notice map drops its oldest entry at 64 instead of clearing every live call's notice.
- **codex:** the hook matchers name `exec_command`, `shell_command` and `shell` beside `Bash`, so the launcher's tool-name remap is reachable whichever name the host sends.
- **init:** `.gitignore` also ignores `**/provenance/.publish.lock` and `**/provenance/.transactions/`, verify's write lock and in-flight transaction, which were untracked files in the committed folder.
- **ci:** `tests/adversarial_audit.py` (138 locked contracts) runs in the tests job; it had been excluded by the `test_*.py` glob.
- **docs:** the approval-gate page says what a host timeout does: Claude Code and Codex allow the call silently whatever `on_error` says; only the OpenCode adapter applies `on_error` to a timeout.

## [0.19.0] - 2026-10-26

### Changed

- **plot-first:** rewritten after an adversarial review. The worked example now ends each line with the `[agent-derived: ...]` tag `verify` counts; inspection leaves one written line per figure (path, what was seen, defects, or `not inspected: <reason>`); inline-code figures are never cited; figure names follow the repository's conventions instead of a hard "Figure 1B"; `.living/findings/` entries cite in prose and never change the registry table; reuse checks `provenance/outputs-<hash>.tsv` or verify `stale`; the table fallback has one label (`table fallback: <reason>`) and missing evidence one marker (`unsupported: no inspected figure`); verify's printed tables and the `## Outputs` table are exempt; invoked directly with a folder it lists conclusions and writes nothing. The description no longer triggers on every analysis turn, since grill and new-analysis load it. `docs/skills.md` and `docs/reference/index.md` now describe the same skill (lists, writes nothing). `handoff` carries the rule as a `Results:` line in State.
- **manuscript-audit:** step 4 names the two ways to run the checker and no third: streamed on stdin through `py.sh` before approval (no file runs by path, nothing written), or as a copy inside the project bound in a validation binding's `test_paths` and run by the approved step with `--result-json`. It says who writes the contract (`new-analysis --panels`, else proposed and written on approval), that rounded fractions need `tolerance`, and asks for at least two traced panels chosen to cover the main claim and the hardest transformation. The reference page lists the contract keys with the fixture as the example and the symlinked `outputs/current` gap; `new-analysis` points at that instead of a `python3 ... by path` command.

### Fixed

- **gate:** a backslash-escaped quote inside double quotes (`git commit -m "fix \\"x\\"" && python analysis/a.py`) swallowed the rest of the command into one word, so the run after it, or a write into `.mycelium-extra/`, was never seen.
- **gate:** a quoted `)` inside `$(...)` closed the substitution early, with the same effect.
- **gate:** a here-string (`bash <<< '...'`, `python3 <<< '...'`) was read as a heredoc and its code ignored; it is inline code now, like `-c`.
- **gate:** `eval "python analysis/a.py"` ran unread; `eval` recurses on its arguments, as `writes_state` already did.
- **gate:** `function NAME { ... }` and `coproc` hid the command after them; both are read past.
- **gate:** `VAR=1 cd DIR` did not move the virtual folder; it moves like `cd DIR`.
- **gate:** `cd` to a globbed folder (`cd analy*s`) was resolved as a literal path; it is unresolved, like `cd $DIR`, and read against both folders.
- **gate:** a gated script piped into a runner that names none (`cat analysis/a.py | python3 -`) is that script's run. A heredoc or echoed text into a runner stays unread, as the tests pin.
- **gate:** `--flag=.mycelium-extra/...` was not a state write; the value after `=` is read as a path.
- **gate:** `|&` is one operator; before, its `&` marked the call as backgrounded and the receipt lost the exit status. `hooks/tests/gate_diff_expected.json` records the two fuzz cases the scanner changes affect.
- **gate:** `gated_paths` and `gated_commands` of the wrong type (a string, `null`, a list with a number) are replaced by the default with the existing notice; before, a string gated every path or matched substrings, and the others crashed every hook call. A config notice on a prompt reply that carried only context crashed the hook.
- **gate:** a hand-edited `pending/<session>.json` of the wrong shape (an object, a list of strings, entries without a hash) no longer crashes every prompt and stop; it holds no plan. The `handoff` snippets that read it skip such entries too.
- **gate:** a crash on an event whose repository was found through a path the call named (shell outside the repository) now honours that repository's `on_error` and logs there.
- **py.sh:** `on_error: deny` when no Python interpreter exists never fired: the branch tested the first argument for `PreToolUse`, which no registration passes; it now reads the hook's event from the last argument. The launcher tests use the real argument shape.
- **tests:** `hooks/tests/test_gate.py` ran the launcher with an unreadable event from the checkout's own folder, so every test run appended two lines to the live repository's `.mycelium-extra/gate-errors.jsonl`; the launcher now runs in a temp folder. The on_error tests break the tool call instead of the config, since a bad config is absorbed now.
- **verify:** `report` and `stale` created `provenance/.publish.lock` on a read (an untracked file in the committed folder) and crashed on a read-only checkout; a read that cannot lock reads unlocked.
- **manuscript-audit:** `--result-json` protects every path the contract names even when an earlier gap skipped observing it, and refuses an existing destination when the contract cannot be parsed; before, a gap could let it overwrite a declared script or table.
- **manuscript-audit:** a present but empty or wrongly typed declaration (`"ratio_invariant": {}`, `"finite_numeric_columns": false`, `"data_manifest": ""`) is a gap instead of a silent skip, and the table pass message names only the checks that ran.
- **manuscript-audit:** a UTF-8 BOM, a wrong delimiter (now a gap naming it), all-blank rows, and padded header cells or key values no longer produce false blocks or false passes.
- **manuscript-audit:** a blank or non-string figure/table id is a gap; the figure map reports blank ids and stops printing a pass beside row gaps.
- **manuscript-audit:** a 0-byte declared output is a gap, each input records `size` and `identity`, and inputs are de-duplicated.
- **manuscript-audit:** numbers must be plain ASCII (`1_000` and non-ASCII digits are rejected); a 400-digit count is reported as a count problem, not "non-finite".
- **manuscript-audit:** the result file honours the umask instead of 0600; a missing root, an absolute or unreadable `--config`, and `--result-json ""` are usage errors (exit 1); the result message says what it checks.
- **manuscript-audit:** behaviour changes to know about: ratio numerator and denominator now follow the integer-count rule (a fractional weight blocks), `required_columns: []` is a gap, and `--result-json` refuses a destination whose name equals any string in the contract, column names included.
- **skills:** the `grill` and `track-changes` descriptions held an unquoted `: `, which a strict YAML loader rejects; quoted, and `tests/test_skill_frontmatter.py` checks every skill for it.

### Added

- **recipes:** recipe 9, same results after a refactor. `recipe_checks.py same --baseline SUMS --run DIR` passes when every table the baseline run's `sha256sum` file lists has the same bytes in the new run, and fails naming any table that differs or is missing. An empty or malformed sums file is unsupported, never a pass. A passing result is the evidence for labelling the old run `superseded_by` the new one.

- **grill:** a run plan's `Inputs:` now also lists every file its scripts source or import (helpers, config). Neither the gate nor `verify` follows a `source()` or an import, so an unlisted helper could change results unseen; a stage 17 Snakefile had missed one.

- **new-analysis:** `--panels=Fig1a.R,Fig1b.py` adds a manuscript layer: a `code/plot_<panel>` stub per panel that exports the plotted values to `<run>/source_data/<panel>.tsv` and then draws the figure from that table alone, plus `config/figure_map.tsv` and `config/manuscript_checks.json`, which `manuscript-audit` checks. On an existing folder it adds only the missing manuscript files and never overwrites one, so it can retrofit a manuscript folder (checked as a dry run on bmv's `analysis/manuscript`). The reference page now shows the `code/` and `plans/` layout from 0.18.0.

## [0.18.1] - 2026-10-26

### Added

- **grill:** before writing the `Outputs:` line, grill looks for each path. A path that already exists, or a step that skips when its output exists, needs a fresh run folder or the user's `(overwrite)` after it; the gate reads only the path.

- **grill:** four failure modes: a silent default class, labels keyed to cluster numbers, a formula that expands differently from how it reads (`age^2` without `I()`), and missing values shown as zero. Non-determinism now names seeding inside parallel R workers.

- **recipes:** recipe 7's `invariants --accounting START,RETAINED,REMOVED` fails a row where start is not retained plus removed, or any of the three is not a non-negative count.

### Fixed

- **data-contract-check:** `h5ad_layer`'s `max_at_most` rejects `NaN` and `Infinity`, which made every value pass, and a limit of `0` is now checked instead of skipped.

- **verify:** a contract result is `unsupported`, not passed, when its `exit_code` is `false` or `0.0`, its `checks` list is empty, missing or holds a non-object, its `contract` object is missing, or a binding that pins files has no `contract.sha256`.

- **data-contract-check:** an unknown top-level contract key, such as `filter` for `filters`, is a usage error instead of being ignored.

## [0.18.0] - 2026-10-26

### Added

- **manuscript-audit:** a new read-only skill audits a manuscript repository's figure and table lineage, from inputs through the plotting script to the exact source-data file. Its optional stdlib validator checks a declared `manuscript_checks.v1` contract (plotting columns, key uniqueness, integer counts, ratio invariants, declared files) and writes the existing `contract_result.v1`, so `verify` judges it like any other bound check. An optional `figure_map` TSV gives each figure contract one row and checks its files. The result file must stay inside the project; unknown keys, non-digit counts and non-number tolerances are gaps; messages never quote key or cell values. Built on 2026-10-26 and landed from the reproducibility review bundle.

- **network/conventions:** the opt-in `manuscript-reproducibility` convention pack ships in `network/conventions/`. It is guidance only and stays inactive until a project installs it with Mycelium's own installer; grill reads it only when it is active. [Mycelium integration](docs/mycelium-integration.md) shows the command.

- **recipes:** R4 binds `data-contract-check`'s `unit_of_replication` to the table that feeds the model, so a cell-level table with unique cell IDs blocks.

- **handoff:** `HANDOFF.md` records the time and commit copied from `date` and `git rev-parse`, and opens with a Check first step: the next session runs `git log <hash>..HEAD` and `git status` and says so first when work happened since. An old handoff from another branch is flagged before anything is carried forward. A stale handoff once led sessions to report finished work as blocked.

### Changed

- **new-analysis:** step scripts now go in `code/` (beside any linked shared code), `PLAN.md` and `TRACKER.md` in `plans/`, and the root keeps only `<NAME>.md`, `Snakefile`, `run.sh` and a new `run.sbatch`. Step paths in the Snakefile, plan table, tracker and Steps table use `code/`, and the notebook stub moves to the analysis folder before it runs. The `plan`/`tracker` folder-name refusal is gone because the collision is gone. Existing folders are not moved.

- **docs:** the input/output overlap note's limit is in `docs/advanced.md`, and `docs/mycelium-integration.md` and the track-changes schema say that a check one approved plan dropped is a change in approved scope, not an unapproved run. `docs/roadmap/14-newplans.md` closes the newplans bundles with a measured `--profile-only` budget.

### Fixed

- **links:** the Markdown link check skips any target that holds a template placeholder, such as `../@@DOC@@`.

## [0.17.0] - 2026-10-26

### Changed

- **grill:** the brief's section rules (tags, `Inputs:`/`Outputs:` paths, the table's cells and how the card quotes them, run blocks, plan evidence) moved from `SKILL.md` section 4 into `references/brief-format.md`, which section 4 points at; the steps, statuses, quoted-question template and status line stay in `SKILL.md`. The markers the gate and `verify` read are unchanged.

- **grill:** questions you own are asked in rounds: every question whose prerequisites are settled goes in one numbered message with a `Recommended:` line worded so that "yes" accepts it, and a question that depends on an open one waits for the next round. The five-question cap counts across rounds. "one question at a time" restores one per message. The Socratic probe and the evidence-lookup option ride inside their own question as before.

- **skills:** every description is now one or two sentences (386 words across the 14 skills, from 1,646), so less loads on every turn; the first sentence carries the trigger and fits OpenCode's 150-character cut. `focus`, `handoff`, `harden`, `idea-triage`, `init` and `new-analysis` are user-invoked (`disable-model-invocation: true`, mirrored as `policy.allow_implicit_invocation: false` for Codex): the agent no longer starts them on its own, and their descriptions leave the context entirely. `tests/test_skill_frontmatter.py` guards both rules; the convention is in [Development](docs/development.md#skill-descriptions-and-invocation).

## [0.16.1] - 2026-10-26

### Added

- **plot-first:** plots are the primary artifacts for interpreting analysis results. Each conclusion cites a saved, inspected figure; interpretive tables require a fallback reason. `grill` and `new-analysis` carry this guidance into plans and analysis docs. Numeric provenance remains unchanged. This is agent guidance, not hook enforcement.

- **grill:** a single-cell planning pointer reads the active pack through the existing routing reference, without copying its method policy.

### Fixed

- **plot-first:** illustrative figure links are fenced as example code so the Markdown link check does not treat them as shipped outputs.

## [0.16.0] - 2026-10-25

Live-host validation and the single-cell convention study have not been performed; see [the live-validation packet](docs/archive/plans/2026-10-16-live-validation/README.md).

### Added

- **verify:** `exercise` prints a labelled synthetic claim-mismatch rehearsal; `exercise reveal` shows the answer. It reads no project state and saves no files or scores.
- **validation:** recipes 4 to 8 cover missing values, join cardinality, key collisions, keyed output invariants and negative controls, with runnable synthetic checks.
- **data-contract-check:** opt-in `--profile-only --profile-spec SPEC` streams descriptive metadata summaries within row, byte and time budgets. Small groups are suppressed; partial scans stay labelled.
- **track-changes:** an attention item names removed or redefined validation bindings and dropped outputs between approved plans.
- **plan evidence:** a plan can record a `<!-- plan-evidence -->` block of read-only commands and their verbatim output. `verify report` re-runs each one through an allowlist guard and reports `still true`, `changed` (a gap, with the first differing line) or `not checked` (a gap, with the reason). A command that may write never runs. `grill` explains it in `references/plan-evidence.md` and `explain plan` quotes it; track-changes gains a **Plan** tab with the steps and their recorded evidence.
- **gate cards:** declared input/output overlap is advisory on approval, amendment and freeze cards. The compact approval card shows HIGH and REVIEW counts; no run decision changes.
- **grill:** original longitudinal and Bayesian planning references extend the existing skill.

### Fixed

- **init:** `--diagnose` accepts explicit `null` for optional run limits and checkpoints, and explains the off settings. Oversized numeric settings correctly report the gate's default fallback.
- **examples:** regenerated track-changes and journal reports carry the current scope-loss summary and limits.
- **data-contract-check:** result publication refuses the contract and every declared table, reference or namespace input, including symlink aliases and invalid contracts. Result files use unique temporary files with cleanup on failure. Malformed H5AD categorical codes produce unreadable-column gaps.
- **gate:** ANSI-C quoted script paths decode supported escapes; unsupported escapes remain unresolved. `ionice` and `setsid` wrappers no longer hide unapproved runs. Invalid validation IDs return structured errors.
- **state writes:** pending-write preparation uses the guarded atomic writer. State writes and locks reject symlinked ancestors before creating directories.
- **evidence:** sensitive analysis, output and reference paths are withheld; other exported strings use the existing sensitive-value policy.
- **verify:** malformed CSV quoting and inconsistent field counts cannot verify a numeric cell or row count.
- **plan-review:** non-finite consent timestamps are refused.

## [0.15.0] - 2026-10-21

### Added

- **gate:** opt-in `confirm_writes`. A skill prepares a pending write with `hooks/confirm_write.py prepare`, and the write waits for the user to type `confirm write <id>` (valid 1 hour); `verify write` is denied without it. It is skill-scoped, so Mycelium's own `.living/` writes are never stopped, and it is cooperative for harden, decision-status and idea-triage. `init --diagnose` flags an invalid `confirm_writes`.
- **track-changes:** an Analysis Journal (`--journal`) with overview, detail and evidence views, explicit portable checkpoints (`--save-checkpoint`), inert note references (`--note`), a `mycelium-extra.evidence-handoff.v1` export written by verify, and a read-only consumer example. No gate, approval or oracle semantics change.

## [0.14.4] - 2026-10-20

The gate now denies more shell spellings, so a command that ran silently before can be denied: the message says to write the path literally. `gate_diff` differs from 0.14.3 only by a `pins_unchecked` field in the stored launch record (reviewed oracle regenerated, 57 cases); no allow or deny decision changes in that comparison.

### Added

- **sc-conventions live-test tooling:** a recorded-method check (R3, `skills/verify/scripts/method_fidelity.py`), an offline M1 preparer and M3 readiness check (`tests/eval/sc_conventions.py`), and validation-recipe bindings for R1 to R3. The public scorer tests are split from the sealed-key leakage tests.
- **OpenCode adapter:** a silent exit-0 gate run is read as allow, not as a gate failure.

### Fixed

- **gate (scan):** command substitution, heredoc and piped shell input, `env VAR=/path`, `srun` options that take a value, `cd` options, line continuations, `>|` and `>&` redirects, `sed --in-place`, package-manager runners, `python -m` of a gated command, bare folder names in inline code, quoted heredoc delimiters, subshell and `popd` scope, `timeout` durations and `$'...'` paths are read. Python and R stdin stay a documented limit. A huge number in `gate.json` no longer makes the gate fail open.
- **gate (approval flow):** the last `Plan status` line of a reply governs; `card <hash>` on an invalid block says it has no full card; an amendment card with an expired or other-session baseline gets the whole card; an approval with no session id no longer says a run may follow; near-miss commands of four words or fewer get a notice; session ids that sanitise alike no longer share state.
- **gate (receipts):** a denied command leaves no explore entry; a truncated receipts tail no longer swallows the next receipt; a duplicate Post is found for a receipt over 1 MB; a truncated launch record is reported unreadable and kept; the receipt says `pins_checked: false` and lists `pins_unchecked` when the time limit skipped a pin.
- **runtime:** an event whose cwd is outside the repository still finds the gate; the state writer refuses a symlinked state file or folder, not a symlinked project root; `focus` refuses a symlink to the project root, a non-gated folder or the state folder; `hooks/py.sh` answers in the hook protocol when no interpreter exists; a non-object OpenCode `tool_input` is reported; a failed OpenCode tool call still shows the gate notice.
- **verify:** a linter that never ran is not reported as clean; a wrong `--analysis-dir` is refused; git-ignored provenance is swept; the run id changes when a file is rewritten at the same size; a `status` that contradicts `superseded_by` is a finding; a write failure is a `verify:` error; the claims coverage line states how a claim matches its cell.
- **plan-review:** `Inputs` as a bullet or in bold is read; delimiters `,;\t|` and wider ID column names are read, and a table with no ID-like column is reported; `--consent-unread-inputs` lets the user consent to an unread input on a run-plan packet.
- **track-changes:** two analyses no longer share one report folder; the item cap keeps attention items; redaction covers URL passwords, JWTs, private-key bodies and quoted secrets.
- **docs:** the README names the five skills built around Mycelium's files; `docs/reference/gate.md` states what a failed Codex call leaves in the receipts; `grill` names the track-changes brief folder and checks it is current.

## [0.14.3] - 2026-10-20

### Added

- **grill:** for scientific and statistical plans, `grill` now reads the repository's *activated* convention packs (`.living/conventions.md`, `.living/conventions/ACTIVE_CONVENTIONS.yaml`) after it has the user's question and the project evidence. It picks the relevant guides by task (design, QC, replicate-aware inference, composition, integration, perturbation, pathway activity), and carries their rules, exceptions and falsifiable checks into the plan with a source. A pack that is only in a marketplace is not active, and a convention is never treated as proof. Read-only: no new skill, permission or gate rule (`skills/grill/references/scientific-conventions.md`).

## [0.14.2] - 2026-10-20

### Fixed

- **init:** a glob-free `--paths` folder (for example `analysis`) is warned about, since it gates only the folder itself. `--diagnose` now states what the gate does with an unchecked `gated_paths` or `gated_commands` value and no longer crashes on a huge integer. A non-UTF-8 `.gitignore` no longer aborts init after `gate.json` is written.
- **new-analysis:** an analysis named `plan` or `tracker` is refused (its analysis doc was silently lost). The empty scaffold lock file in the parent folder is documented as the one write outside the new folder.
- **idea:** the slug is capped at 60 characters; a corrupt recovery record is named.
- **decision-status:** a UTF-8 BOM no longer drops the first entry; a file ending inside a code fence is a stated gap.
- **data-contract-check:** all-empty rows are not samples; an unknown key in a classic check is a usage error (exit 1, was silently ignored); errors name the real file line; `None` and `<NA>` are listed as missing values.

- **verify (E1b):** the per-rule conda env record was checked against a real `snakemake --use-conda` run (Snakemake 9.27.0, conda 24.9.2). Pip packages are listed once (conda-forge's `lib/python3.1` symlink to `python3.11` doubled them, in the plain conda snapshot too). `-d`, `-dDIR` and `--directory` are honoured for `.snakemake/` while the default Snakefile is still looked for in the starting folder. A `snakemake` run wrapped in a script (`sh run.sh`) is now a gap when its folder has built envs or a Snakefile with `conda:` rules. `rule-envs-<hash>.json` carries `layout_checked_against` in place of `synthetic_format_only`.

- **init:** `--hours 0` is accepted, matching the gate's `approval_hours: 0` (every approval expires at once); negative and non-finite values are still usage errors.
- **init:** `--diagnose` now says what the gate does with each invalid value (for example `card_coverage: 1` is read as off), not only what it wants.

## [0.14.1] - 2026-10-19

Fixes from two independent reviews of 0.14.0 (one by Claude reviewers, one by OpenCode sessions; see `plans/1.0.0-review/`). The gate now denies more shell forms, so a command that ran silently before can be denied: the message says to write the path literally. `gate_diff` differs from 0.14.0 only by a `kind` field in the stored pending entry (reviewed oracle regenerated, 20 cases).

### Fixed

- **gate:** a short-option cluster containing `c` (`bash -lc`, `sh -ec`, `env bash -lc`, dash, ksh, fish, csh, tcsh) is read as inline code, so an agent can no longer write an approval record through `bash -lc 'cp ... approvals/x.json'`.
- **gate:** a runner operand containing `$`, `$(...)` or a backtick (except plugin-root variables), loop and `then`/`do` bodies, `pushd`, and `apptainer`/`singularity`/`docker`/`podman` `exec` or `run` no longer slip past unseen; `make` and `bash <script>` are documented as untraced.
- **gate:** `rm -r`, `mv`, `find -delete`, `rsync --delete` on an ancestor of `.mycelium-extra/`, `git clean -x/-X` and `git stash -a` count as state writes.
- **gate:** `.replace(` on text read from `.mycelium-extra/` is no longer denied as a write.
- **gate:** `approve plan|amendment|freeze <hash>` must match the card kind; `approval_hours`, `pin_hash_mb` and `pin_seconds` are validated with a notice naming the key.
- **verify:** a mismatched, unresolved, request-failed or offline citation past the 40th is reported (only the resolved lines stay capped); the frozen plan text is re-hashed and a mismatch blocks, and `write` refuses to save it; an emptied instance `pins` map, `--conda-prefix` runs and a missing Snakefile are gaps; "no commit yet"; an unattributable compound run is headlined "not attributable". `--json` gains `git_repo` and `plan_intact`.
- **OpenCode:** a null gate reply, a tool-reply system message or a wrong `root` shows a note on the tool result; a null reply denies under `on_error: deny`; typed `card` and `freeze` replies reach you through `ctx.session.synthetic`.
- **init:** `init` and `--diagnose` list all 15 `gate.json` keys with their real defaults and accept 0 for the numeric keys, as the gate does.
- **docs:** README and `approval-gate.md` no longer say nothing happens until you say so; five skills say their confirmation step is the agent's instruction, not a gate rule; the Socratic probes no longer anchor on a default; `handoff` shows the old file's head before overwriting; `harden` writes its test only after you confirm; skill counts, check kinds and flags are corrected; `docs/example.md` shows the Coverage row.

### Added

- A real, offline `report.html` example for `track-changes` on a synthetic analysis (`docs/examples/track-changes-report.html`), regenerated by `tests/e2e/make_track_changes_example.py`.
- Nine ablations for the consent guards (protected-state writes, exact `approve` matching, session scoping, the explore grant, `on_error`); `tests/e2e/ablate.py` now runs 17.

## [0.14.0] - 2026-10-19

The roadmap items that were parked behind the 2026-10-31 usage measurement, built at the user's request on 2026-10-19, plus grill's Socratic and librarian references. The one decision-visible change is the card: `card_coverage` is now on by default, which adds a `Coverage` line to the approval card and nothing else (`gate_diff` differs from 0.13.2 in 12 of 173 cases, each only that row; the reviewed oracle `hooks/tests/gate_diff_expected.json` is regenerated to match). Set `"card_coverage": false` to turn it off.

### Added

- **`grill` Socratic mode, `explain row N`, `challenge row N`:** `references/socratic.md`. Off by default; one neutral probe inside a question you own, whose answer becomes the row's Validation cell. Explain and challenge are read-only, spend no questions, and never approve or edit.
- **`grill` librarian dossier:** `references/evidence-assistance.md` now defines what the evidence lookup returns (what was searched, found, not found, the alternatives, and the decision left to you) and makes it available for any row after the plan is shown.
- **`track_changes.py --explain <item_id>` (M4):** a bounded five-heading evidence block for one report item, read-only, writing no files; Review Brief pointers from `grill`, `handoff` and the Mycelium integration page.
- **`focus_id` and `focus_folder` in receipts, and `focus_notices` (M3):** a matched receipt records the focus open at launch; with `"focus_notices": true` (default `false`) the Stop hook shows one plain line, once per focus and folder, for runs under another gated analysis.
- **`verify` per-rule conda envs (E1b):** reads literal `conda:` paths from the Snakefile, records each env file's hash and, when a byte-identical built env exists, its conda-meta and pip packages. **The layout is checked only on a synthetic fixture** (`synthetic_format_only: true`); an env it does not recognise is a gap.
- **`docs/decisions.md`:** the decisions that still bind and the dead ends not to redo.

### Changed

- `card_coverage` defaults to `true` (see above).
- README restructured as Introduction, Installation, Input Data, User Guide, License.
- Documentation site uses the Clarity theme (`sphinx_clarity_theme` 2.1.0 by ReadCraft, Community MIT licence; its footer attribution is kept). The Sphinx `-W` build passes locally.
- Roadmap 11 and 12: the librarian is a role inside `grill`, not an adapter; the live Socratic study (M5b) stays parked.

## [0.13.2] - 2026-10-19

The last open tasks of four roadmap waves: what the card cannot establish before a run, a decision trace for one plan row, citation resolution, and a disclosure draft for the agent's own part. Nothing here changes an allow or deny decision (`gate_diff` 173/173 identical).

### Added

- **`verify report <hash> --trace [ROW]` (DT-1):** a read-only decision trace, one line per plan row, or — with `ROW` — that row's declared script and exact command, the attempts that ran it, its bound checks' results and its supported outputs, each labelled `declared`, `observed`, `check result`, `candidate` or `unresolved`. Refused with `--json` and with `write`, and it writes nothing.
- **`verify report <hash> --resolve-citations [--contact EMAIL]` (D2):** resolves every DOI, `PMID:` and `arXiv:` identifier in the documents verify checks for claims (Crossref, NCBI E-utilities, arXiv; one request per identifier, with a wait between them) and compares the returned title and first author with the citation line. A new `## Citations` section counts the verdicts: `resolved` when both appear in the line, `mismatch` when they do not (blocks), `unresolved` when the service has no such record (blocks), `no identifier` for a reference-shaped line that carries none, `not checked (offline)` — the default, and a gap, so a citation is never shown as resolved that verify did not resolve — and `not checked (request failed)` when the request never reached a service. A resolved citation means the identifier exists and matches the text beside it, not that the paper supports the sentence.
- **`verify disclose <hash>` (D3):** a plain-text, read-only draft of an AI-use methods paragraph built from the records — plugin and version, the plan's steps, the approval and freeze history, the runs with their launch evidence, re-pins, environments, the verify status and qualification, the claims checked, the citations found, the lint state and the commit. Every sentence ends with `[source: <record>]`, and a record that is missing prints `[BLANK: <what is missing>]` instead of a guess. There is no `--json` form, and it writes nothing.
- **`gate` card coverage (M1):** the approval card lists the pins and checks the plan carries and says what they cannot establish before the run.
- **`grill` (M1):** `references/polya-heuristics.md` — a backward chain from a claim to the check that would discriminate it, and five heuristics for a plan that is blocked, plus an opt-in evidence lookup that rides inside one rule-3 question.
- **`plan-review` (M2):** a material objection carries four fields and a status, and the synthesis opens with the single strongest undecided crux (or says `no substantiated material concern`).
- **Validation recipes (VR-1):** result statuses, subprocess steps and pairing limits now match what `verify` reports, with the measurement commands in `docs/development.md`.

### Changed

- `verify report --json` gains a `citations` key; the e2e fixture catalog plants a fabricated DOI (V-33) and asserts the offline gap, so the grill failure-mode row `Invented citations` can credit the check that ships instead of naming it `planned: D2`.
- The `verify` skill carries the three-line post-report look-back (*Established / Still uncertain / Next insight*).
- Focus and track-changes M3/M4 are parked behind the 2026-10-31 usage measurement, with the trigger recorded in the tracker.

## [0.13.1] - 2026-10-19

A second review of 0.13.0 against the code. Nothing here changes an allow or deny decision (`gate_diff` 173/173 identical).

### Fixed

- **`track-changes` called a wildcard output "missing".** An `Outputs:` word such as `de_<contrast>.csv` is a pattern; it is now matched with a glob, reported under the files it finds, and a pattern that matches nothing is a coverage limit, not a missing file.
- **A malformed approval or a failed write was a Python traceback.** Both are now a message; a failed write still prints the card.
- **A legacy receipt with no exit status counted as failed**, and a receipt covering two plans could be flagged as another approval instance. The first is now unknown, and only a receipt of the current plan alone is compared.
- **Coverage said more than it knew.** It now says when more than 40 scripts were pinned, that scripts no approval pinned and no run touched are not compared, and how many transcript edits lay outside the project path. The objective text is redacted like diffs.
- **Redaction missed `"password": "x"`, `'api_key': 'x'` and `Authorization: Bearer x`.**
- **`focus status` "Runs" said an approval was active when the plan named the folder only in a Choice cell.** It now asks the gate's question: does a Step cell name a path in or above the folder.
- **A busy focus lock showed as a gate error;** it is now "could not lock the focus record". Two session ids that differ only in odd characters no longer share a file, and two folders (`analysis/a-b`, `analysis/a/b`) no longer share a report folder (`analysis__a__b`).
- **OpenCode dropped the focus line when a hint was also shown.**

### Changed

- Three tests that could not fail now can (the hint test, the read-only list test, and the viewer tests, which the Python CI legs skip for lack of Node and the OpenCode job now runs with `MX_REQUIRE_NODE=1`, so they cannot be skipped there). The OpenCode test pins 13 skills.

## [0.13.0] - 2026-10-19

Two new commands from the Focus + Track Changes spec (milestones M0 to M2). Neither changes an allow or deny decision, and a session that never types `focus` sees no difference (`gate_diff` 173/173 identical).

### Added

- **`focus`:** typed prompts (`focus analysis/X [plan <hash>]`, `focus status`, `focus switch analysis/Y`, `focus end`) say which analysis a session works on. A folder is any existing directory under a gated root (`analysis/` and `nbs/` by default, or your `gated_paths`). One small record per session in `.mycelium-extra/focus/`; changed only by the typed command, never by a CLI. Advisory: it grants no run and changes no approval, and `focus status` shows separately whether a run is authorized. While a focus is open each prompt carries one advisory line. A missing folder, a path that escapes the project, a missing session id or an unrelated plan is refused.
- **`track-changes`:** a read-only report for one analysis. Plan row changes between the original and the current approved plan, scripts edited since each approval with bounded diffs, the gate's run records, declared outputs older than the code, and direct edits to sibling analyses from an optional Claude Code transcript, for this session's focus only. Prints a short card and writes `snapshot.json`, `brief.md` and an offline `report.html` under `.mycelium-extra/track-changes/` only. Every item separates observed, potential and unknown; what was not observed is listed. Several candidate plans stop the run and ask for `--original`.
- `docs/focus-and-track-changes.md` and the tracker `docs/roadmap/10-focus-track-changes.md`.

### Not done

- Turn-end notices, draft actions and `focus_id` in launches and receipts (M3), and AI explanation and a usability study (M4).
- The viewer was run in Node against a DOM stub, not in a browser.

## [0.12.0] - 2026-10-18

Lessons from ClawBio's validation talks, taken as documentation, one fixture and two small additions. Nothing here changes an allow or deny decision, and nothing is on by default.

### Added

- **`docs/validation-recipes.md`:** three recipes (sample and key join, contrast direction, complete result table), each with its claim, expected answer, binding, deliberate failure, benign control and limit. `V-DC12` (new) shows a result table filtered after testing passing every other check and failing only `complete-table`. `tests/test_recipes.py` parses the page's binding blocks with the gate's own reader.
- **`verify refs <path> [--sha SHA256]`:** which saved plans pinned a file as a check's test or expectation, read-only and without the gate. `definite` means a pinned file had that SHA256; `possible` means the same path with another or unchecked SHA256, or a path named in the plan text. Bundles without a validation record are counted, not guessed at.
- **`card_coverage` (default `false`):** one `Coverage` row under `Checks` on the compact card: steps with a bound check, prose-only rows, exact steps, and that other steps take any arguments. `gate_diff` reports 173 of 173 cases identical with it off.
- **`docs/verification.md` "When something fails"** (who enforces each stop, rebased on re-pin and freeze) and **`docs/exercise.md`**, a six-step practice run on the fixture project.

### Not done

- `docs/example.md` still shows 0.10.2 output: regenerating it needs `scilintr` and an `Rscript` whose R has it, and this host has neither.

## [0.11.0] - 2026-10-18

Third step of the researcher-first redesign: an approval is a working scope. You and the agent edit the plan's scripts without a block, and you review the code once, at a freeze.

### Changed

- **An edit to a script the plan lists no longer blocks a run.** The gate re-pins it (`.mycelium-extra/repins/<hash>.jsonl`, append-only; the approval and its instance are never rewritten) and shows you and the agent a notice: lines added and removed, and the numbers that moved with whether a plan row holds them. This reverses the 0.9.44 block-by-default. Changed inputs, validation files, exact-execution files and the run limit still block.
- **`freeze <hash>`** shows the diff of each script since the approval, scripts first pinned since, which steps to run again, and the gaps `verify` finds now; one `approve` pins the code you reviewed as a new approval instance. It replaces the second grill before a reportable run.
- **A plan that only adds steps and scripts shows a change-only amendment card** (`approve amendment <hash>`); any other change keeps the whole card. `approve amendment` and `approve freeze` mean `approve plan`.
- `verify` reports a run of code no approval froze as a gap and lists re-pins as info; `lint_before_run` and `lint_before_stop` say what `verify` does with a finding left open.

### Docs

- `approval-gate.md` (pinned scripts, amendment cards, freeze), `day.md`, `advanced.md`, `run-plans.md` and the README follow the code. New tracker `docs/roadmap/08-working-scope.md`.

## [0.10.2] - 2026-10-17

Second step of the researcher-first redesign: the two things you read most, the approval card and the verify report, now lead with the science and the answer.

### Changed

- The approval card is compact. It shows the question (or the goal), each choice with who made it, the checks, what ran before, and one `Runs` line (scripts, pinned, `any arguments`, reads, writes), then `More: card <hash> full` and `▶ approve  (or approve plan <hash>)`. A grant broader than named scripts (a folder, a command, an exact-execution block), a changed script or input, flagged Evidence and every warning stay on it. The previous full card is `card <hash> full`; `card <hash> checks` and `card <hash> diff` are unchanged. The 35-line digest is gone, since every card is now short.
- The card's lint line counts a threshold that an approved Choice states apart from open findings (`lint: step 3: clean; 1 approved threshold(s)`).
- `verify` opens its report with the status and five rows: ran as planned, numbers match, code checks, not checked, next. Everything below is the evidence behind them; `--json` and the last line `Verify status: ...` are unchanged.

### Docs

- New "Advanced features" page: approval instances, run limit, approval latency and checkpoint, validation bindings, exact execution, review consent, the optional `gate.json` keys, and the verify subcommands for plan differences, stale plans, overview and runs moved there. Nothing was removed from the code.
- New "A day with Mycelium Extra" page.

## [0.10.1] - 2026-10-17

Less bookkeeping, one fewer step to approve, and a gate that survives a stale hook registration.

### Changed

- A bare `approve` approves the one waiting plan shown last. With none or several waiting it approves nothing and names `approve plan <hash>`.
- A lint threshold in a Choice cell that the approved plan states no longer fails `verify`; it is reported as info. The match is on the number with its sign (`-1` is not `1`), against the Choice cells of the plan rows that name the script (every row when none does), and it covers notebook code cells. Text after `#` on the line is not read. `status` shows these as `N approved threshold(s)`, apart from open findings.
- The gate keeps a deny log, `.mycelium-extra/denies.jsonl`, to measure how often it blocks.
- The capacity and diary drafts are deleted; their helpers moved to `hooks/stateio.py`.

### Fixed

- A hook registration from before 0.9.76 (`python3 gate_run.py`, kept by a directory marketplace until the plugin is updated) ran under `python3` 3.6 and failed open on every call. `gate_run.py` now hands the event to `hooks/py.sh` once before reporting an old Python.
- Docs brought in line with the code: bare `approve` and `approve plan`, OpenCode as a third host, the approved-threshold exception, `py.sh` and Python 3.9 in the skill commands, the CI jobs, and the state files the gate writes.

## [0.10.0] - 2026-10-17

OpenCode is a supported host, alongside Claude Code and Codex. Claude Code and
Codex behavior is unchanged: `gate_diff` reports every existing case identical.

### Added

- OpenCode V2 support. The shared skills load through OpenCode's `skills` setting, and `opencode/` is a plugin directory that registers one `/mycelium-extra:<skill>` command per skill folder — the same command names Claude Code uses — and runs the approval gate. The adapter maps OpenCode's prompt, tool (`shell`, `edit`, `write`, `patch`), and turn-end (`session.execution.succeeded`) events onto the shared Python gate: a deny throws, gate text is appended to tool results, and approval cards and notices arrive as synthetic messages. It is inert in repositories without `.mycelium-extra/gate.json`.
- `hooks/gate_run.py --host opencode` payload decoding, `hooks/tests/test_opencode_gate.py`, adapter tests in `opencode/tests/` under `node --test`, and the `opencode-plugin` CI job.
- OpenCode receipts carry the shell tool's exit code, read from the result's `metadata.exit` (`exit_source: response`); a result without one records `unknown` as a verification gap.
- `plan-review` gains an OpenCode lead route: the Codex CLI supplies the engineering review and the Biomni MCP the biomedical one, under the same user consent and byte-bound send rules.

### Changed

- `gate_run.py` derives an OpenCode post event's hook event name from the launcher action before normalizing, so a failed post is read as `PostToolUseFailure`.
- `tests/test_versions.py` covers `opencode/package.json` as a fourth manifest, and the OpenCode adapter's reply buffer is decoded once so a multi-byte card glyph split across chunks cannot corrupt a card.

## [0.9.76] - 2026-10-17

Python 3.9 is now the minimum; 3.6 is no longer supported.

### Changed

- Hooks and skill commands run through `hooks/py.sh`, which uses `MYCELIUM_EXTRA_PYTHON` if set (as is), else `python3` when it is 3.9 or later (skill commands only, so an activated environment keeps its packages such as h5py), else the newest `python3.N` on `PATH` (3.14 down to 3.9). On RHEL 8, where `python3` is 3.6, this finds `python3.11` or `python3.12` without setup. A skill command with no Python 3.9 or later stops with one line naming the Python found.
- With only an older Python, `hooks/gate_run.py` says so on every hook in a repository with `gate.json` and follows its `on_error`: by default the call goes through with the message, `deny` blocks every tool call. Repositories without `gate.json` stay silent.
- The gate reads `sh <plugin>/hooks/py.sh [--hook] ARGS` as `python3 ARGS`, so the launcher is no way around it (a `py.sh` under a gated path stays a gated script).
- CI: the 3.6 leg is replaced by `python:3.9-bookworm` under `LC_ALL=C`. The test that compiled every script on Python 3.6 is replaced by one that runs `gate_run.py` under `/usr/bin/python3.6` when it exists.

### Fixed

- The Sphinx build failed on two links to pages outside the site; they now point to GitHub.
- `tests/e2e/ablate.py` crashed under the C locale on Python 3.6 while reporting a failing case.

## [0.9.75] - 2026-10-17

Execution fidelity: the source-verified roadmap of 2026-10-16 (change sets C01–C13, findings F01–F11). Tracker and evidence: [docs/roadmap/07-execution-fidelity.md](docs/archive/roadmap/07-execution-fidelity.md).

### Added

- Immutable approval instances (`approval-instances/<hash>/<instance_id>.json`); `approvals/<hash>.json` stays the newest instance's view and gains `instance_id`. Same-prose reapproval with new pins makes a second instance instead of overwriting the first (F04). `verify --instance` checks one instance; runs under an older one are history.
- Launch attempts: `attempt_id`, `call_id`, `started`, `cwd` and a before snapshot of declared outputs. Two identical launches without a call id are `ambiguous` (F05); launches never taken are kept in `launches/abandoned/`. Receipts carry `launch_match`, `approval_instance`, `outputs_changed` and `outputs_observation`.
- Two optional plan blocks, frozen by approval: `<!-- validation-bindings -->` (approved checks; their files are pinned; a changed expectation denies the launch) and `<!-- exact-execution -->` (argv and cwd of reportable steps; `operational` flags may vary; a changed analytical argument is denied, F09). Plans without them keep the broad grant, and the card says so (`CAN RUN (in full) · broad grant: any arguments`).
- verify: a Validation section judges each bound check passed, failed, not run, unsupported, changed, unattributable or stale (a later attempt changed the outputs it judged) (F06); a Recovery section shows every attempt of a step, so an earlier failure stays visible after a changed retry (F08); a Scope block and a qualification table (authorization, completion, code and input identity, lineage, required validation, claim linkage, no blocking finding, no open gap) with `--require-reportable` (exit 3 when not qualified): a qualified run is always `CONFORMS`, and a folder or glob output with nothing written, or an instance prepared before readiness was recorded, is not established; a failure under an earlier approval instance stays named; claim coverage counts; `stale --content`; rerun evidence (declared, attempted, reproduced; nothing is launched).
- Output producers are graded: `evidence_method` (`attempt-observed`, `workflow-record`, `lineage-record`, `timing-only`, `none`) and `strength`; only `supported` names a producer. Mycelium lineage can confirm or contest a producer, never establish one alone. The bundle TSV gains the two columns (older bundles read as legacy).
- verify reads `gate-errors.jsonl` inside the plan's window: an error there is a gap (F07). Gate errors now record `host`, `session_id` and `call_id`.
- data-contract-check: `sample_alignment`, `identifiers` and `h5ad_layer` kinds, `--result-json`, and a strict CSV/TSV reader backported from Mycelium: a ragged row or an unterminated quote blocks (F11).
- Scoped exploration: `allow explore <plan hash>` limits the development grant to an active approval of the session; out-of-scope gated paths are denied and protected-file changes are surfaced; `stop explore`. Explore attempts are kept with their code version and never satisfy a check or own an output.
- Review consent bound to packet bytes: `review_packet.py prepare|preview|verify`, and the gate records consent only when the user types `send packet <digest>`.
- `gate_init.py --diagnose` (read-only), an evaluation scaffold in `tests/eval/` (scorer only on saved adjudications), and e2e cases F-01 to F-11, V-DC08 to V-DC11 and V-02c with controls; ablations A-5 to A-7.

### Changed

- `pins_checked` is true only for a receipt matched to its launch; a Post without a Pre no longer claims checked pins (F02).
- Approval differences compare whole cells, removed and reordered rows and the two plan blocks before the card truncates anything (F03).
- A quoted input path with spaces is pinned whole (F10).
- A single timestamp candidate is a gap, not a producer (F01, timing-only case). Tests that credited outputs by timing now use a matched Pre, write and Post.

### Migration

New fields are additive. An approval without `instance_id`, a receipt without `launch_match` and a bundle without the producer columns are read as legacy with the weaker meaning ("launch link not recorded"), never upgraded. No state needs converting.

### Known limits

- An unobserved process that writes a declared output between a matched Pre and Post is still graded `attempt-observed`; the report says the output changed during the attempt, not that the script wrote it.
- The `note_first_runs` lock falls back to the old unlocked update on a symlinked state folder.
- A scoped explore grant outlives its approval's expiry (it is never broader than the plain grant).
- `--diagnose` mirrors the gate's config rules rather than importing them.
- Mycelium's manifest session id seldom joins with a gate attempt, so lineage often stays unused.
- On a host that sends no call id, a launch whose Post never arrives makes identical retries `ambiguous` until it is abandoned; qualification only, never a denial. Claude Code and Codex send call ids.
- Any `<!-- validation-bindings` or `<!-- exact-execution` text in a plan is parsed as the block, including a quoted example; a malformed one makes the plan unapprovable until it is fixed.
- `prepare` refuses `.env` files and types outside its code-and-document list only; a table saved as `.txt` or a secret in a `.yaml` attachment is listed by the scan, not refused.
- Not qualified here: native Claude/Codex hosts, real model journeys, human adjudication, external reviewer calls and the Python 3.14 leg.

## [0.9.74] - 2026-10-17

### Added

- `verify runs [PATH]` lists the runs in a results folder (default: `results/` of the newest approval's analysis): name, version, kind, status, last changed (the newest file inside, not the folder), a content id, and the label's `why`, read from each run's `RUN.txt` or a sibling `<run>.RUN.txt`. It writes nothing. A run without a label is a gap; a name with `final`, `complete` or similar is a note; a run that looks superseded by a later version of the same slug and kind is only suggested, never marked. A "Citations" section checks the `data/` and `code/` symlinks that point into another analysis's run: unlabelled, superseded, failed, scratch or dangling is a gap, and a run changed after the approval is noted. `check` and `status` are unchanged.

## [0.9.73] - 2026-10-17

### Added

- Approval latency log (roadmap D10). Every `approve plan <hash>` appends one line to `approvals.jsonl` in the gate state folder: the hash, session, when the plan was shown and approved, the seconds between, the plan's step rows and length. It is only recorded, never shown or acted on, and a failed write does not stop the approval.
- `"checkpoint_steps": N` in `gate.json` (off by default). For a plan with more than N step rows, `approve plan <hash>` first asks which step number makes one quoted Choice; the answer is `approve plan <hash> <number>`. The question comes from the plan table, not a model; it is the same one each time it is asked, a wrong number re-shows that row and asks again, and nothing is ever denied. A plan with no Choice cells is asked for the step that names its first script or path.

## [0.9.72] - 2026-10-16

### Changed

- The capacity and diary hook registrations (SessionStart, SubagentStart/Stop, PreCompact, SessionEnd, and the all-tools PreToolUse matcher) are no longer in `hooks/hooks.json` and `hooks/codex.json`, which are as in 0.9.70 again. The feature is an unqualified draft; the registrations are kept in `hooks/capacity-hooks.json` to merge in once native lifecycle checks pass.

### Known limits

Found by the review of the 0.9.71 audit fixes and left open on purpose; none is a regression from 0.9.70.

- `env -C "$PWD/x" python ...`: the folder is a shell expansion, so the call is recognised but not gated, and no coverage gap is shown.
- `sbatch --wrap='python x.py'` is allowed when one plan names the script and a different plan names `sbatch`; the check at launch does not require one plan to name both, though the receipt does.
- A pending plan saved by an older version, interrupted before it was prepared, still counts as approvable (entries without the `ready` field are treated as ready).
- Capacity notes: with capacity on, the gate's state protection denies a Write of capacity's own recovery note (audit finding D-01).

## [0.9.71] - 2026-10-16

### Added

- `"max_runs_per_approval": N` in `gate.json` (roadmap D11). After N gated runs under one approval, the next is denied until the plan is approved again, and the denial lists what differs from the first of them (commit, uncommitted changes, script content). Explore runs and `command -v` lookups do not count; the approval file is never changed; `verify list` and `verify status` mark an approval that reached the limit. Unset means no limit and no change in behaviour; an invalid value is ignored with a notice.

### Fixed

From the 2026-10-16 feature stress audit and the independent approval and execution-evidence audit (`ME-01` to `ME-11`); each fix has a regression test.

- A shell call that joins commands (`&&`, `||`, `;`, a pipe) no longer gives each script in it the call's overall exit status: the runs are recorded with an unknown status and `verify` reports a gap (`ME-01`).
- A failed command receipt (`snakemake`, `sbatch`, a script run through a granted folder) now blocks in `verify`, an unknown exit status is a gap, and a folder the plan grants with no recorded run is a gap; a later run of the same command supersedes an earlier failed one (`ME-02`).
- Reapproving a plan with changed inputs no longer counts the earlier runs as evidence for the new pins; a skipped pin stays a gap; an output with several timestamp-compatible writers is a gap instead of being credited to one run (`ME-03`, `ME-06`, `ME-08`).
- `conda run -p`, `uv run --project`/`--python` and `env -C <dir>` are no longer missed by the gate; known option values of `env`, `uv`, `conda` and `srun` are read before the command is classified (`ME-04`).
- Paths with spaces in `Inputs:` and in steps are pinned and approved under their real name (`ME-05`).
- A plan is approvable only after its pins, scripts and card are prepared (`ready` in the pending entry; entries without it stay approvable), so an interrupted preparation cannot approve empty pins; the approvals that let a launch through are saved with the call, so its receipt keeps its plan after the approval expires or another plan is approved meanwhile (`ME-07`, `ME-09`).
- A claim against a table with a header and no rows is an unverified gap, not a crash (`ME-10`). `gate_diff.py` compares each side with its own plugin context and checks the intended differences exactly (`ME-11`).
- Provenance files are saved as one recoverable bundle; `idea` captures and `new-analysis` scaffolds are published atomically; `data-contract-check`, `decision-status`, `init` and `plan-review` refuse malformed input instead of passing it; the draft `capacity` and diary hooks keep recovery state.

## [0.9.70] - 2026-10-16

### Added

- `plan-review` pre-send check (`scripts/presend_check.py`, roadmap C3). Before the packet is shown to the user, it flags likely secrets, contact details, home paths and the participant IDs found in the tables the plan names under `Inputs:`. Flags with an empty `redactions:` exit 3 (do not send); with `redactions:` filled in they exit 2 (the user decides); a clean result says it is pattern-based. Matched values are masked. The audit and its gap list are in `docs/design/c3-plan-review-redaction-audit.md`.

### Changed

- The `plan-review` contract defines the `redactions:` entry shape, extends the exclusion list, and says Codex can read the repository beyond the packet, so it should run on a data-free copy when the repository holds participant-level data. The check's result is part of the reviewer status.

## [0.9.69] - 2026-10-16

### Added

- `init` prints one `note:` line when the Mycelium that `.mycelium/plugin-root` points at is not 0.6.0 or 0.7.2 (the versions Extra was checked against), or when its version cannot be read. It says nothing without Mycelium and never writes Mycelium's files. The tested versions are stated in `docs/mycelium-integration.md` (roadmap A5).
- `docs/example.md`: one real session on the fixture project, from the grill prompt to the verify report. `tests/e2e/make_example.py` regenerates it and `tests/test_example.py` keeps what it quotes in step with the code. It is linked from the README (roadmap A6).

### Fixed

- The approval card no longer shows one language's lint gap on the other language's steps: a missing R linter used to mark Python steps `not checked`.

## [0.9.68] - 2026-10-16

### Added

- `"lint_before_stop": true` in `gate.json`. When a turn would end while scripts the agent wrote this session still have open lint-on-write findings, the Stop is blocked once per change with the findings as the reason, so the agent fixes or waives them in the same turn. It never blocks twice in a row (`stop_hook_active`) and needs `lint_on_write`. Off by default.

## [0.9.67] - 2026-10-16

### Added

- `"lint_before_run": "warn"` or `"block"` in `gate.json`. When a gated run starts (explore runs included), a script it uses that lint-on-write recorded with open findings, and that has not been edited since, is reported to the user and the agent (`warn`) or denies the run (`block`). It reads the records of any session and runs no linter. Off by default; any other value is ignored with a notice.

## [0.9.66] - 2026-10-15

### Added

- Lint on write. A PostToolUse hook on `Write`, `Edit`, `MultiEdit`, `NotebookEdit` and (Codex) `apply_patch` runs scilintr on the gated scripts just written, in one call per patch with an 8 s limit per subprocess and a shared 16 s subprocess budget, and gives the agent their open findings as context, once per change. It never blocks. What scilintr could not check, including a script that does not parse under the hook's Python (3.6 on some clusters), is reported once per session as not clean, never silently skipped. Files beyond the five-file patch limit are reported as unchecked. Findings are kept per script, so parallel writes to different scripts do not lose each other, and text from the linter is cleaned and cut. The Stop hook tells the user, once per change, which scripts written this session still have open findings. Off with `"lint_on_write": false`. Mycelium's "lint after every write" rule is otherwise prose.

- `"on_error": "deny"` in `gate.json` blocks every tool call the gate could not check after an internal error, including a `gate.py` that fails to load. The default stays fail-open. Errors are recorded in `.mycelium-extra/gate-errors.jsonl` when it can be written; a failed write never changes the decision. An invalid value is ignored with a notice.

### Fixed

- Python 3.6 under `LC_ALL=C`: the gate test reads the handoff skill as UTF-8, and the verify shorthand test accepts the report's backslash-escaped output.

## [0.9.65] - 2026-10-14

### Fixed

- Verify reports NaN and infinity output cells as unverified claim gaps before numeric comparison or percent conversion. Reports retain the cell value and location, and finite mismatches still block. Regression coverage includes all comparisons, percent claims, a JSON cell, planted defect V-31 and guard ablation A-4.

## [0.9.64] - 2026-10-14

### Fixed

- Quote verify's skill description so the `Subcommands:` colon parses as YAML text. A focused stdlib regression checks the quoted scalar.

## [0.9.63] - 2026-10-11

### Added

- `idea` skill: park a passing idea in one line, with no questions. It writes `todo/<slug>.md` and one `todo/TODO_REGISTRY.md` row (priority `idea`, status `open`) in Mycelium's todo format, replies with one line, and touches nothing else, so a plan waiting for approval stays approvable (tests in `test_gate.py` and `test_codex_gate.py`). It uses Mycelium's `upsert_table_row.py` when that runs, and a plain edit when it does not (the script needs Python 3.7, and system `python3` here is 3.6).
- `idea-triage` skill: ranks the open ideas in `todo/` by impact (two axes by idea type), the things that must go right, the riskiest assumption (1 to 5, months to test), and a search of existing findings; names the cheapest go/no-go test for the top idea; shows a ranked table with a `park all` option and waits for the user's choice. Rubric adapted from Fischbach and Walsh (2024), *Cell*.

## [0.9.62] - 2026-10-11

### Added

- scilintr integration, in four parts. (1) `gate_init.py --tools` finds the Python `scilintr` and an `Rscript` whose R has the package (`--scilintr`, `--rscript`, `$MX_SCILINTR`, `$MX_RSCRIPT`, then `PATH`), checks that each works, and records them in `.mycelium-extra/tools.json`; `verify` and the card read it, so a cluster where neither is on `PATH` no longer gets a lint gap on every plan. (2) The approval card adds a `- lint:` bullet under each step that names existing code (`clean`, `2 open (R002, R011)`, `not checked (...)`), from the same run `verify` does; show only, never blocking, off with `"card_lint": false`. The Stop hook timeout is 30 s. (3) `verify` runs scilintr a second time with waivers off and lists each suppressed finding with its waiver and reason in the report and `lint-<hash>.txt`; an R waiver with no reason (R's scilintr accepts one, Python's does not) that suppresses a finding blocks. (4) The R scaffold stub opens with a `scilintr stage` line telling the user how to set `# STAGE:`; it sets none.

- The approval card's step list is now a top-down `Sequence`: each step (`↓ 2 fit.R*`, `*` = a default decided) with bullets for its choice and who decided it, what a default assumed, and its check. It replaces the old `Procedure` list. No card line is longer than 250 characters, except a `CAN RUN` grant and a script-diff line, which are never cut.

## [0.9.61] - 2026-10-08

### Fixed

- A Slurm job's state reached the `verify` report only when its `sbatch` receipt named a planned script. 59 of 86 real `sbatch` receipts name none (`$dir`/`$R` paths, `--wrap` from before 0.9.x, or only the `.out`/`.err` files B3 stopped counting), so failed jobs were invisible. `verify` now also reads the job's `WorkDir` and `SubmitLine` from `sacct` (retrying without them on a Slurm older than 20.11): a job whose recorded `sbatch` line names a planned script counts as that script's run. A job that names no planned script and did not complete is a gap, and so is a job ID recorded for different `sbatch` commands (an older gate gave several `sbatch` calls in one command the first ID). Array jobs (`N_1`, `N_2`) were never found by `sacct`; their tasks are now combined, and the worst state wins. Checked on 99 approved plans from `scale` and `bmv_pilot_cytof_integration`: no status changes; 11 planned-script rows now show their job (9 COMPLETED, 2 FAILED), and 23 unmatched jobs that did not complete are new gaps. Defect V-30.

## [0.9.60] - 2026-10-08

### Fixed

- A brace group with no comma on an `Outputs:` line (Snakemake's `results/{sample}.tsv`) was read as the literal path `results/sample.tsv`, which looked real on the approval card and would be a false "does not exist" gap in `verify`. It is now read as `*`, like `<sample>`. None of the 97 approved plans in `scale` and `bmv_pilot_cytof_integration` has the form. A Snakemake regex wildcard (`{sample,[A-Z]+}`) has a comma and is still split. `gate_diff` 163/163 identical.

## [0.9.59] - 2026-10-08

### Fixed

- `Outputs:` shorthand was read literally: `flashier_{hsc,gdt}_{fit,summary}.rds` became the fragments `flashier_` and `.rds`, and `…_meta.csv` became `_meta.csv`, each a false "does not exist" gap in `verify` and a fragment on the approval card's Writes line. The gate and `verify` now share one reader (`gate.read_outputs`): `{a,b}` lists are expanded (at most 200 paths a word), a `<name>` placeholder is read as `*`, globs stay whole on the card, and a word starting with `…` or `...` is set aside. The card adds "Shorthand, not read: …; name the full path", and `verify` gives one gap per such word. Grill now asks for full paths or `{a,b}` lists. Checked on 97 approved plans from `scale` and `bmv_pilot_cytof_integration`: 6 `verify` reports change, no status changes; the fragment gaps are gone, and in 3 plans the real files are now found and attributed. Folderless names in prose (`_dream_priors.csv` in 93f5d9f2) are still gaps. The card's Writes line changes on 14 plans, 8 of them only because globs are no longer split. `gate_diff` 163/163 identical. (B2)

## [0.9.58] - 2026-10-08

### Fixed

- `verify` counted every existing file the plan table names as a planned script. A log a step only reads (`logs/fit.log`) was then matched in the Snakemake rule that writes it and blocked as "edited after its Snakemake run"; a README or a Slurm `.out`/`.err` gave a "no run under this plan" gap. A planned script is now a path with a script extension, a `Snakefile` name, or a `#!` first line, so `.sbatch` jobs and `Snakefile.*` stay scripts; another named file is neither a script nor a folder. Checked on 95 approved plans from `scale` and `bmv_pilot_cytof_integration`: 8 reports change, by removals only (13 script rows, 11 gaps, 1 block, in scale 781c90d4); no status changes; the 10 plans naming `.sbatch` or `Snakefile.*` files are byte-identical. (B3)

## [0.9.57] - 2026-10-08

### Changed

- Only a plan table's Step column grants a run. A path or command word in a Choice or Validation cell no longer approves it, so a script named as a check or a choice cannot slip through approval. A table with no Step column in its header (or no header) grants from every cell but Source, as before. The card's "In prose only, not authorised" line is now "Outside the Step column, not authorised" and also lists scripts named only in Choice or Validation cells. `verify` keeps reading every cell but Source (`plan_table(..., every_cell=True)`), so its reports on older plans do not change. Checked on 95 approved plans from `scale` and `bmv_pilot_cytof_integration`: all have a Step header; 5 (approved 2026-10-01 to 10-03, past the approval window) would lose a grant, each from a Choice cell; `verify report` on those 5 is byte-identical before and after. Grill now says to name every run in its Step cell.

## [0.9.56] - 2026-10-08

### Fixed

- The 150-word brief limit (0.9.54) could squeeze out lines the gate and `verify` read. Now the `Inputs:`, `Outputs:`, `Facts:` and `Plan status:` lines and the failure-mode guards do not count and are never cut, and Evidence bullets that name a failure, a flag or an unverified fact are always kept (the card quotes them). Evidence reads "one bullet per fact you keep".

## [0.9.55] - 2026-10-08

### Changed

- The approval card adapts to its length. Past 35 lines it shows a digest: each step on one line (step, first sentence of the choice, who decided), the check only where a default decided, Reads and Writes as counts, and no diff. Baseline, changed-script warning, flagged Evidence and the full grant list stay. `card <hash> checks`, `card <hash> diff` and `card <hash> full` show the rest; the hook blocks that prompt and answers it, so the agent never sees it. Step cells no longer show an interpreter's absolute path (`/…/envs/R4_51/bin/Rscript` reads `Rscript`), and paths inside the project read root-relative. Checked on 86 approved plans from `scale` and `bmv_pilot_cytof_integration`: 54 became digests, the median card fell from 40 to 31 lines and the longest from 83 to 43 (its 12 grants stay in full), the grant list is identical to the full card's on every digest, and no card under the limit changed length. Nothing authorised changes.

## [0.9.54] - 2026-10-08

### Changed

- `grill` writes a brief of at most 150 words (was 200–500), plus the plan table and the quoted question, which do not count. One short line per section; Evidence keeps only the facts the plan's choices rest on, and the user asks for more if needed.

## [0.9.53] - 2026-10-08

### Changed

- `handoff` keeps a grill plan that is waiting for approval word for word. Before, it summarised the plan into `HANDOFF.md`'s 80 lines, so after `/clear` the table, choices, checks and labeled defaults were lost, and the old hash approved nothing in the new session. Now the skill finds the plan the gate stored at Stop (by content, so a parallel session cannot swap it), writes a `## Pending plan` pointer with the hash and a command that prints it, and the resume prompt has the new session print it unchanged. The gate then shows a fresh card on current pins in that session; the same text gives the same hash, and a different hash tells the user the reprint changed the plan. Without the gate, the whole brief goes into `HANDOFF.md` and does not count toward the line limit. Approval stays per session; the gate is unchanged. A gate test runs the skill's own two commands: the gate allows both, and the reprinted plan is approvable only in the session that showed it.

## [0.9.52] - 2026-10-06

### Added

- The approval card warns when Mycelium shares the repository (`.living/` exists, inside a git repository) but `.mycelium-extra/` is not git-ignored: Mycelium's stop check counts `git status`, so the gate's receipts would look like session changes. The line sits under the card's first line, on both the new and the old card, and says to add `.mycelium-extra/` to `.gitignore`. It never blocks. Nothing else changes: the 56 approved plans of `scale` and `bmv_pilot_cytof_integration` render byte-identically, since both repositories already ignore the folder. Found while checking that Extra and Mycelium's hooks do not interfere (both plugins' hooks run in parallel on one repository, and the gate allowed every `.living/` and `.mycelium/` write Mycelium's protocol asks for).

## [0.9.51] - 2026-10-06

### Changed

- On the approval card, the diff of changed scripts moves from the top to the bottom. The "Scripts changed since last approved" summary stays near the top; up to 30 diff lines (then "… and N more diff lines") now follow the Reads and Writes lines under "Diff of changed scripts", just above `approve plan`, so the question, goal, steps and grants come first. Nothing authorised changes, and the card for a plan without Step and Choice or Validation columns is byte-identical. Checked on 56 approved plans from `scale` and `bmv_pilot_cytof_integration`: the same lines on every card (plus the one heading), `approve plan` last, the `Question` line at line 10 (median) instead of 41, and a maximum of 81 lines instead of 80.

## [0.9.50] - 2026-10-06

### Changed

- `verify` names the script behind outputs it cannot tie to the approved plan's own runs, and reports them once per producing run and folder. Before, each file got its own "likely written by" line, and the line named only the first 80 characters of the command, so a long interpreter path hid the script. Now a run whose command is cut before its script reads "(script `path`)", and 2 or more such files in one folder give one gap: "N files in `folder` were likely written by <run>: `a`, `b`, `c` and N more" (outputs tied to no run group by folder the same way). One file keeps the old text. Status, `block` findings and the Outputs table are unchanged. Checked on 56 plans from `scale` and `bmv_pilot_cytof_integration`, old code against new on the same repos: outputs, status and every other finding identical (apart from the added script note); 9,883 per-file lines became 466 grouped lines covering 9,826 files plus 57 single files.

## [0.9.49] - 2026-10-06

### Changed

- The approval card opens with what is new since the newest earlier approval that covers or writes the same paths, of any age (not only the last 24 hours): each pinned script and input as `SAME`, `CHANGED` or `NEW`, taken from the earlier plan's pins or, for plans approved before script pins existed, from the receipts of its runs, plus whether the objective and each step row are unchanged. With no earlier plan it says "no baseline" and why instead of implying nothing changed. Re-showing a plan that was already approved compares it with that approval. Checked on 55 approved plans (each rendered with only the approvals before it): 40 found a baseline, 15 said "no baseline", none failed; median 39 lines, maximum 75 when several scripts changed.

## [0.9.48] - 2026-10-06

### Changed

- The approval card describes the plan instead of listing its files. For a plan whose table has a Step column and a Choice or Validation column it shows the question, the goal, the `default:` steps to confirm, each step with its choice, who decided it and its check, the Evidence lines that name a failure or a flag, and `CAN RUN (in full)`: every gated script, folder and command the table lets through, never collapsed or capped. Inputs and outputs become counts under a shared folder, a repeated path prefix is written once, steps the agent marks `(done)` read "agent says: done", and scripts the plan names only in prose are listed as not authorised. Text quoted from the plan has control characters, markup and the phrase "approve plan" removed. A plan without those columns keeps the old card. `grill` now asks for plain-language Choice and Validation cells. Checked on 55 approved plans from `scale` and `bmv_pilot_cytof_integration`: the card's grants equal the gate's own for every plan, with a median of 36 lines (maximum 49).

## [0.9.47] - 2026-10-06

### Changed

- When `verify` finds a script edited after its run, the finding now says whether an approval covers the script's current version: a plan pinned it, it ran under a plan approved after the file was last modified (by file time), it ran only under a plan approved before that, or it has not run under any plan. The status stays `DOES_NOT_CONFORM` in every case. On `scale` and `bmv_pilot_cytof_integration` none of the blocks was covered, so an edit made between a plan's approval and its run now reads as an unapproved change instead of looking superseded (M8-T03, defect `V-27`). A Snakemake-run script's finding is unchanged, since no fingerprint of it is recorded.

## [0.9.46] - 2026-10-06

### Fixed

- A plan table may name a script by its absolute path or its root-relative path; the gate and `verify` now treat an absolute path inside the project as the same script as its relative form. Before, `verify status` and `verify report` crashed with `Can't mix absolute and relative paths` when one plan used both forms, and a plan naming a script only by absolute path did not approve running it by relative path. A path outside the project still approves nothing. `grill` now asks for plan paths relative to the project root. Found by running `verify` on `bmv_pilot_cytof_integration` (M8-T03, defect `V-26`).

## [0.9.45] - 2026-10-06

### Changed

- The approval gate pins each approved script's content and blocks a gated run whose script changed since approval, so an agent cannot edit an approved script and re-run it without you. Scripts the plan table names are pinned when the plan is shown; any other covered script, such as one written later, is pinned at its first run. A notebook is pinned by its code cells, so running it does not count as a change. The approval card shows what changed as a diff of up to 30 lines. On by default; set `"pin_scripts": false` in `gate.json` to turn it off. Only the script a command runs is checked, not files it sources or imports.

## [0.9.44] - 2026-10-06

### Changed

- `grill` opens its first question with a one- or two-sentence reminder of what the task is, restating only what the invocation, the handoff, or you already said. It still drafts no goal, claim, or result for you to react to.

## [0.9.43] - 2026-10-06

### Added

- Codex approval hooks: plan registration, approval, pinned-input checks,
  exploratory grants, state protection for `apply_patch`, and run receipts.
  Receipts identify the Codex host. Missing exit metadata stays `unknown`;
  Codex 0.160.0 sends output without exit codes, so verification reports a gap.
- Sphinx documentation built from the existing Markdown, with search,
  Mermaid diagrams, installation and host compatibility instructions, and
  a GitHub Pages workflow that checks pull requests before deployment from main.

## [0.9.42] - 2026-10-05

### Fixed

- `verify`'s `.qmd`/`.Rmd` chunk lint handles four cases it missed (roadmap E5). An `engine=` chunk option now picks the language: `{r engine="bash"}` is skipped like `{bash}` instead of linted as R, and `engine="python"` is linted as Python. A file pulled in with `child=` (or Quarto's `#| child:`) or `knitr::read_chunk()` is found relative to the document and linted under its own path, also outside the analysis folder; a path that is not a quoted string, or that is not found, is a gap. A document set to `eval: false` is linted, as `eval=FALSE` chunks already were.

## [0.9.41] - 2026-10-05

### Changed

- `harden` says what to do with a candidate that places its check in analysis code (roadmap E8): it still qualifies when the check reads a file, is shown with "(check moves to a test)", and its assertion goes into a test that reads the same file, leaving the script untouched. A check on a value only the running script holds is skipped with the reason, since it belongs to a grill plan and a re-run.

## [0.9.40] - 2026-10-05

### Fixed

- `verify explore` says "script `<path>` not found when this ran" for an explore run of a script that did not exist, instead of "deleted since this run" (roadmap E7). The Stop hook's explore notice now names each command once, with a run count, as `verify explore` does; the leading count is still the number of runs.

## [0.9.39] - 2026-10-05

### Fixed

- `verify` no longer reports R code clean that scilintr never linted (roadmap E6). scilintr 0.1.1's `main()` reads only its first argument, as a project root, prints findings without a column, and always exits 0, so every R script, R notebook and `.Rmd` chunk verify passed it came back "clean". verify now copies the R code to one folder and runs `scilintr::lint_project()` on it through its own `Rscript -e` expression, which prints each finding in the format verify reads and exits 1 on findings. Cross-file R rules now run (scripts keep their repository paths in the copy, so `source()` between them resolves), and `.r` files are linted. Each R file is parsed first, and one that does not parse, or that verify cannot read, is a gap: lintr reports a parse error as a finding, but a nearby `ANALYSIS_OK` waiver drops it.

## [0.9.38] - 2026-10-05

### Changed

- `verify`'s skill description is about half as long (897 characters), so the skill listing no longer cuts it off, and it names the `multiplicity` and `explore` subcommands and the pip record.

## [0.9.37] - 2026-10-05

### Added

- `verify` records pip packages in a run's conda env (roadmap E1). It reads the env's `site-packages` for the Python packages conda did not install (not in any `conda-meta` record's files, or reinstalled since, so `INSTALLER` is no longer `conda`) and writes `provenance/pip-<hash>.txt`, one requirements block per env, noting a name also in `conda-meta` and a non-pip installer; a git install is written as `name @ git+<url>@<commit>`, and an editable or local-path install is commented out with its path, since `pip install -r` would look it up on an index. A `conda-lock.yml` still replaces the conda package list but no longer hides pip packages. A pip folder newer than the env's last run, or one without a readable name and version, is a gap. Fixture case V-25. The Snakemake per-rule envs are a new roadmap task, E1b.

### Changed

- With a `conda-lock.yml`, a run's conda env that verify cannot find is now a gap (its pip packages were not recorded); it was silent before.

## [0.9.36] - 2026-10-05

### Added

- `verify multiplicity <hash>` shows what was tried before a plan was settled (roadmap D4). A counts line, then one timeline, oldest first: each earlier approved plan that names one of the plan's scripts or outputs, with its changed Choice cells (so the tests, models and thresholds tried are named), each explore run and each run under an earlier plan or this one, with its command, exit status, and `other code version` when its script differs from the one this plan last ran. Counts come only from receipts and approvals; a run whose plan has no approval on file is counted as a gap, and the view judges nothing. Fixture case V-24: three explore runs and two α revisions before the approved plan.

## [0.9.35] - 2026-10-05

### Added

- `grill` asks for your question first (roadmap D8). Before reading anything, it asks in one free-text message, with no drafted options, for the question in your own words and the claim you hope to make (for a software task, the goal and the result you hope for). It skips what the request already states, the question does not count toward the five-question cap, and the brief opens with the answer quoted, or with `> Question: not stated (the user declined).`
- Provenance tags on facts (roadmap D7). Each Evidence bullet in grill's brief ends in `[human-stated]`, `[agent-derived: <path>]`, or `[agent-asserted: <source>]` (`none` without a source), followed by a `Facts:` count line. `verify` counts the tags in the frozen plan's Evidence and in the analysis doc's Key Findings and flags an untagged fact, an `agent-derived` one without its path, and an `agent-asserted` one without a source, all as info. After a planned run, the gate's notice asks for the tag at the end of a Mycelium finding's ledger Result cell, which Mycelium does not parse; the new-analysis Key Findings hint asks for it too. The fixture's Key Findings are tagged.

## [0.9.34] - 2026-10-05

### Added

- `verify` checks claims (roadmap D1). Each `<!-- claims -->` block in the analysis doc (`<NAME>.md`), in a Markdown output, or in a `--claims` document lists values with the output cell each came from (`8 | outputs/summary.tsv n_hits`). A value its cell contradicts after rounding blocks, and so does one read from an output an explore run wrote; a claim whose cell cannot be found is a gap. A table with more than one row needs a row label, so a common value such as 0.05 never verifies against some row of a column. Numbers near the block that it does not cover are listed as info. The report has a `## Claims` section, and the fixture's Key Findings carry a block (cases V-21 to V-23; V-09 now blocks).
- GitHub Actions CI (`.github/workflows/ci.yml`): every test file, the ablations, a manifest-version check and a link check, on Python 3.6 (`python:3.6-bullseye`, `LC_ALL=C`) and 3.14; pull requests also run `gate_diff.py` against their base commit. `tests/check_links.py` exits 2 when given no file and skips `@@...@@` template placeholders. Roadmap A2, pending its first run on GitHub.
- The C1 defect catalog (`tests/e2e/defects.py`): 49 planted defects across the data, gate, verify, sweep and memory layers, each run alone on a fresh copy of the fixture project, with catalog tests that tie every defect to a checklist row and fail if a tool the checklist credits catches none. Six are known misses, where every tool reports success and the results are wrong. `tests/e2e/ablate.py` disables three guards in patched copies and checks that their cases fail. Roadmap C1 is done.
- `hooks/tests/gate_diff.py` has 12 more scenarios: the three E2 commands that name the state folder only in text, each with a write twin that must still be denied, and a post event for each hook event shape (success, background start, interrupt, `Exit code N`, a bare failure, an abort). Roadmap E3 is done.

## [0.9.33] - 2026-10-05

### Fixed

- `verify` no longer counts a Snakemake rule's inputs as runs (roadmap E3b). A planned script that a rule only reads now shows `no receipt`, a gap. A rule is credited with the scripts in its expanded `shell:` command and with its `script:`/`notebook:` path, read from the record's `code`: the rule source in later 9.x releases (checked on records written by 9.27), or the string constants of the pickled code object before 9, read with `pickletools` and never unpickled. Early 9.x releases record only `shell:` commands, so a `script:` rule's script there shows `no receipt`.

## [0.9.32] - 2026-10-04

### Fixed

- Non-ASCII text no longer breaks anything on Python 3.6 with a non-UTF-8 locale (`LC_ALL=C`). Before this, the gate's Stop hook failed on any plan with an `α` or an em dash, so that plan could not be approved, and `verify write` crashed on it.
  - The gate reads each hook event as UTF-8, which is what Claude Code sends; before, 3.6 decoded it to lone surrogates.
  - Every text file the gate, `verify`, `init`, `data-contract-check`, and `new-analysis` read or write is `utf-8`. `verify` and `new-analysis` write with `surrogateescape`, so a non-ASCII analysis name or path is written as its original bytes; `new-analysis` no longer stops halfway through a scaffold.
  - `git`, `sacct`, and scilintr output is decoded as `utf-8`, with bad bytes replaced.
  - `verify`, `decision-status`, `data-contract-check`, and plan-review's `default_reasons.py` print non-ASCII to an ASCII stdout as `α` and so on, instead of crashing.

  On a UTF-8 locale nothing changes: `gate_diff.py` reports 148/148 identical under both `LC_ALL=C` and `en_US.UTF-8`. The end-to-end harness now sends events as raw UTF-8 and its plan has an `α`; a new `decision-status` test runs under an ASCII locale on any Python.
- `LICENSE` and `docs/roadmap/01-packaging.md` now spell the copyright holder "Mikhael Manurung", the name both plugin manifests already carry. `.claude-plugin/marketplace.json` names the owner `mdmanurung` and is unchanged.

## [0.9.31] - 2026-10-04

### Fixed

- `verify` and `new-analysis` no longer crash on a machine whose `python3` is 3.6 and whose locale is not UTF-8. `verify` wrote a middle dot in its report header, its `PROVENANCE.md` row, and its stale listing, which raised `UnicodeEncodeError` on an ASCII stdout; the separator is now `-`, and old `PROVENANCE.md` files still parse because the row is split on `|`. `new-analysis` read its templates with the locale's encoding and raised `UnicodeDecodeError` before writing anything; its reads and writes now name `utf-8`. `tests/test_end_to_end.py` passes as a result.

## [0.9.30] - 2026-10-04

### Added

- MIT `LICENSE`, named in both plugin manifests.
- `CHANGELOG.md`; a version bump now adds an entry here.
- Gate: the receipt hook also runs on `PostToolUseFailure`, so a failed command leaves a receipt with its exit code (`Exit code N`), `failed`, or `interrupted`; receipts gain `exit_source`, `error_line`, and `background`.
- `data-contract-check`: reads the `obs` of an `.h5ad` file through h5py (a gap without it); `batch_confounding` prints the batch-by-contrast table on every run and takes an optional `max_share` warning; exit 3 means a gap with nothing blocking.
- `plan-review` and `verify`: an advisory check that names each plan row whose `default:` has no reason, a reason under three words, or only an empty phrase such as `standard`.
- Tests: an end-to-end fixture project (`tests/fixtures/mycelium-project/`, simulated data and its generator) and a harness that replays the gate's hooks through a full grill-approve-run-verify chain.

### Changed

- `verify`: a run's exit 0 is taken from the hook event, so an ordinary run conforms; an `unknown` exit status is a gap; a run under Codex is stated to be unreceipted.
- The README is a landing page; skill, gate, Mycelium, and development details moved to `docs/`.
- The README summary table says that `plan-review` sends a packet to Codex and Biomni after you agree.

### Fixed

- Gate: a state-folder name that only reaches written text (`os.path.join(x, '.mycelium-extra')` passed to `.write()`, a `sed -i` script word) no longer denies the command; Python the running interpreter cannot parse is scanned token by token before the any-mention rule.
- Gate: `sbatch -D`/`--chdir` with `--wrap` resolves the payload's scripts against that folder, and the folder is no longer read as a gated path.
- Tests: the verify and gate tests hide the host's conda and virtualenv variables and `~/.conda`.

## [0.9.29] - 2026-10-04

### Added

- `grill`: an LLM failure-mode checklist (`skills/grill/references/llm-failure-modes.md`) with scenarios and a reference test.
- Docs: a Mermaid workflow diagram in the README, the improvement roadmap (`docs/roadmap/`), the C1 fixture-project design, and a committed `HANDOFF.md`.

## [0.9.28] - 2026-10-04

### Added

- `verify` lints the `{r}` and `{python}` chunks of `.qmd` and `.Rmd` files; findings cite the document's own line.

## [0.9.27] - 2026-10-04

### Fixed

- `verify` reports a `.py` script that does not parse as a lint gap, not clean.

## [0.9.26] - 2026-10-04

### Fixed

- Gate: code piped into a runner (`echo ... | python3`) is checked against the whole command again.

## [0.9.25] - 2026-10-04

### Fixed

- Gate: state-folder writes and inline runs are judged by what the code targets (per-segment heredocs, path strings in Python code, literal variables expanded, `-c`/`-e` gated only when it names gated code).

## [0.9.24] - 2026-10-03

### Added

- Promote explore runs: `verify explore` lists them and `grill` drafts a plan that re-runs them for approval.

## [0.9.23] - 2026-10-03

### Fixed

- Gate: the approve line has no Markdown bold, since notices are plain text.

## [0.9.22] - 2026-10-03

### Changed

- Gate: the approval notice is a card with the approve line and bulleted runs, pins, and outputs.

## [0.9.21] - 2026-10-03

### Fixed

- `verify` uses the session conda env only when a run declares no env.

## [0.9.20] - 2026-10-03

### Added

- `verify` records the packages of a run's conda env into provenance (`env-<hash>.txt`).

## [0.9.19] - 2026-10-03

### Fixed

- `new-analysis`: the notebook stub raises instead of asserting its input.

## [0.9.18] - 2026-10-03

### Added

- `verify` lints Jupyter notebook code cells.

### Fixed

- `verify status` shows an unchecked linter as a gap, not clean.

## [0.9.17] - 2026-10-03

### Added

- `verify status`: a table of plans, runs, verify status, staleness, lint, and manifest entry.

## [0.9.16] - 2026-10-03

### Added

- Ledger rows link to the approved plan; `verify stale` searches by plan hash.

### Changed

- A run plan's dry run goes under the first plan's approval; an ungated `snakemake -n` was reverted, since a Snakefile runs Python.

## 0.7.0 to 0.9.15 - 2026-09-30 to 2026-10-03

Summary: the skills, the approval gate, run receipts, pinned inputs, and `verify` were built up over these versions. There is no 0.9.13. See `git log` for details.

`verify` was first run on real receipts on 2026-10-02 (42 receipts, three plans, Rscript, sbatch, and Snakemake runs). The four bugs it showed were fixed the same day: a path only passed to other code counted as a run, Snakemake records beside planned scripts were missed, deleted scripts and code in output folders were misread, and the gate recorded a `command -v sbatch` lookup as a run.
