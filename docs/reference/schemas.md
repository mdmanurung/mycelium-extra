# Schema registry

This page lists the `mycelium-extra.<name>.v<N>` schema names that the code in `hooks/`, `skills/` and `opencode/` uses today, and who writes and reads each one. It records what the code does now. It does not choose a marker form (that decision is open as UD-63). It does not say what 1.x keeps readable (open as UD-62). It adds no marker and no freeze.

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

## Other marker forms and records with no marker

These facts sit outside the table above. Each line gives the file and line where the form shows up.

| Form | Where it shows up | Fact |
|---|---|---|
| `mx-eval-adjudications/1` | `tests/eval/examples/synthetic-adjudications.json:2` | a `schema` value in the synthetic adjudication example |
| `mx-eval-rubric/1` | `tests/eval/rubric.json:2` | a `schema` value in the rubric |
| `mx-eval-scenarios/1` | `tests/eval/scenarios.json:2` | a `schema` value in the scenarios file |
| `"version": 1` | `hooks/validation.py:52` | `read_block` reads `version` from the plan's comment blocks and refuses any value other than the module's `VERSION` |
| no marker: `approvals/<hash>.json` | `hooks/gate.py:4680` | the gate writes the approval record under `.mycelium-extra/approvals/` with `write_json`; the record has no `schema` key |
| no marker: `plans/tree.jsonl` | `skills/iterate/scripts/tree.py:46` | `TREE` names the `plans/tree.jsonl` log; each line is an event with no schema marker |
| no marker: `resume.json` | `hooks/resume_run.py:21` | `STATE` names `.mycelium-extra/resume.json`; `save` writes it |
| no marker: bench `dev.json` | `tests/bench/plot_gate_baseline.R:5` | the comment names `<dir>/dev.json`, the output of `score_gate.py --json` on the dev corpus |
