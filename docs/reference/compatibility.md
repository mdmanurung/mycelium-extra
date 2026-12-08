# Compatibility

This page declares the surfaces a user or a script can depend on, and says which of them a 1.x release keeps. Only two kinds of surface carry a promise today: the state files that [State files](state-files.md) marks Yes (UD-62), and the machine-read tokens in the tables headed "frozen" (UD-65). Every other table only declares a surface and is pinned to the code by `tests/test_frozen_surface.py`. The test states no promise.

## Policy

- **State files (UD-62, ratified 2026-12-01).** The files that [State files](state-files.md) marks Yes stay readable by every 1.x release. The page's own sentence: "The 1.x column was ratified on 2026-12-01 (UD-62): a file marked Yes stays readable by every 1.x release."
- **Schema marker (UD-63).** From 1.0.0-rc.1 the records listed in [Schema registry](schemas.md) carry an integer `schema_version`. A reader accepts a record that has none.
- **Machine-read tokens (UD-65).** Only the tokens a program parses are frozen: `Plan status:`, `Verify status:`, the status words, and the headings a hook parses. The wording and layout of cards, verify lines, handoffs and hints are free to change.

TODO-UD-62-MEANING: what the promise allows a later release to change is not decided.

## Frozen under UD-65: machine-read tokens

### (b) Plan status line

Source: `hooks/gate.py`, `PLAN_STATUS`. The gate reads one line of the plan text.

| Token | Role |
|---|---|
| `Plan status:` | the line label, matched with any case |
| `READY` | status word |
| `READY_WITH_ASSUMPTIONS` | status word |
| `DECISION_REQUIRED` | status word |

### (c) Verify status line

Source: `skills/verify/scripts/verify.py`. `verify` prints the line and `hooks/gate.py` looks for the text `Verify status` in its output.

| Token | Role |
|---|---|
| `Verify status:` | the line label |
| `CONFORMS` | verdict word |
| `CONFORMS_WITH_GAPS` | verdict word |
| `DOES_NOT_CONFORM` | verdict word |

### (k) HANDOFF.md heading

Source: `hooks/resume_run.py`, `handoff_problem`. The hook refuses to arm a handoff that lacks this heading.

| Heading | Parsed by |
|---|---|
| `## Next action` | `hooks/resume_run.py` |

## Frozen under UD-62: by link

- [State files](state-files.md): the files marked Yes in its 1.x column.
- [Schema registry](schemas.md): the two marker conventions and the records that carry `schema_version`.
- (j) The `gate.json` keys: [gate.json](gate-json.md). The ratified table says "Yes: the 23 keys".

## Declared and pinned, status not decided

Each table below is headed "1.x status: not decided (TODO-UD-62-SURFACES)". It lists what the code has today. `tests/test_frozen_surface.py` fails when the table and its source differ. No table here promises that the surface stays.

### (a) Typed commands

1.x status: not decided (TODO-UD-62-SURFACES). Source: [Commands](../commands.md), "Typed commands". The gate reads each from your prompt in `hooks/gate.py`, `hooks/focus.py` and `hooks/whereami.py`.

| You type | Meaning |
|---|---|
| `approve` | Approve the plan card shown last. |
| `approve plan <hash>` | Approve an older waiting plan card by hash. |
| `approve amendment <hash>` | Approve an amendment card. |
| `approve freeze <hash>` | Approve a freeze card: the pins become the scripts you reviewed. |
| `approve <number>` | Answer the comprehension question when `checkpoint_steps` is set. |
| `card <hash>` | Show the full card. Add `checks` or `diff` for one part. |
| `freeze <hash>` | Show the freeze card: scripts changed since approval, with diffs. |
| `allow explore` | Allow exploratory runs (prefixed `MYCELIUM_EXTRA_EXPLORE=1`) for this session. |
| `allow explore <hash>` | The same, limited to that plan's analysis paths. |
| `stop explore` | End the explore permission. |
| `gate off`, `gate on` | Switch the whole gate off or on. While off, nothing is checked or recorded. |
| `/goal <condition>` | Claude Code command. The gate pauses itself until the goal ends. |
| `send packet <12-64 hex>` | Consent to send one prepared review packet. |
| `confirm write <8 hex>` | Consent to one pending write, when `confirm_writes` is on. |
| `hints on`, `hints off` | Turn one-line command suggestions on or off. |
| `focus <folder>` | Say which analysis this session works on. Also `focus status` and `focus end`. |
| `where`, `where short`, `where all` | A short card for the focused analysis: aim, where it stands, what to do next. Answered by the gate (the gate must be on; otherwise use `/mycelium-extra:where`); nothing is run. |

### (d) Verify actions

1.x status: not decided (TODO-UD-62-SURFACES). Source: `skills/verify/scripts/verify.py`, the `choices` of the `action` argument. The script has 15 actions.

