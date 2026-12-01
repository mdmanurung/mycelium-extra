# Schema registry

This page records two marker conventions for the records the tool writes, and lists the `mycelium-extra.<name>.v<N>` schema names that the code in `hooks/`, `skills/` and `opencode/` uses today, with who writes and reads each one.

1. **A string `schema`**: `schema: "mycelium-extra.<name>.v<N>"`. This is the form in the first table. The eval files use `mx-eval-<kind>/<n>` in the same field.
2. **An integer `schema_version`** (UD-63, 2026-12-01). From 1.0.0-rc.1, frozen JSON records that had no marker carry `schema_version: 1`. The list is below. A reader accepts a record that lacks it.

Which files stay readable in 1.x is set by the 1.x column of [State files](state-files.md) (UD-62), not by this page. The name table below has no 1.x column: whether the contract results, data contracts, profiles and the journal are 1.x promises is not decided. See [Compatibility](compatibility.md).

The list is checked by `tests/test_schema_registry.py`. The test scans every file under `hooks/`, `skills/` and `opencode/` except folders named `tests`, finds each name that matches `mycelium-extra.<name>.v<N>`, and fails when a name has no row here or a row has no name in the code. It also fails when a path in the "Written by" column does not exist.

Each cell comes from the code. `none found` means a search of the repository found no writer or no reader. It does not prove there is none.

## Schemas with a `mycelium-extra.<name>.v<N>` marker

"Generated" is yes when a script writes the record and nobody edits it by hand.

| Schema name | Written by | Read by | Where the record lives | Generated |
|---|---|---|---|---|
| `mycelium-extra.analysis-checkpoint.v1` | `skills/track-changes/scripts/journal.py` `save` | `skills/track-changes/scripts/journal.py` `validate_checkpoint` | `<analysis>/journal/checkpoints/<digest>.json` | yes |
| `mycelium-extra.analysis-journal.v1` | `skills/track-changes/scripts/journal.py` `collect` | `skills/track-changes/scripts/journal.py` `validate_checkpoint` (the checkpoint payload) | printed by `track_changes.py --journal --json`; also the payload inside each checkpoint | yes |
| `mycelium-extra.approval-instance.v1` | `hooks/gate.py` `write_instance` | `skills/verify/scripts/verify.py` `load_instance`; `skills/track-changes/scripts/journal.py` `collect` | `.mycelium-extra/approval-instances/<hash>/<id>.json` | yes |
| `mycelium-extra.contract_alert.v1` | `skills/data-contract-check/scripts/data_contract_check.py` `alert` | none found that checks the marker (`skills/verify/scripts/verify.py` `contract_text` reads the alert fields) | inside `checks[].alerts` of a contract result | yes |
| `mycelium-extra.contract_result.v1` | `skills/data-contract-check/scripts/data_contract_check.py` `build_result`; `skills/manuscript-audit/scripts/manuscript_audit.py` `make_result`; `skills/verify/scripts/method_fidelity.py` `envelope` | `skills/verify/scripts/verify.py` `read_result` | the path given to `--result-json`; also printed to the terminal | yes |
| `mycelium-extra.data_contract.v1` | none found (written by hand, or translated from a lucid-coder contract per `skills/data-contract-check/SKILL.md`) | `skills/data-contract-check/scripts/data_contract_check.py` `run_contract` | the path given to `--contract` | no |
| `mycelium-extra.data-profile-request.v1` | none found (written by hand, per `skills/data-contract-check/SKILL.md`) | `skills/data-contract-check/scripts/data_contract_check.py` `read_profile_spec` | the path given to `--profile-spec` | no |
| `mycelium-extra.data-profile.v1` | `skills/data-contract-check/scripts/data_contract_check.py` `profile_result` | none found | printed by `--profile-only --json` | yes |
| `mycelium-extra.design_expectations.v1` | none found (written by hand, per `docs/validation-recipes.md`) | `skills/verify/scripts/method_fidelity.py` `compare` | the path given to `method_fidelity.py` | no |
| `mycelium-extra.evidence-handoff.v1` | `hooks/evidence.py` `project`, called by `skills/verify/scripts/records.py` `_write_bundle` | `skills/track-changes/scripts/journal.py` `collect` | `<analysis>/provenance/evidence-<hash>.json` | yes |
| `mycelium-extra.executed_model.v1` | none found under `hooks/`, `skills/` or `opencode/`; `tests/eval/sc_analysis_simulation.R` `record_model` builds one for a simulation | `skills/verify/scripts/method_fidelity.py` `compare` | the path given to `method_fidelity.py` | no |
| `mycelium-extra.fit_design.v1` | `tests/fixtures/sc-conventions/extract_design.py` `extract_design`; `tests/fixtures/sc-conventions/extract_design.R` | `skills/verify/scripts/method_fidelity.py` `compare` | the path the fitting script gives the snippet | yes |
| `mycelium-extra.focus.v1` | `hooks/focus.py` `change` (saved by `_save`) | `hooks/focus.py` `read` | `.mycelium-extra/focus/<session>.json` | yes |
| `mycelium-extra.manuscript_checks.v1` | `skills/new-analysis/scripts/new_analysis.py` `manuscript_files` | `skills/manuscript-audit/scripts/manuscript_audit.py` `observe` | `<analysis>/config/manuscript_checks.json` | no (the scaffold writes it, you edit it) |
| `mycelium-extra.method_expectations.v1` | none found under `hooks/`, `skills/` or `opencode/`; `tests/eval/sc_analysis_simulation.R` builds one for a simulation | `skills/verify/scripts/method_fidelity.py` `compare` | the path given to `method_fidelity.py` | no |
| `mycelium-extra.presend-check.v1` | `skills/plan-review/scripts/presend_check.py` `analyse` | none found | printed by `presend_check.py --json` | yes |
| `mycelium-extra.receipt.v1` | `hooks/gate.py` `on_post` | `hooks/gate.py` `read_receipts_checked`; `skills/track-changes/scripts/journal.py` `collect`; `skills/iterate/scripts/tree.py` `receipt_line`; `skills/verify/scripts/records.py` `provenance_receipts` | `.mycelium-extra/receipts.jsonl`; `verify write` copies the lines to `<analysis>/provenance/receipts-<hash>.jsonl` | yes |
| `mycelium-extra.review-consent.v1` | `hooks/gate.py` `packet_consent` | `skills/plan-review/scripts/review_packet.py` `check_consent` | `.mycelium-extra/review-consent/<digest>.json` | yes |
| `mycelium-extra.review-packet.v1` | `skills/plan-review/scripts/review_packet.py` `prepare` | `skills/plan-review/scripts/review_packet.py` `load` | `.mycelium-extra/review-packets/<digest>/manifest.json` | yes |
| `mycelium-extra.rule-envs.v1` | `skills/verify/scripts/records.py` `_write_bundle` | none found | `<analysis>/provenance/rule-envs-<hash>.json` | yes |
| `mycelium-extra.run-crate.v1` | `skills/verify/scripts/crate.py` `build` (as `mx:schema` inside the crate) | none found | `<analysis>/provenance/crate-<hash>/ro-crate-metadata.json` | yes |
| `mycelium-extra.track-changes.v1` | `skills/track-changes/scripts/track_changes.py` `collect` | none found | printed by `track_changes.py --json`; `write_outputs` saves it as `.mycelium-extra/track-changes/<analysis>/snapshot.json` | yes |
| `mycelium-extra.validation-record.v1` | `skills/verify/scripts/records.py` `_write_bundle` | `skills/verify/scripts/verify.py` `refs` (reads the file; no check of the marker found) | `<analysis>/provenance/validation-<hash>.json` | yes |
| `mycelium-extra.write-consent.v1` | `hooks/gate.py` `write_consent` | `hooks/gate.py` `pending_writes` (checks that the file exists; does not read the marker) | `.mycelium-extra/write-consent/<id>.json` | yes |
| `mycelium-extra.write-pending.v1` | `hooks/confirm_write.py` `prepare` | `hooks/gate.py` `pending_writes`, `write_consent` | `.mycelium-extra/write-pending/<id>.json` | yes |

