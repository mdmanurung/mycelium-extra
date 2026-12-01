# Approved plan fe7b4d89

Approved 2026-12-01 10:16 +0000 in session compat-session. Frozen copy of the plan the mycelium-extra gate approved; do not edit it. Revise the analysis's own plan instead.

---

**Objective.** Test whether the day 28 minus day 0 change in gene expression differs between vaccine and placebo arms (reference: placebo; positive log2FC means higher in vaccine).

Inputs: data/processed/vaccine-cohort/sample_metadata.tsv data/processed/vaccine-cohort/counts.tsv
Outputs: analysis/vaccine-response/outputs/samples_used.tsv analysis/vaccine-response/outputs/de_results.tsv analysis/vaccine-response/outputs/summary.tsv analysis/vaccine-response/outputs/check.json

| # | Step | Choice | Source | Validation |
|---|---|---|---|---|
| 1 | run `analysis/vaccine-response/scripts/01_select_samples.py` | keep preferred_acquisition == TRUE | repo: .living/decisions.md | 24 rows, 12 donors x 2 visits |
| 2 | run `analysis/vaccine-response/scripts/02_paired_test.py` | median-of-ratios; exact permutation; BH, α = 0.05 | repo: .living/decisions.md | sample IDs identical across tables |
| 3 | run `analysis/vaccine-response/scripts/03_summary.R` | hits at padj < 0.05 | default: matches step 2 | summary row count 1 |
| 4 | run `analysis/vaccine-response/scripts/04_check.py` | exact counts file as pinned | default: matches step 2 | check passes |
| 5 | run `snakemake --use-conda --cores 1 -s analysis/vaccine-response/Snakefile` | per-rule conda env | default: matches step 2 | exits 0 |

<!-- validation-bindings {"version": 1, "checks": [{"id": "V1", "plan_row": "4", "required": true, "defined_by": "researcher-approved", "test_paths": ["analysis/vaccine-response/tests/expect.json"], "invocation": ["python3", "analysis/vaccine-response/scripts/04_check.py"], "evidence_path": "analysis/vaccine-response/outputs/check.json"}]} -->

Plan status: READY
