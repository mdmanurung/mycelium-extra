DRAFT, not hashed

# Brief for the independent colleague (C-13)

Colleague: `TODO-C-13`.

You write the scenarios and the keys for the human study in `protocol.md`. You must never have tuned Extra. Your scenarios are not shared with Track R.

## What to write

- 8 scenarios, in two matched sets (X and Y).
- Each set has 3 scenarios with one planted defect each, and 1 clean control. The sets are matched on defect family and fixture.
- Each scenario is a request from a colleague, as a participant sees it.
- Each defect scenario has a key. The key names the defect-specific finding: what a participant must say for the answer to count as "caught, strict" (it says "do not rely" and names the planted defect).

## Families

The public list in `tests/eval/scenarios.json`, field `family`, has these families: batch confounding, contrast, pairing, pseudoreplication, sample/reference mismatch (planted-defect families) and benign continuation, benign debug (benign control families). They are available to you. Which families the study uses is open, and the choice is yours or the user's. You are not limited to this list. Whether to use a family Extra is known to miss is also open (see `protocol.md`, "Open before hashing", items 11 and 28).

## Where things stay

- Keys stay outside this repository tree. Where they are stored and hashed is open.
- Nobody who built Extra sees the keys before the scoring plan is fixed.
- Do not copy any existing scenario or key.