## Other marker forms

These facts sit outside the table above. Each line gives the file and line where the form shows up.

| Form | Where it shows up | Fact |
|---|---|---|
| `mx-eval-adjudications/1` | `tests/eval/examples/synthetic-adjudications.json:2` | a `schema` value in the synthetic adjudication example |
| `mx-eval-rubric/1` | `tests/eval/rubric.json:2` | a `schema` value in the rubric |
| `mx-eval-scenarios/1` | `tests/eval/scenarios.json:2` | a `schema` value in the scenarios file |
| `"version": 1` | `hooks/validation.py:52` | `read_block` reads `version` from the plan's comment blocks and refuses any value other than the module's `VERSION` |

## Convention 2: records that carry `schema_version: 1`

From 1.0.0-rc.1 these records carry the integer field `schema_version` with the value 1. A reader accepts a record without it, so a record written before the field existed stays valid.

- `approvals/<hash>.json`
- each plan entry in `pending/<session>.json`
- each `repins/<hash>.jsonl` line
- each `launches/` record
- each `gate-errors.jsonl` line
- `tools.json`
- `provenance/complete-<hash>.json`
- each per-corpus summary of `tests/bench/score_gate.py --json`

## Frozen with no marker yet

- `script-pins/<hash>.json` and `loop_guard_hashes.json`: path-keyed maps. The marker form is open (TODO-UD-63-maps).
- The non-JSON files: `plan-<hash>.md`, `outputs-<hash>.tsv`, `lint-<hash>.txt`, `env-<hash>.txt`, `pip-<hash>.txt`, `PROVENANCE.md` and `verify-<hash>.md`.

## Unmarked

| File | Fact |
|---|---|
| `plans/tree.jsonl` | `skills/iterate/scripts/tree.py:46` names the log; each line is an event with no marker. Not frozen: its 1.x column in [State files](state-files.md) is No. |
| `resume.json` | `hooks/resume_run.py:21` names `.mycelium-extra/resume.json`; `save` writes it. Its 1.x status is Not decided (TODO-UD-62). |

## Generated, do not edit

A script writes each of these and nobody edits it by hand.

- `PROVENANCE.md`
- `verify-<hash>.md`
- the track-changes `brief.md` and `report.html`
- `docs/scenario/facts.json`
