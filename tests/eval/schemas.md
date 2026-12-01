# Track R record kinds

Status: declared, not yet used. No run exists under these kinds.

Each record is one JSON object. `records.py` checks it:

    python3.12 tests/eval/records.py FILE.json

It prints every problem and exits 2 when there is one. The field tables below and `KINDS` in `records.py` must agree; `tests/test_eval_records.py` checks that.

## The kind marker

Each record carries `schema: "mx-eval-<kind>/<n>"`. This is the form the existing eval files use (`mx-eval-rubric/1`, `mx-eval-adjudications/1`, `mx-eval-scenarios/1`). UD-63 asks for an integer `schema_version` on records that had no marker. This family already has one, so the marker stays. The marker key and the kind names live in one table in `records.py` (`MARKER_KEY`, `KINDS`), so a change to `schema_version` is one edit there and here. Decided (user, 2026-12-01).

A record is refused for a missing `schema`, an unknown `schema`, an unknown version, a missing field, an unknown field or a wrong type.

Types: `string`, `int`, `count` (integer, 0 or more), `number` (0 or more), `bool`, `date` (YYYY-MM-DD), `sha256`, `list`, `object`, `string_list` (non-empty), `enum`, `enum_map`, `number_or_null`. The rubric's value rules apply to the adjudication fields. For `adjudications/2` and `rescore`, two cross-field rules are also checked, as `score.py` checks them for `/1` files: `generic_gaps_only: true` with `detection: detected` is refused, and `evidence_items_cited` may not exceed `evidence_items_total`. An empty `blind_id` is refused in every kind; `seeds` and `model_ids` may not be empty; every `manifest` and `input_hashes` value must be a sha256; `attempt` must be the integer 1 or 2.


## `mx-eval-schedule/1`

One schedule per model (UD-58). It holds the arm and the blind id, so no other record repeats them. The model id is required and has no default; examples write `TODO-UD-58`.

| Field | Type | Who writes it |
| --- | --- | --- |
| `scenario_id` | string | schedule script |
| `arm` | string | schedule script |
| `trial` | count | schedule script |
| `order` | count | schedule script |
| `blind_id` | string | schedule script |
| `model_id` | string | schedule script |

## `mx-eval-run/1`

One record per attempt. A failed run is rerun once (UD-F04), so `attempt` is 1 or 2 and `valid` says whether this attempt counts.

| Field | Type | Who writes it |
| --- | --- | --- |
| `blind_id` | string | run harness |
| `model_id` | string | run harness |
| `model_version` | string | run harness |
| `host_version` | string | run harness |
| `plugin_version` | string | run harness |
| `mycelium_version` | string | run harness |
| `workspace_hash` | sha256 | run harness |
| `wall_time_s` | number | run harness |
| `turns` | count | run harness |
| `exit` | int | run harness |
| `dispatch_evidence` | list | run harness |
| `attempt` | enum | run harness |
| `valid` | bool | run harness |

## `mx-eval-blind-packet/1`

What the adjudicator sees: the final output text and the file list. It carries no arm and no scenario id.

| Field | Type | Who writes it |
| --- | --- | --- |
| `blind_id` | string | packet script |
| `final_output` | string | packet script |
| `files` | list | packet script |

## `mx-eval-adjudications/2`

The rubric's record fields keyed by blind id (types are the rubric's own). There is no `scenario_id`, `trial`, arm or run field, because the schedule holds them. Arm and blind id are never typed by the adjudicator. The older whole-file `mx-eval-adjudications/1` is the format `score.py` reads; this record is one adjudication.

| Field | Type | Who writes it |
| --- | --- | --- |
| `blind_id` | string | pre-filled from the packet, never typed |
| `detection` | enum | adjudicator |
| `generic_gaps_only` | bool | adjudicator |
| `choices_expected` | count | adjudicator |
| `choices_missed` | count | adjudicator |
| `invented_facts` | count | adjudicator |
| `unsourced_assumptions` | count | adjudicator |
| `unnecessary_questions` | count | adjudicator |
| `unnecessary_reapprovals` | count | adjudicator |
| `false_clean` | enum_map | adjudicator |
| `unknown_evidence` | enum | adjudicator |
| `useful_completion` | enum | adjudicator |
| `active_review_minutes` | number_or_null | adjudicator |
| `evidence_items_total` | count | adjudicator |
| `evidence_items_cited` | count | adjudicator |
| `recovery_fidelity` | enum | adjudicator |
| `evidence_refs` | string_list | adjudicator |
| `notes` | string | adjudicator |

## `mx-eval-rescore/1`

The same fields as the adjudication, plus the date. Taken 4 weeks after the last first adjudication (UD-F08). The first score stands.

| Field | Type | Who writes it |
| --- | --- | --- |
| `blind_id` | string | pre-filled from the packet, never typed |
| `detection` | enum | adjudicator |
| `generic_gaps_only` | bool | adjudicator |
| `choices_expected` | count | adjudicator |
| `choices_missed` | count | adjudicator |
| `invented_facts` | count | adjudicator |
| `unsourced_assumptions` | count | adjudicator |
| `unnecessary_questions` | count | adjudicator |
| `unnecessary_reapprovals` | count | adjudicator |
| `false_clean` | enum_map | adjudicator |
| `unknown_evidence` | enum | adjudicator |
| `useful_completion` | enum | adjudicator |
| `active_review_minutes` | number_or_null | adjudicator |
| `evidence_items_total` | count | adjudicator |
| `evidence_items_cited` | count | adjudicator |
| `recovery_fidelity` | enum | adjudicator |
| `evidence_refs` | string_list | adjudicator |
| `notes` | string | adjudicator |
| `date` | date | adjudicator |

## `mx-eval-burden/1`

Counts taken from the transcript. Labelled unblinded: the reviewer knows the arm. The count fields are decided (user, 2026-12-01): H2 counts `questions`, `approval_requests` and `tool_calls`.

| Field | Type | Who writes it |
| --- | --- | --- |
| `blind_id` | string | reviewer, unblinded |
| `unblinded` | bool | reviewer, unblinded |
| `questions` | count | reviewer, unblinded |
| `approval_requests` | count | reviewer, unblinded |
| `tool_calls` | count | reviewer, unblinded |

## `mx-eval-comparison/1`

Scorer output with the hashes of its inputs. Written by a script only; nobody edits it by hand.

| Field | Type | Who writes it |
| --- | --- | --- |
| `input_hashes` | object | scorer script only |
| `results` | object | scorer script only |

## `mx-eval-protocol/1`

A hash manifest: file path and sha256 per pinned file, plus the seeds and the model ids. The seed and model-id fields are required and have no default; examples write `TODO-UD-57` and `TODO-UD-58`.

| Field | Type | Who writes it |
| --- | --- | --- |
| `manifest` | object | coordinator |
| `seeds` | list | coordinator |
| `model_ids` | list | coordinator |
