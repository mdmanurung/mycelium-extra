# The five jobs

Mycelium Extra keeps analysis decisions with the researcher. Before a run it shows each consequential choice with its source. After a run it shows where the record departs from the approved plan, and it shows an unchecked item as a gap. Whether researchers decide better or faster with it was not tested.

This page maps every skill, typed command and hook to the job it serves. The map describes what each one shows or does. It makes no claim about the result for the researcher.

## The five jobs

| Job | The researcher's question | What the plugin shows or does | Guide |
|---|---|---|---|
| Decide | Which choices are mine, and what is the source of each? | Each consequential choice appears with its source before anything runs. | [Plan an analysis](../guides/plan-an-analysis.md) |
| Check | Do the run and the claims match what I approved? | A plain comparison of plan, record and outputs. An unchecked item is shown as a gap. | [Verify and record provenance](../guides/verify-and-provenance.md) |
| Stay oriented | Where does this analysis stand, and what changed? | Short cards and change reports built from files. | [Stay oriented](../guides/stay-oriented.md) |
| Leave a record | Can a second reader follow this without me? | Provenance, reports, handoffs and a fixed layout. | [Hand off](../guides/hand-off.md) |
| Learn | What went wrong before, and what did the agent assume? | Explanations on request; an accepted learning becomes a test. | [Harden against repeats](../guides/harden-against-repeats.md) |

Control is the mechanism under Decide and Check. The gate makes an approval name what may run, and receipts give `verify` records to compare with the plan. The gate is not a job of its own. The [control model](control-model.md) lists the seven promises that describe how it behaves.

Checking means comparing the run with the plan. Review of code and statistics stays with Mycelium's `review`.

The Learn job rests on Mycelium's `.living/learnings.md` (`reflect`, `harden`). Extra keeps no second memory.

Release reviews record each function's job beside its score on the seven promises.

## Skills

All 36 skills, one row each. "control-only" means the skill is part of the mechanism and serves no job by itself. "Neither" means setup or maintenance that serves no decision, check or record.

| Skill | Job | What it shows or does |
|---|---|---|
| `grill` | Decide | Quotes your question from what you typed, with an optional claim line it never drafts. Writes a plan whose rows say who made each choice: `user`, `repo` or `default`. Its evidence lookup, `socratic`, `explain row N` and `challenge row N` are read-only. |
| `grill-visual` | Decide | Shows a grill's open decisions as one slide deck with figures and per-option consequences. Needs Claude Code's Artifact tool. |
| `plan-review` | Decide | Challenges a plan before approval. `review_packet.py` sends nothing without your typed `send packet <digest>`. |
| `data-contract-check` | Decide | Checks a plan's data assumptions against the sample table, read-only. |
| `decision-status` | Decide | Says which past decision still binds a choice, and records the resolution after you confirm. |
| `prototype-analysis` | Decide | Builds a throwaway prototype that answers one question before a plan row commits. |
| `research-note` | Decide | Has a background agent write one cited note while you keep working. |
| `questionnaire` | Decide | Turns questions only a PI, core facility or collaborator can answer into a Markdown questionnaire. |
| `analysis-map` | Decide | Charts a large program as decision tickets and resolves them one at a time. |
| `iterate` | Decide | Runs a tree of experiments on one fixed command until the stop rule you chose is met. `--mode method` adds a frozen evaluator and a sealed test split row. |
| `package-loop` | Decide, Check | Develops a package as small units, each ending on a green check. |
| `engine-loop` | Decide | Drives an outside search skill on a package and brings the winner back through a plan. |
| `verify` | Check, Leave a record | Opens with five summary rows. Reports `CONFORMS`, `CONFORMS_WITH_GAPS` or `DOES_NOT_CONFORM`. Writes provenance after you confirm. `disclose` prints sourced sentences and `crate` exports an RO-Crate. |
| `plot-first` | Check | Makes every conclusion cite an inspected figure. |
| `track-changes` | Check, Stay oriented | Shows what changed against the approved plan. `--explain <item_id>` explains one item. |
| `check-first` | Check | Writes the check for a deciding step before its code. The expected value comes from outside the code. |
| `diagnose-result` | Check | Ranks hypotheses for a result that looks wrong, unstable or slow, with one probe each. |
| `manuscript-audit` | Check, Leave a record | Traces each figure or table to its script and source data, read-only. |
| `where` | Stay oriented | Shows aim, state and next action for one analysis, built from files. |
| `focus` | Stay oriented | Explains the typed `focus` command and lists the folders it can name. The gate adds an advisory line to each prompt while a focus is open. |
| `re-pitch` | Stay oriented | Restates the last message in short plain sentences, with no claim weakened. |
| `ask-extra` | Stay oriented | Names one to three skills that fit your situation and starts none. |
| `handoff` | Stay oriented, Leave a record | Writes a short `HANDOFF.md`. `handoff test` has a fresh reader try it. |
| `handoff-resume` | Stay oriented | Hands off, restarts and resumes in one chain. The next session reads `HANDOFF.md` first. |
| `idea` | Stay oriented | Parks an idea in one line in Mycelium's `todo/` registry. |
| `idea-triage` | Stay oriented | Ranks the parked ideas so you can choose the next one. |
| `analysis-report` | Leave a record | Fills the Quarto report. `analysis-report artifact` builds a one-off evaluation page, checked for invented numbers, and publishes it only after you agree. |
| `new-analysis` | Leave a record | Scaffolds one analysis layout that every skill reads. |
| `glossary` | Leave a record, Learn | Fixes an analysis's terms and logs each exploratory loop. |
| `improve-structure` | Leave a record | Shows up to five candidates for how a folder is organised, and hands your pick to `grill`. |
| `reflect` | Learn | Proposes learnings from a work stretch and records the ones you accept in `.living/learnings.md`. |
| `harden` | Learn | Ships one learning's structural mitigation as a real test. |
| `init` | control-only | Turns the approval gate on in this repository. |
| `repo-setup` | Neither | Sets up a new analysis repository or Python package. |
| `setup-wizard` | Neither | Generates an interactive bash wizard for cluster setup steps only you can do. |
| `skill-style` | Neither | Writes or audits documents an agent reads. A maintainer tool. |

