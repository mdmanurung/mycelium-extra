---
name: grill-visual
disable-model-invocation: true
description: Show a grill's open decisions as one slide deck with figures and per-option consequences; you paste the answers back.
---

# Mycelium Extra: Grill visual

Turns the open `user` rows of a grill into one page: per question the options, what each leads to, one saved figure or a no-figure slide, and a copy button per answer. The page grants and approves nothing and has no write path to the plan. You answer in chat; grill records the answers as usual.

Type it when a grill round has open decision rows. It runs only in Claude Code, where the Artifact tool exists. Elsewhere, say `grill-visual needs Claude Code's Artifact tool` and stay in chat.

## Steps

1. **Collect the open rows.** Read the current grill round (or the plan's open rows). Done when each open question has an id, a decision label (`UD-25`, or `Q1` when the plan has none), its options with keys, and, for an answered row, the recorded key and its plan line (`PLAN.md:193`).
2. **Fill the evidence.** For each option write every consequence as a line with a tag (`measured`, `stated`, `estimate`, `judgement`, `unknown`, `na`, `note`) and, for the first three and `note`, a source. A `measured` source names the saved file that holds the number. Add what is unknown and what would settle it. An effort in hours needs its source. Done when no consequence lacks a tag, no sourced line lacks a source, and every `unknown` line has an entry in `unknowns`.
3. **Pick the figure.** Use a saved figure that already exists under the repository root, that you opened, and name the data file behind it. Done when each figure entry says what you saw in it, or the question uses the no-figure form with a `table fallback: <reason>`. A figure counts only after it was saved and opened; without one the slide says `unsupported: no inspected figure`. A missing plot is never made here: making one is a grill plan row the user approves ([../plot-first/SKILL.md](../plot-first/SKILL.md)).
4. **Set recommendations.** Recommend an option only when it is the package default (package, version, value, and where you read it). Recommend another option only with named evidence that the default fails on this data (a paper, a repo count or a benchmark). Show an alternative to a default only with such named evidence; without it show the default alone. A seed, a package with no default, and this repo's own behaviour get no recommendation (`kind: "seed"` or `"no_default"`). Done when each `recommended` option has a `package_default` or a `recommendation_evidence`.
5. **Write the questions file** to `.mycelium-extra-artifacts/grill-<slug>.json`, following [references/questions-schema.md](references/questions-schema.md). [references/example-questions.json](references/example-questions.json) is a full example. The folder is gitignored by `init`; if `git check-ignore .mycelium-extra-artifacts` finds nothing, say so in one line and write there anyway. Done when the file is valid JSON.
6. **Build the page** from the repository root. The builder fails with every problem listed, so fix the file and run it again:

   ```bash
   <skill-dir>/../../hooks/mxpy - --questions=.mycelium-extra-artifacts/grill-<slug>.json --skill=<skill-dir> < <skill-dir>/scripts/build_deck.py
   ```

   It writes `.mycelium-extra-artifacts/grill-<slug>.html`, the only file this skill writes besides the questions file (the gitignored folder, never `.mycelium-extra/`, which is gate state), and says when it replaced an earlier page of that slug. The page is a fragment for the Artifact tool: open it through Artifact, not from a web server. Done when it prints the page path.
7. **Ask first, then publish.** Name the page, its size and the figure count, and say the page is private by default. Publish only after the user agrees. Then call the Artifact tool once with `action: "quickstart"`, `intent: "other"`, and publish the built file with a one-sentence description and the icon `deck`. Done when the user has the link.
8. **Take the answers back.** The user pastes lines like `UD-25: option 1` in chat. Hand each to grill as the user's answer to that row. Done when every pasted line is recorded in the plan, or named as unmatched.

## Rules

- Say what is unknown. A consequence you could not find is an `unknown` line, not a guess.
- Mark at most one option per question as recommended. The page shows the same evidence as the chat question; if the two differ, fix the file.

The page layout is fixed: right arrow is the next question, down arrow goes deeper (consequences, one evidence slide per figure, answer), and the last slide copies all picks.
