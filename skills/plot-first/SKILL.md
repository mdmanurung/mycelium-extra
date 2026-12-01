---
name: plot-first
description: Make saved, inspected plots the evidence for analysis conclusions; every conclusion links a figure, and an interpretive table needs a stated reason. Use when writing or checking a conclusion from analysis outputs, or when the user asks for plot-first outputs; grill and new-analysis load it themselves. Agent guidance only; it grants no execution permission and never adds an approval step.
---

# Mycelium Extra: Plot first

Every analysis conclusion cites the saved, inspected figure that supports it. This applies to chat replies, analysis docs, reports, `.living/findings/` entries, and handoffs that interpret results. This is agent guidance: reading it grants no execution permission, adds no approval step, and the gate does not enforce it.

Invoked directly with a folder: read `<folder>/<NAME>.md` and the reports it names, list each conclusion with its figure link, table fallback, or `unsupported`, and write nothing. Making a missing plot needs a grill plan.

## Plan the evidence

- When planning, there is no plan yet: start from the repository's output conventions (`.living/conventions.md`, else the scaffold's `outputs/`). When continuing work, read the approved plan (`plans/PLAN.md` or `provenance/plan-<hash>.md`) and the analysis doc first, and reuse plotting code and current figures that answer the question.
- For each question or contrast, name the figure path, its source data, and the comparison the reader should see. Plan uncertainty and diagnostic plots where the inference needs them. Do not predetermine the conclusion.
- A cited figure comes from a script named in a plan Step cell with its file on `Outputs:`. A figure drawn by inline code (`python3 -c`, `Rscript -e`, a notebook cell not in the plan) is exploration and is never cited.
- Name files by what they show, as the repository's conventions say; in a new-analysis scaffold the name starts with the step number (`outputs/03_response_by_visit.pdf`). Do not bake a manuscript figure number into an analysis file name. A manuscript panel reads only its exported source-data table (new-analysis `--panels`); other figures name their source file in the plan row. Source data and model outputs stay as supporting artifacts.

## Make and inspect the plots

- Generate plots from the actual analysis outputs through the approved steps and save each cited figure as a file under `outputs/`. A transient notebook display, an unsaved interactive session, or a figure inside an executed notebook copy under `logs/` is not a cited figure.
- Show the comparison the claim depends on: the replication unit, denominators, missingness, and uncertainty where relevant. Preserve paired or repeated observations. Distinguish observations from model estimates. When the result has no replication unit or is an enumeration (identifiers, gene sets), say so and go straight to the table fallback with that reason.
- Use readable labels, units, legends, and accessible colors. State transforms, exclusions, and interval meanings in the caption or nearby text.
- The caption's first sentence states what the reader should see, as an observation the figure shows, not a conclusion it cannot carry. Mark an incomplete last point (a partial batch, an unfinished time window) as preliminary. Never encode a group by colour alone: add shape, position or a direct label.
- Style follows the project. With lucid-coder installed, its `figure-style` skill sets theme, palette, sizes and export; otherwise the `data-visualization-master` or `evident-charts` skill when installed. Their `[T]` taste rules bend to the project style; their `[E]` integrity rules (bars from zero, no dual axes, uncertainty or n shown) do not.
- Find figures through the run layout ([analysis layout](../../docs/concepts/analysis-layout.md)): the files of `figures(current_run(folder))` first (`outputs/*/figures/` over all step folders; in an older analysis `outputs/current/figures/`, else the newest run), the flat `outputs/` second. Name the step folder on each inspection line: `outputs/03_show`, or a legacy `run_20261104_baseline`, or `flat layout`. A rerun overwrites a step folder, so inspect the figure after the last rerun. A figure with no source-data table of the same stem (`source_data/NN_x.tsv`) is cited as `source data missing` and counts as a gap.
- Inspect the rendered image, never the plotting code, before interpreting. For each figure you cite, write one line where the conclusion lives: the run, the path, what you saw (groups, n, axes, interval type), and any defect such as clipping or a mislabelled group. A figure you could not render (no image viewer, a PDF page you could not open) is `not inspected: <reason>`, and its conclusion stays unsupported.
- Show null, mixed, and adverse results too. Never select panels to support a preferred story. A visual pattern alone establishes neither significance nor causality; keep claims within the design and the statistical evidence.

