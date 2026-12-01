Written 2026-12-01 10:16 +0000 by mycelium-extra verify.

# Verify plan fe7b4d89: CONFORMS_WITH_GAPS

Ran as planned  yes: 5 of 5 steps ran, 6 run(s), all completed  
Numbers match   yes: 8 of 8 claimed cells match  
Code checks     lint clean; script `analysis/vaccine-response/scripts/01_select_samples.py` ran as edited since approval  
Not checked     4 Validation cell(s) are prose; 6 open gap(s), first: `analysis/vaccine-response/Snakefile` was modified when it…;…  
Next            close the first gap: `analysis/vaccine-response/Snakefile` was modified when it ran, so no commit holds the code that…  

Approved 2026-12-01 10:16 +0000 - analysis folder `analysis/vaccine-response` - 6 run(s) under this plan - HEAD bc920a6d97e7 (uncommitted changes)

## Scope

- Checked against approval instance b947cbccfab3ad0a: 6 run(s) under it - launch evidence 6 matched, 0 unmatched, 0 ambiguous, 0 legacy (launch link not recorded).
- Tried before: 0 earlier plan revision(s) and 0 explore run(s) before this approval; `multiplicity fe7b4d89` lists them.
- Producers: 4 of 4 output(s) have a supported producer; 0 candidate, 0 unresolved (only a supported producer is named).
- Qualification: **not qualified** (not established: code and input identity, required validation, no open gap); separate from the verify status below, and not a scientific judgement.

| Evidence | State | Basis |
|---|---|---|
| authorization | established | 6 of 6 run(s) are matched launches under approval instance b947cbccfab3ad0a |
| completion | established | all 5 planned step(s): the latest attempt of each completed |
| code and input identity | not established | script `analysis/vaccine-response/scripts/01_select_samples.py` ran as edited since approval; no approval froze that version |
| lineage | established | 4 file(s) under 4 declared output(s) have a supported producer (a matched attempt saw each change) |
| required validation | not established | `V1` unsupported |
| claim linkage | established | 8 claim cell(s) matched and their outputs have supported producers |
| no blocking finding | established | no finding blocks this plan |
| no open gap | not established | 6 gap finding(s) open, listed under Findings |

- Limitation: code and input identity not established: restore or re-approve the changed code or input (`freeze <hash>` for code changed since approval, then run the plan again), or pin it with a content hash. 3 of 8 dimensions are not established. 6 gap finding(s) open.

## Planned scripts

| Script | Status | Last run | Notes |
|---|---|---|---|
| `analysis/vaccine-response/Snakefile` | ran (exit 0 from hook event) | 2026-12-01 10:16 +0000 | modified when it ran; wrapper |
| `analysis/vaccine-response/scripts/01_select_samples.py` | ran (exit 0 from hook event) | 2026-12-01 10:16 +0000 | ran code no approval froze; modified when it ran |
| `analysis/vaccine-response/scripts/02_paired_test.py` | ran (exit 0 from hook event) | 2026-12-01 10:16 +0000 |  |
| `analysis/vaccine-response/scripts/03_summary.R` | ran (exit 0 from hook event) | 2026-12-01 10:16 +0000 |  |
| `analysis/vaccine-response/scripts/04_check.py` | ran (exit 0 from hook event) | 2026-12-01 10:16 +0000 | untracked when it ran |

## Pinned inputs

| Input | Pinned | Now |
|---|---|---|
| `data/processed/vaccine-cohort/counts.tsv` | sha256 914e90d45f3d | sha256 914e90d45f3d |
| `data/processed/vaccine-cohort/sample_metadata.tsv` | sha256 528eb39bc0b3 | sha256 528eb39bc0b3 |

## Outputs

| Output | Written | By | Evidence | Fingerprint |
|---|---|---|---|---|
| `analysis/vaccine-response/outputs/samples_used.tsv` | 2026-12-01 10:16 +0000 | `python3 analysis/vaccine-response/scripts/01_select_samples.py` at 2026-12-01 10:16 +0000 | attempt-observed, supported | sha256 b980761d554c |
| `analysis/vaccine-response/outputs/de_results.tsv` | 2026-12-01 10:16 +0000 | `python3 analysis/vaccine-response/scripts/02_paired_test.py` at 2026-12-01 10:16 +0000 | attempt-observed, supported | sha256 67c17edf1d9b |
| `analysis/vaccine-response/outputs/summary.tsv` | 2026-12-01 10:16 +0000 | `Rscript analysis/vaccine-response/scripts/03_summary.R` at 2026-12-01 10:16 +0000 | attempt-observed, supported | sha256 409ac0ca64d2 |
| `analysis/vaccine-response/outputs/check.json` | 2026-12-01 10:16 +0000 | `python3 analysis/vaccine-response/scripts/04_check.py` at 2026-12-01 10:16 +0000 | attempt-observed, supported | sha256 284f6dd10d2f |

## Recovery

Steps with more than one attempt under this approval, every attempt in order. The step's outcome above is its latest attempt's; an earlier failure is not erased by a later success.

