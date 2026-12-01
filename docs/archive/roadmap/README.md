# Roadmap

Where mycelium-extra goes next, as tasks small enough to grill, approve, build, and ship one at a time. Each task is written so that it can be pasted into `/mycelium-extra:grill` as is: the repository builds itself with its own workflow.

This is a plan, not a promise. Tasks are dropped or reshaped when grilling shows a better design; mark them `dropped` with a one-line reason rather than deleting them.

Current local closure and remaining owner-dependent tasks: [package completion, 2026-10-25](../plans/2026-10-25-package-completion.md).

## Guiding principles

These come from decisions already locked in this repository. A task that would break one says so in its Constraints line and needs that decision revisited first.

- **Complement Mycelium, never override it.** No writes to `.living/`, manifests, or Mycelium's files except these three, each listed in [Mycelium integration](../../mycelium-integration.md#boundaries): `decision-status` appends a resolution after you confirm; `harden` edits one learning in place after you confirm; `idea` and `idea-triage` write under `todo/` (`idea` asks nothing by design, `idea-triage` waits for your pick). The confirmations are the agent's instruction, not a gate rule. Run helper scripts from stdin so Mycelium's hooks do not open a post-action cycle.
- **A gap is never clean.** A missing, timed-out, unreadable, or unparseable check is reported as a gap. Nothing passes because a checker failed.
- **The checker adjudicates; the user decides.** Skills report evidence and never loosen a contract, threshold, or claim to make something pass.
- **Friction is opt-in.** New prompts, checkpoints, and hints are off by default per repository, like `hints`.
- **Plain-text hook notices.** `systemMessage` text has no Markdown.
- **No SessionStart messages.** They compete with Mycelium's session resume (measured dead end).
- **Stdlib only; Python 3.12 or later** for hooks and skill scripts, run through `hooks/py.sh`. `hooks/gate_run.py` stays parseable by Python 3.6 so an old `python3` registration can hand the event to `py.sh` (see `docs/installation.md#requirements`).
- **One feature, two commits:** `feat(...)`/`fix(...)`, then `chore: bump version` across the four manifests.
- **Run `hooks/tests/gate_diff.py` before and after any change to `hooks/gate.py`;** only intended decisions may differ.

## Phases

| Phase | Goal | Tasks |
| --- | --- | --- |
| 0 | Land parked work | T0 |
| 1 | Make the repository shareable | A1, A3, A4, B1, B2, B3, B4 |
| 2 | Make it testable end to end | C1, A2, A5 |
| 3 | Close reproducibility gaps | E1, E1b, E2, E3, E4, E5, E6, E7, E8, C2, C3 |
| 4 | Keep LLM output out of the record | D1, D2, D3, D5, D6 |
| 5 | Shape how researchers use the agent | D4, D7, D8, D9, A6 |
| 6 | Keep oversight honest | D10, D11, D12 |
| 7 | Execution fidelity: no false assurance from incomplete evidence | C01–C13 in [07-execution-fidelity.md](07-execution-fidelity.md) |
| 8 | Working scope, amendment and freeze | [08-working-scope.md](08-working-scope.md) |
| 9 | Validation recipes, correction lookup, coverage row | [09-clawbio-lessons.md](09-clawbio-lessons.md) |
| 10 | Focus and track changes | [10-focus-track-changes.md](10-focus-track-changes.md) |
| 11 | Coverage exceptions, decision trace, recipe gaps, evidence assistance | [11-coverage-and-evidence.md](11-coverage-and-evidence.md) |
| 12 | Agentic reasoning: heuristics, objection classification, post-report reading | [12-agentic-reasoning.md](12-agentic-reasoning.md) |
| 13 | Function audit: 2026-10-20 coherence and ultracode findings, E1b real-run follow-ups | [13-function-audit.md](13-function-audit.md) |
| 14 | New plans: recipes, data profile, scope-loss summary, overlap advisory, science library | [14-newplans.md](14-newplans.md) |
| 15 | Lucid-coder bundles: manuscript-audit shipped in 0.18.0; checker input hardening, existing-outputs probe, failure-mode rows, recipe gaps | [15-lucidcoder.md](15-lucidcoder.md) |
| 16 | Outside skills: questionnaire, rewrite guard, oracle test rules (0.20.0); environment default, repo setup, marimo, exploring and figure rules (0.21.0); package development in grill, `dev_packages` (0.22.0) | [16-outside-skills-2026-11.md](16-outside-skills-2026-11.md) |

Phases are a suggested order, not a gate; a task may start once its dependencies are done. B5 is a decision for the maintainer, not a build task, and has no phase.

## Dependencies

