# engine-loop

Runs a long search on a package with a skill you installed yourself, then brings the winner back through a plan. It has no search code of its own.

## Synopsis

You type this skill; the agent does not start it on its own (`disable-model-invocation: true`, and Codex's `allow_implicit_invocation: false`).

```text
/mycelium-extra:engine-loop <what to improve> [--ultracode]
```

It needs `tusoskill`, `auto-optimize-code` (Python 3.9 or later) or both, depending on the route.

## Route

| The package has | First | Then |
|---|---|---|
| A method with a benchmark card, and speed matters | tusoskill | auto-optimize-code on the winner |
| A method with a benchmark card, speed does not matter | tusoskill | nothing |
| No benchmark card; speed, memory or size is the aim | auto-optimize-code | nothing |

## What you control

- **The plan rows.** Objective, representative run, what must not move, runs per candidate, seeds, stop rule, repair cap and sealed test split. Each is a `user` row in one `grill` plan.
- **`/goal`.** You type it after approving. It pauses the gate for the session and writes no receipts, so the search's numbers are exploratory.
- **Mid-search changes.** A new gate threshold, objective, filter or early stop comes back to you.
- **The result.** The winner arrives as the branch `exp/<winner>`. You approve its re-run, and `verify` checks it.

## Ultracode

`--ultracode` adds three things. Four independent reviewers try to refute the winner (leakage, statistics, code, callers). An arena runs sibling candidates and scores them on a rubric you approved first. Several targets can search at once, started from the main session; timing searches on one machine disturb each other, so that is your call.

## Enforced versus the agent's instruction

| Step | Kind |
|---|---|
| tusoskill's iteration floor at turn end | Enforced when `"loops"` is `"warn"` or `"block"` in `gate.json` and the run folder is `<repo>/tusoskill/<run_id>/` |
| Each engine's gates, ledgers and stop rules | Enforced by that engine, not by this plugin |
| The approved re-run of the winner | Enforced by the gate, after you clear `/goal` |
| Routing, asking the rows once, keeping the search out of your branch | The agent's instruction |

`tree.py` records only the winner, in research mode. Its method mode, floor and `arena` command are not used here.

See [package-loop](package-loop.md), [iterate](iterate.md) and [grill](grill.md).
