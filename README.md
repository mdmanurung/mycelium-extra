# Mycelium Extra

Docs site, three pages: [Start here](index.md), [Walkthrough](docs/walkthrough.md), [Commands](docs/commands.md).

## Introduction

**Mycelium Extra keeps analysis decisions with the researcher.**

Before a run it shows each consequential choice with its source. After a run it shows where the record departs from the approved plan, and it shows an unchecked item as a gap.

Whether researchers decide better or faster with it was not tested.

Mycelium Extra reads your repository, helps you make a sourced plan, and can
check covered runs against that plan. The approval gate denies a covered run
that no approval names, of the command forms it reads. Runs it does not read
are listed under [Limits](docs/approval-gate.md#limits): `make`, an unlisted
`bash script.sh`, a hook the host kills at its timeout, and an internal gate
error when `on_error` is `allow`. `verify` shows a planned run with no matching
record, or a check it could not finish, as a gap, never as a pass. The tool is
not a security boundary: the "ask first" steps in the skills are instructions to
the agent, not rules the gate enforces. It works in Claude Code, Codex, and OpenCode,
alongside
[Mycelium](https://github.com/arjunrajlaboratory/mycelium) or in an ordinary repository.

New to using an LLM for analysis? [The method](docs/start/method.md) explains the six habits behind this plugin, and how to follow them with any tool.

The skills, from planning to hand-off:

- `grill` turns your question into a sourced plan. It can search for evidence
  like a librarian, ask one neutral Socratic question per decision you own, and
  answer `explain row N` or `challenge row N`, all read-only. For a package it
  plans test-first, and it keeps a project glossary and ADRs.
- `init` and `approve` turn on execution checks, input pins, and run receipts; `gate off` and `/goal` switch them off.
- `verify` checks what ran against the approved plan and writes provenance after you confirm.
- `plot-first` makes plots the primary analysis outputs. Conclusions cite inspected figures; interpretive tables need a fallback reason. `grill` and `new-analysis` load this guidance for analysis work.
- `focus` and `track-changes` say which analysis a session works on and show what changed against the approved plan, including the entries of `logs/CHANGES.md` (or, in an older analysis, a run whose `RUN.txt` status changed).
- `new-analysis` scaffolds one [analysis layout](docs/concepts/analysis-layout.md) that every skill reads: each script writes its own `outputs/<script stem>/` folder and a rerun overwrites it, `logs/CHANGES.md` records what changed, older `run_<date>` folders are still read, figures and their source data share a stem, and the analysis doc's Outputs table indexes every report and verify record. R scaffolds use `ggpubr::theme_pubr` through `code/theme.R`; Python scaffolds use plotnine's `theme_classic(base_size=8)` through `code/theme.py`, unless a learned theme rule sets another.
- `analysis-report` fills the Quarto report, the record; `analysis-report artifact` builds a one-off evaluation page, checked for invented numbers, and publishes it only after you agree.
- `handoff` writes `HANDOFF.md`; `handoff test` has a fresh reader try it, or a filled report, from a staged copy and lists what it could not follow.
- `repo-setup`, `plan-review`, `questionnaire`, `grill-visual`, `harden`, `idea`,
  `idea-triage`, `decision-status` and `data-contract-check` cover setup, review,
  continuity, and checks. `DESIGN.md` at the root holds the one colour and type set the generated pages use.
- `check-first`, `diagnose-result`, `improve-structure` and `glossary` are skills you invoke. `check-first` writes the check for a deciding step before its code. `diagnose-result` finds why a result looks wrong, unstable or slow. `improve-structure` reviews how an analysis is organised and hands your pick to `grill`. `glossary` fixes an analysis's terms and logs exploratory loops. They add no hook or gate.
- `prototype-analysis`, `research-note`, `reflect`, `analysis-map`, `setup-wizard`, `re-pitch`, `skill-style` and `ask-extra` are also skills you invoke. They prototype a method, write a cited note in the background, turn approved session learnings into Mycelium learnings, chart a large program as decision tickets, generate a cluster setup wizard, restate the last message in plain words, audit documents agents read, and name the skill that fits. `iterate` runs a tree of experiments on one fixed command (opt-in `loops` guard in `hooks/loop_guard.py`). `package-loop` is `iterate` for a package, with its own check as the readout. `handoff-resume` writes the handoff and arms a marker so the next session reads `HANDOFF.md` first; it arms its marker with a hook (`hooks/resume_run.py`).
- `manuscript-audit` is a read-only audit of a manuscript repository's figure/table
  lineage and source data, with an optional small deterministic contract check. It adds
  no hook or gate; the opt-in `manuscript-reproducibility` convention pack is guidance
  only. See [the skill reference](docs/reference/skills/manuscript-audit.md).

Five of these are built around Mycelium's files: `decision-status` and `harden`
read `.living/` memory and stop when it is absent; `idea` and `idea-triage` read
and write the `todo/` registry in Mycelium's format (they create it when it is
absent); `new-analysis` writes Mycelium's analysis doc (a bundled copy serves a
plain repository). The other skills work in an ordinary repository; with no
`.living/`, `grill`, `plan-review`, `verify` and `track-changes` have less to
read and say so.