| Action |
|---|
| `list` |
| `report` |
| `write` |
| `stale` |
| `status` |
| `diff` |
| `explore` |
| `multiplicity` |
| `runs` |
| `refs` |
| `disclose` |
| `exercise` |
| `crate` |
| `reproduce` |
| `knobs` |

### (e) Entry arguments of the hooks

1.x status: not decided (TODO-UD-62-SURFACES). Each script is the entry point of one hook command.

| Script | Arguments |
|---|---|
| `hooks/gate_run.py` | `--host`, `codex`, `opencode`, `prompt`, `tool`, `post`, `stop` |
| `hooks/loop_guard.py` | `--host`, `tool`, `stop` |
| `hooks/resume_run.py` | `--hook`, `prompt`, `post`, `stop`, `request`, `arm`, `cancel`, `status` |

### (f) Environment variables

1.x status: not decided (TODO-UD-62-SURFACES). Source: `hooks/`. The `MX_*` variables are not declared on this page.

| Variable | Read in |
|---|---|
| `MYCELIUM_EXTRA_PYTHON` | `hooks/mxpy` |
| `MYCELIUM_EXTRA_EXPLORE` | `hooks/gate.py` |
| `MYCELIUM_EXTRA_REEXEC` | `hooks/gate_run.py` |

### (g) Skill names

1.x status: not decided (TODO-UD-62-SURFACES). Source: the folders under `skills/`. There are 36.

| Skill |
|---|
| `analysis-map` |
| `analysis-report` |
| `ask-extra` |
| `check-first` |
| `data-contract-check` |
| `decision-status` |
| `diagnose-result` |
| `engine-loop` |
| `focus` |
| `glossary` |
| `grill` |
| `grill-visual` |
| `handoff` |
| `handoff-resume` |
| `harden` |
| `idea` |
| `idea-triage` |
| `improve-structure` |
| `init` |
| `iterate` |
| `manuscript-audit` |
| `new-analysis` |
| `package-loop` |
| `plan-review` |
| `plot-first` |
| `prototype-analysis` |
| `questionnaire` |
| `re-pitch` |
| `reflect` |
| `repo-setup` |
| `research-note` |
| `setup-wizard` |
| `skill-style` |
| `track-changes` |
| `verify` |
| `where` |

### (h) Hook events and matchers

1.x status: not decided (TODO-UD-62-SURFACES). Source: `hooks/hooks.json` (Claude Code) and `hooks/codex.json` (Codex).

| File | Event | Matcher |
|---|---|---|
| `hooks/hooks.json` | `UserPromptSubmit` | (none) |
| `hooks/hooks.json` | `PreToolUse` | `Bash\|Monitor\|Write\|Edit\|MultiEdit\|NotebookEdit` |
| `hooks/hooks.json` | `PostToolUse` | `Bash\|Monitor` |
| `hooks/hooks.json` | `PostToolUse` | `Write\|Edit\|MultiEdit\|NotebookEdit` |
| `hooks/hooks.json` | `PostToolUse` | `Bash` |
| `hooks/hooks.json` | `PostToolUseFailure` | `Bash\|Monitor` |
| `hooks/hooks.json` | `Stop` | (none) |
| `hooks/hooks.json` | `SessionStart` | (none) |
| `hooks/hooks.json` | `SessionEnd` | (none) |
| `hooks/codex.json` | `UserPromptSubmit` | (none) |
| `hooks/codex.json` | `PreToolUse` | `Bash\|apply_patch\|exec_command\|shell_command\|shell` |
| `hooks/codex.json` | `PostToolUse` | `Bash\|exec_command\|shell_command\|shell` |
| `hooks/codex.json` | `PostToolUse` | `apply_patch` |
| `hooks/codex.json` | `Stop` | (none) |

### (i) OpenCode events and tools

1.x status: not decided (TODO-UD-62-SURFACES). Source: `opencode/index.js`. The `tool` rows are `TOOLS`; the other rows are the hooks and events its handlers use. The three `session.execution.*` rows are matched by one regex in `executionEnded`.

| Name | Kind |
|---|---|
| `shell` | tool |
| `edit` | tool |
| `write` | tool |
| `patch` | tool |
| `execute.before` | hook |
| `execute.after` | hook |
| `prompt` | hook |
| `session.text.ended` | event |
| `session.idle` | event |
| `session.execution.succeeded` | event |
| `session.execution.failed` | event |
| `session.execution.interrupted` | event |

### (l) Grill-visual questions file

1.x status: not decided (TODO-UD-62-SURFACES). Source: [questions-schema.md](../../skills/grill-visual/references/questions-schema.md). Every key it marks required is read by `skills/grill-visual/scripts/build_deck.py`.

| Surface | Source |
|---|---|
| `questions file` | `skills/grill-visual/references/questions-schema.md` |

See also: [State files](state-files.md), [Schema registry](schemas.md), [gate.json](gate-json.md).
