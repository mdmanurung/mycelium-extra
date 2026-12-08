# Reference

One page per skill, then the pages about the gate, its settings and its files. Each entry states what the code does at this version. `plot-first` is guidance only and has no reference page; its row links its `SKILL.md`. For how to do a task, use the guides. For why the tool is built this way, use the concepts pages.

## Skills

Every skill is a slash command in Claude Code (`/mycelium-extra:<name>`), a `$` command in Codex (`$mycelium-extra:<name>`) and a `/` command in OpenCode. The scripts behind them run from stdin through `hooks/mxpy`, never by path, so Mycelium's own hooks stay closed; the one exception is `plan-review`'s `review_packet.py`, which loads a sibling module and runs by path.

| Skill | One line | Writes |
|---|---|---|
| [init](skills/init.md) | Turn the approval gate on in a repository | `.mycelium-extra/gate.json`, `.gitignore` |
| [grill](skills/grill.md) | Turn a task into a sourced plan and stop for your approval | nothing |
| [data-contract-check](skills/data-contract-check.md) | Test a plan's data assumptions against the sample table | nothing by default |
| [manuscript-audit](skills/manuscript-audit.md) | Read-only audit of manuscript figure/table lineage and source data | nothing by default |
| [decision-status](skills/decision-status.md) | Work out which past decision still binds | one `.living/decisions.md` entry, after you confirm |
| [verify](skills/verify.md) | Check what ran against the approved plan; record provenance | `provenance/` on `write` |
| [track-changes](skills/track-changes.md) | Show what changed in one analysis since its approved plan | `.mycelium-extra/track-changes/`, `<analysis>/journal/checkpoints/` |
| [focus](skills/focus.md) | Say which analysis this session is working on | `.mycelium-extra/focus/` (your typed command only) |
| [plan-review](skills/plan-review.md) | Independent review of a plan before you approve it | `.mycelium-extra/review-packets/` |
| [repo-setup](skills/repo-setup.md) | Set up a new analysis repository or Python package, then lucid-coder's style and environment pointer | nothing itself; the generators it runs, after you say yes |
| [new-analysis](skills/new-analysis.md) | Scaffold an analysis folder | the new folder |
| [analysis-report](skills/analysis-report.md) | Fill the scaffolded Quarto report after a run | `reports/<name>.qmd`, one `## Outputs` row |
| [plot-first](../../skills/plot-first/SKILL.md) | Tie analysis conclusions to inspected plots | nothing (guidance the plan's own steps carry out) |
| [idea](skills/idea.md) | Park an idea in one line | `todo/` |
| [idea-triage](skills/idea-triage.md) | Rank parked ideas so you can choose | `todo/` annotations, after you pick |
| [questionnaire](skills/questionnaire.md) | Turn questions only a PI or collaborator can answer into a file to send | `questionnaire-<slug>.md` |
| [grill-visual](skills/grill-visual.md) | Show a grill's open decisions as a slide deck with figures and consequences | `.mycelium-extra-artifacts/grill-<slug>.html` |
| [handoff](skills/handoff.md) | Write `HANDOFF.md` for a fresh session | `HANDOFF.md` |
| [harden](skills/harden.md) | Ship a learning's check as a test | a test file and one `.living/learnings.md` entry, after you confirm |
| [iterate](skills/iterate.md) | Run a tree of experiments on one fixed command until a stop rule you chose is met | `plans/tree.jsonl`, `exp/<slug>` git branches |
| [package-loop](skills/package-loop.md) | Develop a package as a loop of small units, each ending on a green check | nodes of an `iterate` tree |
| [engine-loop](skills/engine-loop.md) | Improve a package's method or speed with an outside search skill | `tusoskill/` run folder, `engine/<name>/plans/tree.jsonl`, `exp/<winner>` branch |
| [where](skills/where.md) | Show a short card for one analysis | `.mycelium-extra/now/` card |
| [re-pitch](skills/re-pitch.md) | Rewrite the last message in short plain sentences | nothing |
| [handoff-resume](skills/handoff-resume.md) | Write the handoff and arm the next session to read it first | `HANDOFF.md`, `.mycelium-extra/resume.json` |
| [ask-extra](skills/ask-extra.md) | Name the skills that fit your situation | nothing |
| [analysis-map](skills/analysis-map.md) | Chart a large research program as a map of decision tickets | nothing itself; tickets and notes you agree |
| [research-note](skills/research-note.md) | Write one cited note on a sourced question in the background | one Markdown note |
| [glossary](skills/glossary.md) | Sharpen an analysis's terms and log exploratory loops | `GLOSSARY.md`, `plans/ITERATIONS.md` |
| [setup-wizard](skills/setup-wizard.md) | Generate a bash wizard for cluster setup steps only you can do | `setup/<topic>.sh` |
| [prototype-analysis](skills/prototype-analysis.md) | Build a throwaway prototype that answers one analytic question | `scratch/prototype_<question>/`, one plan-log line |
| [check-first](skills/check-first.md) | Write the check for a deciding step before its code | a check file |
| [diagnose-result](skills/diagnose-result.md) | Find why a result looks wrong, surprising or unstable | tagged debug files in a scratch folder, removed after |
| [improve-structure](skills/improve-structure.md) | Review how an analysis folder is organised and offer candidates | nothing in the repository |
| [skill-style](skills/skill-style.md) | Audit the documents agents read | nothing |
| [reflect](skills/reflect.md) | Turn a finished stretch of work into approved learnings | `.living/learnings.md` entries, after you confirm |

## Gate and files

| Page | What it covers |
|---|---|
| [Gate](gate.md) | hook events on each host, typed commands, every allow, deny and notice, what the gate does not trace |
| [gate.json](gate-json.md) | all 23 settings with default, type and validation |
| [State files](state-files.md) | every file under `.mycelium-extra/` and `provenance/`, who writes and reads it, and the 1.x compatibility surface |
| [Schema registry](schemas.md) | every `mycelium-extra.<name>.v<N>` schema name, who writes and reads it, and the two marker conventions |
| [Platform](platform.md) | the Python floor, CI images, Node version and tested Mycelium versions, each quoted from its file |
| [Compatibility](compatibility.md) | the policy for 1.x and a declared table per surface, each pinned to its code |

## Reading the "confirmation" lines

Many skills ask you before they write. On each page, a step is labelled one of two ways:

- **Enforced by the gate or the script.** A hook or script does it regardless of what the agent decides. Examples: only your typed `approve plan <hash>` creates an approval; `init` never overwrites an existing `gate.json`; `review_packet.py verify` refuses when its consent record does not match.
- **The agent's instruction.** The skill tells the agent to ask first, but nothing stops it from running the command. Examples: asking before `verify write`, before appending to `.living/decisions.md`, before editing a learning. Check what the agent did; do not rely on the prompt.

See [How control works](../concepts/control-model.md), [Gaps and passes](../concepts/gaps-and-passes.md) and [What the tool does not guarantee](../concepts/not-guaranteed.md).

## Guides by task

[Plan an analysis](../guides/plan-an-analysis.md) · [Approve and run](../guides/approve-and-run.md) · [Verify and record provenance](../guides/verify-and-provenance.md) · [Amend, freeze, re-scope](../guides/amend-freeze-rescope.md) · [Stay oriented](../guides/stay-oriented.md) · [Hand off](../guides/hand-off.md) · [Second-model review](../guides/second-model-review.md) · [Harden against repeats](../guides/harden-against-repeats.md) · [With Mycelium or in a plain repo](../guides/with-mycelium-or-plain-repo.md) · [Develop a package](../guides/develop-a-package.md)