## Exploring

Before a plan exists, or under an explore run, look at the data one plot at a time.

- Before each plot, say in one line what question it answers and what result would change the next step. Ask the user why a plot they request matters when the reason is not clear.
- After it, record one line in the analysis doc (`<NAME>.md`, Open Questions or Key Findings) tagged `[SHAPE]`, `[PLOT]`, `[FINDING]` or `[NEXT]`, and suggest one next plot. Do not start a separate journal file: the analysis doc and Mycelium's session log hold the trail.
- For an AnnData or single-cell object, follow lucid-coder's `sc-qc` and `sc-embed` skills when installed: they name the plots a reviewer expects and the view/copy traps.
- An exploration plot is never cited. A pattern worth keeping becomes a plan row whose script saves the figure under `outputs/`.

## Write from the evidence

Put the figure link inside the sentence and name the panel as a separate word; the fact tag ends the line, because `verify` counts tags only at line end. Write the path relative to the file the link is in; in a chat reply, write it from the repository root. For example, if the inspected output supports it:

```markdown
- Responses vary across donors ([figure](outputs/03_response_by_visit.pdf), panel B). [agent-derived: `outputs/03_response_by_visit.pdf`]
- Estimates stay imprecise ([figure](outputs/03_response_by_visit.pdf), panel B; wide 95% intervals). [agent-derived: `outputs/03_response_by_visit.pdf`]
```

Separate what the plot shows from the interpretation and its limits. In `.living/findings/`, cite the figure in the entry's prose under its `## F-NNN:` heading; never change the registry table's columns, IDs, or Run/Session cells. Keep numbers bound to their source cells through the analysis doc's `<!-- claims -->` block or Mycelium's `register_value` (`outputs/numbers.json`); a figure citation does not replace numeric provenance.

Before reusing a figure from an earlier run, check it against `provenance/outputs-<hash>.tsv` or run verify `stale`; a figure with no recorded producer is `unsupported`, not stale by eye. Do not invent a citation or treat a planned figure as an observed result.

## Explain the number

Before a headline estimate is reported, say what limits or drives it. A headline estimate is a number a conclusion rests on: an effect size, a count of hits, a correlation. Name each factor that could set it, and cite the inspected figure that shows it for each.

- Prompts, not a complete list: one batch, depth or library size, one donor, one cohort, a filter that removed more than intended, a step that never ran, a baseline left on defaults.
- One line per factor: the factor, and what the figure shows (or does not show) about it. The figure rules above apply: a saved figure you opened, named with its step folder.
- A factor with no figure is `unsupported: no inspected figure`. Do not drop the factor. Making the missing plot needs a grill plan.
- If no limiter can be named from the figures, the estimate is `inconclusive`. Say which half is missing. In the block below, write it as a line whose third cell starts `inconclusive`, for example `inconclusive: no limiter found`.
- Keep the result that would change the decision, and the run-to-run spread where it exists, next to the number.

Record the lines in the analysis doc as a block, so `verify` can find the figure files:

```markdown
<!-- explain
log2FC 1.8 for IL6 | one donor | outputs/03_show/figures/03_by_donor.pdf
log2FC 1.8 for IL6 | batch | unsupported: no inspected figure
-->
```

`verify` reports a cited figure as a gap when it is not a file, not an image or PDF (`.png .pdf .svg .jpg .jpeg .tif .tiff`), or outside the repository. It does not judge whether the figure supports the line.

## Tables as a last resort

First try a plot suited to the question. Use an interpretive table only when the evidence cannot be read faithfully from a plot, such as an exact lookup of identifiers or values. Write `table fallback: <reason>` immediately before the link to the saved table. Size or convenience alone is not a reason.

Plan, manifest, provenance, run-status and `## Outputs` tables, and the tables `verify` prints, keep their formats: they track work rather than interpret results. Machine-readable tables stay supporting outputs.

## Before handing off

Check every result conclusion for an inspected figure link or a `table fallback:` line. Where neither exists, write `unsupported: no inspected figure` at the end of the conclusion, before its fact tag so the tag still ends the line, in the same document, and name the next plot needed; do not move it to a parked list.

```markdown
- The median is 1200 cells per donor; not tested. unsupported: no inspected figure [agent-derived: `outputs/02_cell_counts.tsv`]
```
