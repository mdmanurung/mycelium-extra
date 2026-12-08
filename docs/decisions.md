# Decisions

Decisions that still bind, each with its reason. This is the lasting part of the session handoffs: `HANDOFF.md` stays session state (gitignored), and a decision moves here once it holds beyond one session. Principles that shape every task are in the [roadmap](archive/roadmap/README.md#guiding-principles); this page holds the choices made on top of them. Dates are when the decision was recorded. To change one, say so and add a new dated line; do not edit the old one.

## Process

- **Rebase-only merges, no merge commits, no force-push** (recorded 2026-10-19). Keeps one readable history and the pushed branch stable for the installed plugin.
- **Keep the repository local; push and tag only on request** (2026-10-19). The installed plugin follows `origin/main`, so a push is a release.
- **Work in a worktree; never edit `hooks/` in the main tree** (2026-10-19). Real sessions run hooks from that tree, so a half-edited hook runs in someone's analysis.
- **One feature, two commits**: the change, then a version bump across the manifests (roadmap guiding principles).
- **`gate_diff` before and after any change to `hooks/gate.py`**; only intended decisions may differ (roadmap guiding principles).

## Product

- **Handoffs go to the root `HANDOFF.md`, not `.mycelium/last-session.md`** (roadmap `02-docs-hygiene.md`, handoff item). Mycelium owns the second file.
- **`HANDOFF.md` is gitignored session state** (2026-10-16, roadmap `02-docs-hygiene.md`). Its dated status goes stale; lasting decisions live on this page.
- **The task tracker and lab notebook are on by default in every git or Mycelium project** (2026-12-08, the user's choice). It reverses the earlier rule that added friction is opt-in. `tracker off` stops it in one project. Do not make it opt-in without asking.
- **`grill` no longer asks for the question and claim first** (2026-12-08, the user's choice, from their logs: 41 of 47 `skip` replies answered it). The claim stays an optional line that is never drafted.
- **`on_error: deny` is opt-in**; the default stays fail-open (0.9.66). A gate that blocks on its own failure is friction a user must choose.
- **Approval latency is logged only**, never scored or shown; the checkpoint question is off by default (2026-10-16, D10). Scoring approvals would turn them into a performance.
- **Snakemake per-rule conda envs are not read (E1b)** (2026-10-16). No real `--use-conda` pipeline exists to check the env-folder format; a reader built on a synthetic fixture that says "recorded" is worse than the stated `LIMITS` line. Reopened 2026-10-19 on the user's override and validated 2026-10-20 against one real run (Snakemake 9.27.0, conda 24.9.2, linux-64): the layout holds (`<hash>_` with a trailing underscore); a run wrapped in a script is a gap, not a record. Other versions stay unvalidated.
- **Focus and track-changes: strict focus blocking, an AI explanation pass and the usability study stay out of scope** (2026-10-19). M4's `--explain` is a bounded text block from the report's own records, not a model call. M3 (launch-time `focus_id` in receipts, opt-in notices) was parked behind the usage measurement; the status is in [the tracker](archive/roadmap/10-focus-track-changes.md).
- **C12 live validation, the EUR50 budget gate and the live Socratic study (M5b) stay out of scope** (2026-10-19). Paid calls and human adjudication need an approved packet; `docs/archive/plans/2026-10-16-live-validation/packet.json` stays `NOT APPROVED`.
- **A separate human-participant study is in scope for final 1.0.0 and gates the paper and the final tag** (2026-12-01, Q4 and Q10). This reverses the 2026-10-19 out-of-scope decision for 1.0. Q4: a separate human-participant study. Q10: a human study is in scope for final 1.0.0 and gates the paper and the final tag.

## 1.0 decisions (2026-12-01)

Answers from the 1.0.0 plan's decision tables, copied with their ids.

- **UD-25r, Q1** (2026-12-01): the paper tests claim C in a human study. The rc README uses A-level wording (what Extra shows the researcher) and says the human benefit is untested. The scoped gate sentence stays verbatim under the new lead; `tests/test_claim_scope.py` is unchanged.
- **UD-62** (2026-12-01): ratify the schemas.md proposal and freeze all 8 unlisted state files. Effect: backward-read fixtures for all. The ratified column is in [State files](reference/state-files.md).
- **UD-63** (2026-12-01): an integer `schema_version` in records that lack a marker. Effect: a second convention beside the existing string `schema`; both are documented in [Schema registry](reference/schemas.md).
- **UD-65** (2026-12-01): freeze machine-read tokens only (`Plan status:`, `Verify status:`, status words, parsed headings). Effect: pin tests.
- **The study stays on `v1.0.0-rc.1`; 1.0.0 is tagged from branch `release/1.0`** (2026-12-08, the user's choice). `main` heads to 1.1.0. Never tag 1.0.0 from `main`.
- **UD-66** (2026-12-01): version `1.0.0-rc.1` in all four manifests on `main`, tag `v1.0.0-rc.1`, set at release time. Effect: `tests/test_versions.py` and the host install must accept a pre-release string.
- **UD-67, UD-F11** (2026-12-01): the one sealed held-out look is taken at the rc tag, by the user. The confirmatory run pins `v1.0.0-rc.1`, so the sealed look is at the rc = study tag. Final 1.0.0 gets no second sealed look.
- **UD-10** (2026-12-01): allow `-n` dry-run flags (`run.sh -n`, `snakemake -n`) without a plan. Effect: gate change with new tests, a gate-diff expected update and docs.
- **UD-17** (2026-12-01): attempt-level wording; the docs say verify counts revisions and runs.
- **UD-20** (2026-12-01): impactful-choice lines stay `info`. No change.
- **UD-22** (2026-12-01): a source-only figure stays `pass`. No change.
- **UD-33** (2026-12-01): Python floor 3.12 for 1.x. Effect: CI matrix, manifests and README, `requires-python`; check the mxpy launcher message.
- **UD-34** (2026-12-01): Actions stay on major tags. No change.
- **UD-F01** (2026-12-01): no noise-band option on iterate's margin row. The auto-optimize noise-band idea is dropped from the product.
- **UD-F09** (2026-12-01): GigaScience; v1.0.0 is tagged on the journal's submission receipt.
- **UD-F10** (2026-12-01): deposit records only: run records, adjudication, scorer output, protocol, scripts, figures with source data. The held-out set stays sealed.
- **Q9** (2026-12-01): approval latency stays logged only; AUG-06 is dropped.

## Dead ends: do not redo

- **OpenCode v2 has no `--pure`, `--dir` or `agent list`.** Isolate with `XDG_CONFIG_HOME=<run>/config` plus `--standalone`, and pick the worktree by cwd. Without `--standalone`, `XDG_CONFIG_HOME` isolates nothing (shared background service).
- **`--model opencode/<free>` under the global config still resolves to a paid model** and fails on quota; the tier plugin is what picks the model.
- **A deny-all-only custom agent fails** with "OpenCode's free tier can only be used from within OpenCode"; keep explicit `read` and `edit` allows.
- **A launcher reading `$AGENT` breaks** (`AGENT=1` is exported); use a distinct variable.
- **A local Sphinx build may be impossible** (the wrapper interpreter has no `sphinx`); CI runs the docs build. Report a missing local build as a gap, not a pass.
- **No SessionStart messages**: they compete with Mycelium's session resume (measured dead end; roadmap guiding principles). The one exception is the task tracker's list of open tasks, which stays quiet while a handoff is armed (2026-12-08).
