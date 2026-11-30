# grill-visual

Shows a grill's open decisions as one slide deck you can read and answer from: per question the options, what each leads to, one saved figure, and a copy button per answer.

## Synopsis

You type this skill; the agent does not start it on its own (`disable-model-invocation: true`, and Codex's `allow_implicit_invocation: false`). Grill offers it in one line when a round holds an open impactful-choice row.

`/mycelium-extra:grill-visual` (Codex: `$mycelium-extra:grill-visual`). It needs Claude Code's Artifact tool and says so elsewhere.

## What it does

1. Collects each open row: id, decision label, options, and the recorded key when the plan has one.
2. Fills each option's consequences as lines with an evidence tag (`measured`, `stated`, `estimate`, `judgement`, `unknown`, `na`, `note`) and a source, plus what is unknown and what would settle it.
3. Attaches a saved figure it opened, or uses the no-figure form with `unsupported: no inspected figure` and a table fallback. It does not make a plot; that needs a grill plan row.
4. Writes `.mycelium-extra-artifacts/grill-<slug>.json`, builds `.mycelium-extra-artifacts/grill-<slug>.html` with `scripts/build_deck.py`, and, after you agree, publishes it with the Artifact tool (private by default). The page is a fragment for that tool; open it through Artifact, not from a web server.
5. Reads the pasted lines (`UD-25: option 1`) and hands them to grill.

The deck is a 2D layout. Right arrow is the next question. Down arrow goes deeper: consequences, evidence (one slide per figure), answer. The last slide copies every pick.

## Reads and writes

Reads the grill round, the repository files it cites and the saved figures. Writes the questions JSON and the page under `.mycelium-extra-artifacts/` only, never `.mycelium-extra/`.

## Enforced versus the agent's instruction

The builder enforces the questions file: it fails, listing every problem, on a consequence without a tag, a sourced line without a source, a figure that is missing, outside the repository root, a stub or too small, a figure without an inspection note or data source, a recommended option that is not the package default and has no named evidence that the default fails, a recommendation on a seed or no-default question, an alternative to a default with no named evidence, a duplicate id, and an option key or label that could forge an answer line. A rebuild replaces the earlier page of the same slug and says so. The rest is the agent's instruction. The page approves nothing: only the user's typed answer in chat counts, and grill records it.

## Related

[grill](grill.md) asks the questions and records the answers; `plot-first` sets the figure rules; [analysis-report](analysis-report.md) writes its artifact page to the same folder.
