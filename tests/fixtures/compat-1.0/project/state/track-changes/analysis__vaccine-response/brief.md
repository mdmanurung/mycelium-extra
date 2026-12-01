# Review brief: analysis/vaccine-response

Snapshot 2026-12-01T07:42:35Z · original plan 84bb5fce · current plan 84bb5fce · focus open

Read-only evidence summary. It approves nothing and does not judge scientific validity.

## Needs attention (1)

### analysis/vaccine-response/scripts/01_select_samples.py edited since approval 84bb5fce

Observed code change; reportable use needs a freeze.

- **Observed:** The bytes differ from the original approval pin. Numbers dropped: none; new: none; other changed lines: 1.
- **Unknown:** Who edited it and why is not recorded here; re-pinned 1x since approval, last 12-01 07:42.
- **Baseline:** Original code baseline: available (the original approval's pin).
- **Current:** Current approval 84bb5fce pinned this script.
- **Authorization:** Edits after an approval re-pin as working code; freeze approves the reviewed bytes.
- **Axes:** difference observed, focus within_path, authorization not_established, consequence not_assessed, attribution unattributed, currency not_checked
- **Evidence:** E-d0b984d5, E-87f54216
- Next: review the diff, then type `freeze 84bb5fce`

## Routine (1)

### Execution record: 4 run(s), 0 failed, 0 unmatched

4 run record(s) for 84bb5fce.

- **Observed:** No failed run recorded.
- **Unknown:** Nothing recorded says whether the runs' outputs are the ones the plan declares.
- **Authorization:** Runs of the current plan carry the current instance or none is recorded.
- **Axes:** difference observed, focus within_path, authorization covered_current, consequence unknown, attribution not_applicable, currency not_checked
- **Evidence:** E-dedfd23b, E-1a692772, E-b33ab891, E-8254f75a
- Next: `/mycelium-extra:verify report 84bb5fce` grades what these runs establish

## Coverage

- focus_events: available
- approvals: available
- snapshots: available
- receipts: available
- claude_transcript: not_requested
- transcript_note: 
- mycelium: present
- Not observed: shell-made edits, file reads, scripts no approval pinned and no run touched, pinned inputs (use verify report), edits to other analyses (no transcript read)
- 3 declared output(s) are not older than the latest code change; that does not show the code produced them
- cross-analysis edits not observed: no transcript was read
