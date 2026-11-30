---
name: grill-visual
disable-model-invocation: true
description: Show a grill's open decisions as one slide deck with saved figures, the consequences of each option and answer buttons; you paste the answers back.
---

# Mycelium Extra: Grill visual

Turns the open `user` rows of a grill into one page you can read without guessing: per question, the options, a matrix of what each option leads to, one saved figure (or an honest "no saved figure" slide), and a copy button per answer. The page grants and approves nothing. You answer in chat; grill records the answers as usual.

Use it when a grill round holds one or more open decision rows, above all impactful choices, or when the user asks for a visual grill. It runs only in Claude Code, where the Artifact tool exists. Elsewhere, say `grill-visual needs Claude Code's Artifact tool` and stay in chat.

## Steps

1. **Collect the open rows.** Read the current grill round (or the plan's open rows). Done when each open question has an id, a decision label (`UD-25`, or `Q1` when the plan has none), its options with keys, and, for an answered row, the recorded key and its source.
2. **Fill the evidence.** For each option write every consequence as a line with a tag (`measured`, `stated`, `estimate`, `judgement`, `unknown`, `na`) and, for the first three, a source path. Add what is unknown and what would settle it. Done when no consequence lacks a tag, and no `measured` or `stated` line lacks a source.
3. **Pick the figure.** Use a saved figure that already exists and that you opened. Done when each figure entry says what you saw in it, or the question uses the no-figure form with a table fallback and a stated reason. A missing plot is never made here: making one is a grill plan row the user approves ([../plot-first/SKILL.md](../plot-first/SKILL.md)).
4. **Set recommendations.** Recommend an option only when it is the package default (package, version, value) or you can name the evidence that supports it. A seed, or a package with no default, gets no recommendation (`kind: "seed"` or `"no_default"`). Done when each `recommended` option has a `package_default` or a `recommendation_evidence`.
5. **Write the questions file** to `.mycelium-extra-artifacts/grill-<slug>.json`, following [references/questions-schema.md](references/questions-schema.md). [references/example-questions.json](references/example-questions.json) is a full example. Done when the file is valid JSON.
6. **Build the page** from the repository root. The builder fails with every problem listed, so fix the file and run it again:

   ```bash
   <skill-dir>/../../hooks/mxpy - --questions=.mycelium-extra-artifacts/grill-<slug>.json --skill=<skill-dir> < <skill-dir>/scripts/build_deck.py
   ```

   It writes `.mycelium-extra-artifacts/grill-<slug>.html`, the only file this skill writes besides the questions file (the gitignored folder, never `.mycelium-extra/`, which is gate state). Done when it prints the page path.
7. **Publish.** Call the Artifact tool once with `action: "quickstart"`, `intent: "other"`, then publish the built file with a one-sentence description and the icon `deck`. The page is private by default; tell the user the link and its size. Done when the user has the link.
8. **Take the answers back.** The user pastes lines like `UD-25: option 1` in chat. Hand each to grill as the user's answer to that row. Done when every pasted line is recorded in the plan, or named as unmatched.

## Rules

- Chat stays the record. The page has no write path to the plan, and a line on it approves nothing.
- Say what is unknown. A consequence you could not find is an `unknown` line, not a guess.
- Keep one option per recommendation. The page shows the same evidence as the chat question; if the two differ, fix the file.
- A figure counts only after it was saved and opened. No figure means `unsupported: no inspected figure`, or `table fallback: <reason>`.
- Alternatives to a package default need a named paper, a repo or corpus count, or a measured benchmark. Without one, show the default alone.

The page layout is fixed: right arrow is the next question, down arrow goes deeper (consequences, evidence, answer), and the last slide copies all picks.