Step `analysis/vaccine-response/scripts/01_select_samples.py`
- 2026-12-01 10:16 +0000 `python3 analysis/vaccine-response/scripts/01_select_samples.py`: succeeded (exit 0)
- 2026-12-01 10:16 +0000 `python3 analysis/vaccine-response/scripts/01_select_samples.py`: succeeded (exit 0); changed from the previous attempt: script `analysis/vaccine-response/scripts/01_select_samples.py` content changed
  Verdict: no failed attempt was followed by a success

## Validation

Approved acceptance checks (`<!-- validation-bindings -->`), each against its matched run's result; `declared` is the plan's own claim and is not verified.
- `V1` (plan row 4, required; declared researcher-approved, not verified): unsupported - the data-contract result is passed (exit 0)

## Rerun evidence

Entry points the plan names, never launched by verify: `declared`, `rerun attempted` (a matched run after the outputs were saved) and `rerun reproduced specified artifacts` (equal content hashes) are different facts.
- `analysis/vaccine-response/Snakefile`: entry point declared; no saved provenance outputs table, so a rerun has nothing earlier to be compared with

## Lint

0 `ANALYSIS_OK` waiver(s).

## Claims

- `analysis/vaccine-response/VACCINE_RESPONSE.md`: 8 verified (0 via transform), 0 verified-truncated, 0 mismatch, 0 unverified, 0 explore-only; 8 other number(s) not claimed
  - Coverage: 1 block(s), 8 claim line(s); 8 cell(s) checked, 8 matched, 0 truncated, 0 mismatched, 0 unverified; 8 prose number(s) listed, not checked. A match is the cell rounded to the claim's last digit; a truncated match is its own count, not a full match.

## Citations

- none found (a citation needs a DOI, a `PMID:` number or an `arXiv:` number to be checked).

## Findings

- **gap**: `analysis/vaccine-response/Snakefile` was modified when it ran, so no commit holds the code that ran.
- **gap**: `analysis/vaccine-response/Snakefile` is a wrapper, and no Snakemake records show which steps ran inside it.
- **gap**: `analysis/vaccine-response/scripts/01_select_samples.py` ran at 2026-12-01 10:16 +0000 as edited since approval (approved 102be7022f98, ran 861fe1e2bc69); no approval froze that version. `freeze fe7b4d89` shows the diff and approves it; then run the plan again.
- **gap**: `analysis/vaccine-response/scripts/01_select_samples.py` was modified when it ran, so no commit holds the code that ran.
- **gap**: `analysis/vaccine-response/scripts/04_check.py` was untracked when it ran, so no commit holds the code that ran.
- **gap**: Validation `V1` (plan row 4, required; declared researcher-approved, not verified) has unsupported evidence: the data-contract result is passed (exit 0); not established, so the plan's acceptance expectation is not counted as met.
- **info**: Edited since approval and re-pinned by the gate (a working scope, not a freeze): `analysis/vaccine-response/scripts/01_select_samples.py` x1 (last 2026-12-01 10:16 +0000). `freeze fe7b4d89` shows the diffs and approves them.
- **info**: 3 other script(s) in the analysis folder are not in the plan, and no run of them since the approval was recorded.
- **info**: Fact tags in `analysis/vaccine-response/VACCINE_RESPONSE.md` Key Findings: 5 agent-derived.
- **info**: Conda env `vaccine-env` (session `CONDA_PREFIX`): 2 packages recorded; 1 pip package.
- **info**: Rule env `analysis/vaccine-response/envs/step02.yaml` (rule `step02_paired_test`): file sha256 78707a2b6318, 1 packages recorded; 1 pip.
- **info**: scilintr: 4 Python file(s) clean.
- **info**: scilintr: 2 R file(s) clean.
- **info**: 8 number(s) in `analysis/vaccine-response/VACCINE_RESPONSE.md` near its claims block are not claims, so not checked: L21 `0.05`, L21 `28`, L21 `0`, L24 `2`, L24 `924`, L25 `12`, L25 `6`, L25 `6`.
- **info**: No DOI, PMID or arXiv ID in the checked document(s).
- **info**: 4 Validation cells are prose only; nothing checks them.

## Not visible to verify

- A receipt's time is when the gate's hook fired. A run Claude Code moved to the background writes its outputs after that, so such outputs show as not tied to a run.
- Mycelium's lineage covers finished Mycelium sessions only.
- Code run through MCP notebook tools (`nb_*_execute`) bypasses both the gate and the lineage.
- A run of a planned script proves it ran, not that it implements the plan's choices; that is what the review step checks.
- Claims are checked only where a document's `<!-- claims -->` block names the output cell; other numbers in the text are listed, not checked, and a verified claim matches its cell, not the truth.
- A resolved citation shows that the identifier exists and that its title and first author appear in the citation text; it does not show that the paper supports the sentence citing it.
- With `snakemake --use-conda`, a rule's env is read only from a literal `conda:` path in the Snakefile or its literal `include:` files, matched to a built env under `.snakemake/conda/` by the env file's bytes; any other rule env is a gap. The folder layout was checked against one real run (Snakemake 9.27.0 with conda 24.9.2 (one real run, 2026-10-20)); other Snakemake or conda versions are not validated.
- Pip packages are read from the conda env's site-packages: one uninstalled after the run is not seen, and `pip install --user` packages under `~/.local` are not read.

Verify status: CONFORMS_WITH_GAPS