## Installation

Pick your host; full steps, updates, and requirements (Python 3.12 or later) are in
[Installation](docs/installation.md).

```bash
# Claude Code
claude plugin marketplace add mdmanurung/mycelium-extra
claude plugin install mycelium-extra@mycelium-extra

# Codex (CLI 0.160.0 or later; enable and trust the plugin hooks afterwards)
codex plugin marketplace add mdmanurung/mycelium-extra
codex plugin add mycelium-extra@mycelium-extra
```

OpenCode points its `skills` and `plugins` settings at a checkout; see
[OpenCode](docs/installation.md).

## Input Data

### Your repository

Grill reads what the project already holds: its instructions (`CLAUDE.md`,
`AGENTS.md`), README, docs, code, and, when the repository uses Mycelium,
`.living/` decisions and findings. Mycelium is optional; with no repository,
grill uses the context you give it and marks what is missing.
See [Mycelium integration](docs/mycelium-integration.md) for what is read and what is never written.

### Your question and the files it rests on

Grill first asks for your question and the claim you hope to make, in your own
words. The plan it writes names the input files the result depends on (an
`Inputs:` line). With the gate on, those files are pinned when you approve, and
a change before the run is reported.

## User Guide

Each tier adds to the previous one; use only what your task needs.

Five jobs, and the skills that serve each. The [jobs page](docs/concepts/jobs.md) maps all 35 skills.

| Job | Skills | Guide |
|---|---|---|
| Decide | `grill`, `plan-review`, `decision-status` | [Plan an analysis](docs/guides/plan-an-analysis.md) |
| Check | `verify`, `track-changes`, `plot-first` | [Verify and record provenance](docs/guides/verify-and-provenance.md) |
| Stay oriented | `where`, `focus`, `handoff` | [Stay oriented](docs/guides/stay-oriented.md) |
| Leave a record | `analysis-report`, `new-analysis`, `handoff` | [Hand off](docs/guides/hand-off.md) |
| Learn | `reflect`, `harden`, `glossary` | [Harden against repeats](docs/guides/harden-against-repeats.md) |

The tiers below are the order to adopt the tools in.

| Tier | Tools | What you get |
|---|---|---|
| 1. Plan | `grill` | A sourced plan; no analysis runs or file writes |
| 2. Run with approval | Add `init` and `approve` | Covered execution checks, input pins, receipts |
| 3. Verify reportable work | Add a pinned run plan and `verify` | Checks against the approved plan; provenance after confirmation |
| 4. Full project workflow | Add scaffolding, independent review, handoff, hardening, Mycelium | Structure, continuity, and checks for recurring mistakes |

Commands below use Claude Code syntax. In Codex, replace `/mycelium-extra:`
with `$mycelium-extra:`. In OpenCode, the same `/mycelium-extra:grill` commands
work.

### Plan and approve a run

```text
/mycelium-extra:repo-setup                   # a new repository: layout, gate, lucid-coder style and env
/mycelium-extra:init                         # once per existing repository
/mycelium-extra:grill <your analysis question>
approve                                      # or approve plan <hash>
```

Bare `approve` approves the plan shown last. If that plan is already approved or
not approvable, it approves nothing and lists the hashes. Run the approved steps through your
normal workflow. Edit the plan's scripts freely: the gate re-pins each edit with a notice.

### Develop a package, or work without approvals

```text
gate off                                     # this repository: no approvals, pins or receipts until gate on
/goal <what done looks like>                 # Claude Code: this session only, until the goal is met or fails
```