## Typed commands

Typed commands are the ones in [Commands](https://github.com/mdmanurung/mycelium-extra/blob/main/docs/commands.md). The gate reads them only from your prompt.

| Command | Job | Note |
|---|---|---|
| `approve`, `approve plan`, `approve amendment` | Decide | The decision itself, typed by you. |
| `card <hash>` (`checks`, `diff`, `full`) | Decide | Shows the evidence behind the card. |
| `freeze`, `approve freeze` | Check | The diff since approval, reviewed once before a reportable run. |
| `allow explore`, `stop explore` | Decide | Keeps exploration apart from results. |
| `send packet` | Decide | Consent to send one review packet. |
| `approve <number>` | Decide | Answers the comprehension question when `checkpoint_steps` is set in `gate.json`; off by default. |
| `focus`, `where` | Stay oriented | Name the analysis; show its card. |
| `hints on`, `hints off` | Stay oriented | One-line suggestions of the next command. |
| `confirm write` | control-only | Consent record for one write; opt-in. |
| `gate off`, `gate on`, `/goal` | control-only | Switch the mechanism. |

## Hooks

| Hook or module | Job | Note |
|---|---|---|
| `gate.py` prompt event | Decide, Stay oriented | Reads typed approvals; answers `card`, `where` and `focus`. |
| `gate.py` stop event | Decide | Shows the card and pins the `Inputs:` files. |
| `gate.py` tool event (deny) | control, serves Decide | Denies a covered run that no approval names, of the command forms it reads. The deny message names the missing approval. |
| `gate.py` post event | Check | Writes receipts for `verify` and a re-pin notice when a reviewed script changed. |
| `whereami.py`, `focus.py` | Stay oriented | Build the `where` card and the focus line. |
| `resume_run.py` | Stay oriented | The handoff chain. |
| `evidence.py`, `provenance.py` | Leave a record | Portable evidence handoff and verify bundles. |
| `analysis_paths.py` | Leave a record | One reader for the analysis layout. |
| `validation.py` | Check | Validation bindings; records who defined a check. |
| `loop_guard.py` | control-only | Guards frozen branches and the evaluator under `iterate`; off by default. |
| `confirm_write.py` | control-only | Opt-in write consent. |
| `shellwords.py`, `plantable.py`, `stateio.py`, `gate_run.py`, `py.sh`, `mxpy` | control-only | Parsing, state and loading. |
