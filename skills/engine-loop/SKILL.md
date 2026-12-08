---
name: engine-loop
disable-model-invocation: true
description: "Improve a package's method or speed by driving tusoskill, auto-optimize-code, or one after the other. Use when you want a long automatic search; not for one small change (use package-loop)."
---

# Mycelium Extra: Engine loop

Two outside skills run the search. This skill picks which, asks the plan rows once, and brings the winner back through a plan and `verify`. It has no search code of its own.

- `tusoskill`: a better score for a method against a frozen benchmark.
- `auto-optimize-code`: faster, leaner or smaller code with outputs held fixed.

Both must be installed as skills. If one the route needs is missing, say so and stop. auto-optimize-code needs Python 3.9 or later, so check `python3 -V` and name a newer interpreter when the default is older.

## 1. Route

| The package has | First | Then |
|---|---|---|
| A method with a benchmark card, and speed matters | tusoskill | auto-optimize-code on the winner |
| A method with a benchmark card, speed does not matter | tusoskill | nothing |
| No benchmark card; speed, memory or size is the aim | auto-optimize-code | nothing |

A benchmark card is a file such as `bench/card.md` that names the metric, its direction, the splits and the protected files. Package tests are pass or fail, so they are a gate for auto-optimize-code and never a score for tusoskill. With no card and a wish for a better method, ask the user to write the card first.

Tell the user the route in one line and wait for a yes.

## 2. Ask the rows once

Put the rows in `references/engine-rows.md` into one `grill` plan, each as its own `user` row, and wait for approval. Never fill one in yourself. Then copy the answers into the engines as that file maps them. When an engine's own interview reaches a question the plan answered, give it the answer; do not ask the user again. Its other questions (machine, environment, shipping) it asks itself.

## 3. Pause the gate for the search

The search runs for hours with no approval in between. Ask the user to type one of these after approving the plan:

- auto-optimize stage: `/goal <WORK>/autooptimize/ended.json exists, shown by ls`
- tusoskill stage: `/goal tusoskill stop-check --root <RUN_ROOT> exits 0, shown by its output`

`/goal` pauses the gate for the session and writes no receipts, so everything the search produces is exploratory. Never type it for the user. Without it, or `gate off`, the gate keeps asking and the search stalls.

## 4. Run the engine

Load the engine's skill and follow it. Its ledger is the record of the search; do not mirror its iterations into `plans/tree.jsonl`.

**tusoskill.** Put the run root at `<repo>/tusoskill/<run_id>/`. The loop guard finds a run only within two folders of the repository root, and with `"loops": "block"` or `"warn"` it runs the engine's `stop-check` at turn end. Add `tusoskill/` to `.gitignore` (and `.Rbuildignore` in an R package). With its `scripts/protected_hashes.py`, run `create --out <RUN_ROOT>/protected.json <files>` before the first candidate and `verify --manifest <RUN_ROOT>/protected.json` before reading the winner.

**auto-optimize-code.** Keep `WORK` outside the repository, by default `~/auto-optimize/<date>-<name>/`. Start it in repository mode (`init --repo`), so the package is never written to. Pass the package's check command as `--tests`.

**Both in sequence.** Start auto-optimize-code from the commit that holds the tusoskill winner, only after that engine's `stop-check` exits 0. Add a gate that the winner's outputs match.

## 5. Questions during a search

auto-optimize-code says a running search does not wait on the user. That holds for questions that change no result. These are the user's, so end the phase and ask:

- a gate's threshold, the objective or how it is computed, or a `reset`;
- a new filter, split, seed count or dependency;
- a stop earlier than the approved rule. For tusoskill, run `record-blocker --kind user` only when the user says to stop.

## 6. Bring the winner back

1. Get the winner into a branch. tusoskill: copy the code in `<RUN_ROOT>/final_method/` into the package's source files on a new branch `exp/<winner>` and commit it, leaving the run folder out. auto-optimize-code: ship with `after.ship=branch` only, never `apply` or `github`, then name that branch `exp/<winner>`.
2. With `--ultracode`, review the winner first, while `/goal` still holds (see `references/ultracode.md`).
3. Ask the user to type `/goal clear`, so the gate is back on.
4. Write a `grill` plan that re-runs the benchmark and the package check on `exp/<winner>` with fresh `Outputs:` paths. Run it under approval, then `verify`. A sealed test split is scored here, once.
5. Record the result in the tree, with the approved run's receipt:

```bash
T="<skill-dir>/../iterate/scripts/tree.py"; X="<skill-dir>/../../hooks/mxpy - --analysis engine/<name>"
$X add <winner> --question "winner of <engine> run <id>" --run-cmd "<cmd>" --readout "<name>" --replicates <N> --margin "<row>" --repair-cap <N> --stop-rule "<row>" < $T
$X run <winner> --receipt <N> --readout-value "<line>" --log <log> < $T
$X answer <winner> --outcome better|same|worse --summary "<engine, run folder, score>" --figure <path> < $T
```

`tree.py` cannot judge a stop rule in words, so show the user the engine's own stop evidence and run `stop --reason rule` after their yes. In an R package, add `engine/` to `.Rbuildignore`.

Every conclusion cites a saved figure you opened (`/mycelium-extra:plot-first`). A score from the search alone is exploratory: report the approved re-run's numbers.

## Boundaries

- Approves nothing, types no gate word, and never edits an engine's ledger by hand.
- Never lets an engine write to the user's branch. auto-optimize-code ships a new branch or nothing.
- Uses the tree in its default research mode. The floor and the frozen evaluator belong to tusoskill here, so `iterate`'s method mode and `tree.py arena` are not used.
- Runs a Workflow only when the user typed `--ultracode`.