- A2 (CI) depends on C1 (fixture project), so CI exercises more than unit tests.
- A6 (worked example) depends on C1, so the example is a real, reproducible transcript.
- B3 depends on T0 (the pointer only goes stale once the README is split).
- C3 depends on C1 (realistic review packets to audit).
- D1 depends on C1 (fixture findings with planted mismatches).
- D2 depends on D1 (shares its extraction and report format).
- D3 depends on D1 (cites the claims summary) and on A3 (cites the plugin version).
- D4 depends on C1 (needs explore and gated receipts to test against).
- E4 depends on C1 (real-use tests run against the fixture project).
- D10, D11, D12 depend on C1 and D1. D10 shipped without D12 (the user approved its log and opt-in checkpoint on 2026-10-16); D12 shipped as a labelled synthetic review exercise in 0.16.0.

## Task template

Every task uses these fields, under a `### <ID>: <title>` heading:

- **Why**: the problem, with evidence.
- **Scope**: what changes.
- **Out of scope**: what does not, so grilling does not grow the task.
- **Depends on**: task IDs, or none.
- **Constraints**: the principles or locked decisions that bind it.
- **Grill prompt**: paste into `/mycelium-extra:grill`.
- **Acceptance**: what must be true to call it done.
- **Tests**: what is added or run.
- **Effort**: S (under 2 h), M (half a day to a day), L (several days).
- **Status**: `todo`, `in-progress`, `done`, or `dropped: <reason>`.

## Workstreams

- [00-parked.md](00-parked.md): T0, the completed README and documentation split.
- [01-packaging.md](01-packaging.md): A1 to A6, license, CI, releases, discoverability.
- [02-docs-hygiene.md](02-docs-hygiene.md): B1 to B5, documentation fixes.
- [03-robustness.md](03-robustness.md): C1 to C3, fixture project, fail-closed mode, packet redaction. C1's design: [../design/c1-fixture-project.md](../design/c1-fixture-project.md).
- [04-handoff-backlog.md](04-handoff-backlog.md): E1 to E8 and E1b, open items from the session handoff.
- [05-mindfulness-core.md](05-mindfulness-core.md): D1 to D9, keeping LLM output honest.
- [06-anti-gaming.md](06-anti-gaming.md): D10 to D12, checking that oversight stays real.
- [07-execution-fidelity.md](07-execution-fidelity.md): C01 to C13, the implementation tracker for execution fidelity: no false assurance from incomplete evidence.
- [10-focus-track-changes.md](10-focus-track-changes.md): M0 to M2 built in `0.13.0`/`0.13.1`; M3 and M4 also built; the human usability study stays parked.
- [11-coverage-and-evidence.md](11-coverage-and-evidence.md): CT-1, DT-1, VR-1 gap fill and ER-1, the tracker for opt-in coverage exceptions, the decision trace, recipe gaps and evidence assistance.
- [12-agentic-reasoning.md](12-agentic-reasoning.md): M0 to M4 reasoning contracts in grill, plan-review and verify; M5 (live Socratic study) parked.
- [13-function-audit.md](13-function-audit.md): every finding of the 2026-10-20 audits (6 coherence, 40 confirmed and 25 contested candidates) with a status per row; E1b real-run follow-ups.
- [14-newplans.md](14-newplans.md): the unified roadmap for the two 2026-10-23 plan bundles; M1 to M4 shipped in `0.16.0`; original method guides extend `grill`.
- [15-lucidcoder.md](15-lucidcoder.md): triage of the six 2026-10-26 `plans-lucidcoder/` bundles; S1 to S6 shipped in `0.18.0`, N1 to N4 built and N5 dropped in `0.18.1`; L1 to L6 wait for a real case.
- [16-outside-skills-2026-11.md](16-outside-skills-2026-11.md): Pocock, Codex and ericmjl skills; A1 to A3 done in `0.20.0`, B1 to B5 in `0.21.0`; C1 to C5 (package development) in `0.22.0`.
- [17-design-skills-2026-11.md](17-design-skills-2026-11.md): DESIGN.md tokens, `handoff test`, viewer hardening, slop-lint and the artifact evaluation page; B1 to B6 and C1 to C2 in `0.23.0`, C3 parked.
- [18-analysis-layout.md](18-analysis-layout.md): one analysis layout for every skill (step folders that a rerun overwrites, `logs/CHANGES.md`, resolver, Outputs index, status words, routing; legacy run folders still read); D0 to D9 for `0.24.0`, D10 for `0.25.0`.
- [19-benchmark-refinement.md](19-benchmark-refinement.md): review of 0.36.1 and the plan to refine the gate against a frozen command-classifier benchmark, approved 2026-11-24. B0 to B6 and B8 shipped in 0.36.2 and 0.36.3; B7 (tusoskill run) waits on a dev set the fixes do not already score perfectly; B9 is todo.


## Updating this roadmap

Change a task's Status line in the same commit that ships it. When grilling reshapes a task, edit its Scope and Acceptance to match the approved plan, so the roadmap never disagrees with what was built.