Under `gate off`, grill shows its plan and carries on; with the gate on it waits
for `approve`, even under `/goal`. In a
package repository, grill plans each change test-first: every row names the
function under test and a failing test whose expected value comes from an
independent source. In an analysis repository, `dev_packages` in `gate.json`
records which commit of a working-copy package each run used. See
[Develop a package](docs/guides/develop-a-package.md).

### Be better informed before you approve

Ask grill for the evidence lookup in a question: you get what was searched, what
was found and not found, the alternatives, and the decision left to you. Say
`socratic` for one neutral probe per question. After the plan is shown, type
`explain row N` or `challenge row N` for a short, read-only answer. None of these
approves, edits, or counts toward grill's five questions.

### Verify, freeze, and report

```text
/mycelium-extra:verify <hash>                # what ran against the plan; provenance after you confirm
freeze <hash>                                # review the code once before a reportable run
```

For HPC work, a [run plan](skills/grill/references/run-plans.md) also freezes the exact commands.
Codex CLI 0.160.0 receipts lack exit metadata; verification reports that gap.
Independent Codex + Biomni review is led from Claude Code or OpenCode; in
Codex, `plan-review` provides the engineering critique only.

### Stay oriented

```text
focus <folder>                               # say which analysis this session works on
where                                        # aim, where it stands, what to do next (where short, where all)
/mycelium-extra:track-changes                # what changed against the approved plan
/mycelium-extra:handoff                      # resume in a fresh session
```

For historical orientation, add `--journal` to track-changes. Its overview keeps
saved conformity and qualification separate and shows coverage before the event
history. Add `--save-checkpoint` only when you explicitly want a durable
observation; commit the checkpoint with the analysis. Confirmed verify saves also
include a portable evidence-handoff JSON. See [Journal and checkpoints](docs/focus-and-track-changes.md#historical-journal-and-durable-checkpoints).

### Learn more

- **Start:** [What it is](docs/start/what-it-is.md), [Installation](docs/installation.md), and
  [your first plan](docs/start/first-plan.md). [A worked example](docs/example.md) shows the real
  output of each step, and [A day with Mycelium Extra](docs/day.md) walks through a full working day.
  [Usage tiers](docs/usage.md) has the commands and the full analysis workflow diagram.
- **Guides by task:** [plan an analysis](docs/guides/plan-an-analysis.md),
  [approve and run](docs/guides/approve-and-run.md),
  [verify and record provenance](docs/guides/verify-and-provenance.md),
  [amend, freeze, re-scope](docs/guides/amend-freeze-rescope.md),
  [stay oriented](docs/guides/stay-oriented.md), [hand off](docs/guides/hand-off.md),
  [second-model review](docs/guides/second-model-review.md),
  [harden against repeats](docs/guides/harden-against-repeats.md),
  [with Mycelium or in a plain repo](docs/guides/with-mycelium-or-plain-repo.md), and
  [develop a package](docs/guides/develop-a-package.md).
- **Reference:** the [reference index](docs/reference/index.md), the [skill index](docs/skills.md),
  [gate decisions](docs/reference/gate.md), [`gate.json`](docs/reference/gate-json.md),
  [state files](docs/reference/state-files.md), the [approval gate](docs/approval-gate.md),
  [verification](docs/verification.md), [advanced features](docs/advanced.md),
  [focus and track changes](docs/focus-and-track-changes.md), and
  [Mycelium integration](docs/mycelium-integration.md).
- **Concepts:** [the control model](docs/concepts/control-model.md),
  [gaps and passes](docs/concepts/gaps-and-passes.md), and
  [what is not guaranteed](docs/concepts/not-guaranteed.md).
- **Development:** [Development](docs/development.md) (tests, release steps), and
  [Decisions](docs/decisions.md) (choices that still bind, and dead ends not to redo).
- The [documentation website](https://mdmanurung.github.io/mycelium-extra/).

## Citation

Citation metadata is in `CITATION.cff`. DOI: `TODO-DOI`.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT, see [LICENSE](LICENSE). The bundled analysis template retains Mycelium's
MIT notice in [MYCELIUM_LICENSE](skills/new-analysis/templates/MYCELIUM_LICENSE).
Skills adapted from Matt Pocock's MIT-licensed skills carry his notice in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
See [Mycelium integration](docs/mycelium-integration.md) for reused ideas and formats.
