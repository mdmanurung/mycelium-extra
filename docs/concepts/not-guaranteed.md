# What is not guaranteed

This page says what Mycelium Extra does not promise. It is the threat model in plain words. Read it before you rely on a status line in a write-up.

![The tool can inspect covered runs, recorded receipts and declared evidence. Unobserved tools, unchecked method choices and scientific validity remain outside what those records establish.](../figures/observation-boundary.svg)

This is an observation boundary, not a security boundary. A matching record can coexist with an incorrect analysis or activity the hooks never observed.

## The threat model

The gate is built for an agent that is careless, over-eager, or steered by text in its context: a file, a tool result or an old handoff that says "approve". Against that, it asks three questions. Can consent be forged by accident or by injected text? Can a covered run slip past unseen? Does every failure show up as a visible gap?

It is **not a security boundary.** An agent with shell access that is set on bypassing the gate can do so. So can you, because your own typed words are the only consent the gate recognises. The gate catches execution mistakes and shows gaps. It does not defend against someone who wants to defeat it.

## The confirmation steps are instructions, not rules

Several skills ask you before they write: `verify write`, `decision-status`, `harden`, `idea-triage` and `new-analysis`. That "ask first" step is part of the agent's instructions. Nothing in the gate enforces it. Only the `approve`, `freeze` and `allow explore` messages you type are enforced, and the gate answers those itself.

## Runs the gate does not trace

A run of this kind is not denied and leaves no receipt. The hooks fire only on the agent's tool calls, so a run you start yourself (RStudio, your own terminal) is neither denied nor recorded, and `verify` shows that step as `no receipt`. It can report the step as run only when other records, such as Snakemake's, show it. From [the approval gate's Limits](../approval-gate.md#limits):

- build tools, task runners and schedulers outside `gated_commands`: `make`, a `pixi run`, `just` or `npm run` task, `at` and `batch`;
- `bash script.sh` or `./run.sh` outside `gated_paths`: what a script runs inside is not read;
- `python -m runpy` and `runpy.run_module(...)`, and `eval` of a variable;
- a script written in an earlier call and then run;
- code run through an MCP notebook tool (`nb_*_execute`) or any other tool the gate does not match. It bypasses both the gate and the lineage;
- a file a script sources or imports, unless you list it on the plan's `Inputs:` line.

Runner operands that are a shell expansion (`python3 $f`, a loop variable, `$(...)`, find's `{}`) are denied rather than traced, so write script paths literally. The current list is in [Forms the gate does not trace](https://github.com/mdmanurung/mycelium-extra/blob/main/docs/reference/gate.md#forms-the-gate-does-not-trace).

A `run.sh` that does real work when given `-n` runs without a plan and is not checked: a `-n` dry run passes the gate. Only a true dry run passes: an environment prefix, a script named `snakemake`, `bash -s`, `snakemake -- -n` and an unresolved expansion or glob in a path or argument are still denied.

State written in ways the gate cannot read is not caught. Some removals of the `.mycelium-extra/` folder (for example `git clean -fd` while it is untracked and not ignored, or a script that deletes it) are not seen. A gate whose `gate.json` is gone is off and says nothing; `verify` then reports the plan's runs as unrecorded, which is a gap.

A host that never runs the hook cannot be controlled by it. A gate that fails open (the default) says so and logs it; set `"on_error": "deny"` if you prefer it to block.

## A switched-off gate records nothing

While `gate off` is set, or a `/goal` pause holds, the gate checks nothing and writes no receipts. The [task tracker](https://github.com/mdmanurung/mycelium-extra/blob/main/docs/reference/task-tracker.md) is separate and keeps recording until `tracker off`. `verify` then sees those runs as missing, never as conforming, so a plan whose runs all happened in that window reports gaps. Mycelium's own hooks are separate: its Stop check can still ask for `.living/` updates after real work. The `/goal` pause reads Claude Code 2.1.316's `goal_status` transcript lines; another version may write them differently, and the pause then lasts until `/goal clear` or `gate on`.

## The task tracker copies what you type

On Claude Code, the [task tracker](https://github.com/mdmanurung/mycelium-extra/blob/main/docs/reference/task-tracker.md) copies your request and its commands into `todo/` and `labbook/`. It redacts common secret forms only. In a Mycelium project these folders are not excluded from git, so read them before you commit or share.

## Edits after approval


An edit to a script the plan lists is re-pinned with a notice, not blocked. A covered run can therefore execute code newer than the code you approved. Your approval is for the plan and its pins as shown. `freeze` and `verify` show what changed, and a reportable run of code no approval froze is a gap.

## Overlap notes compare names, not writes

The card's input/output overlap note reads the plan's `Inputs:` and `Outputs:` lines and nothing else. A script can still write over an input it never declared, or write through a path the plan did not name. No note on a card is not a statement that the raw data are safe; keep the raw files read-only if that matters.

## Weak fingerprints

A pin by size and time, or by folder listing, misses an edit that keeps both (for example `cp -p`). The notice says which fingerprint each input got. A receipt records the environment a job declares, not the one it resolved. A job ID records a submission, not its outcome; check `sacct` or the job log. On Codex 0.160.0 the exit status is `unknown`, which `verify` shows as a gap.

## What `verify` cannot show

- Whether the code implements the plan's choices. A run of a planned script proves it ran. That is the job of review.
- Whether a number is true. A claim is checked against its output cell, and only where a `<!-- claims -->` block names the cell. Other numbers in the text are listed, not checked.
- Whether a cited paper supports its sentence. A resolved citation shows the identifier exists and matches the text next to it.
- What a validation binding's author intended. `defined_by` is the plan's own claim.
- Runs outside the gate's view (the list above) and Mycelium's lineage for sessions that have not finished.
- Anything on a host that dropped its hook events.

`verify` never re-runs the analysis. `CONFORMS` means the records agree with the plan. It does not mean the run is complete in the world.

## Scientific validity is out of scope

The tool checks that what ran matches what you approved, and it shows what it could not check. It does not judge whether the question, the method, the model, the thresholds or the interpretation are right. A plan can be approved, run, verified as `CONFORMS` and be scientifically wrong. Review, replication and your own judgement stay with you.

## Findings from the 0.14.0 review

Two independent reviews of 0.14.0 found, among others, these limits. Version 0.14.1 fixed some of them, and the rest stay documented here:

- **Fixed in 0.14.1:** combined shell flags such as `bash -lc` could write an approval record; loops, `$VAR`, `pushd` and container wrappers slipped past unseen; a citation past the 40th was never flagged; a frozen plan's text was never re-hashed.
- **Still true:** some state-deleting commands are not seen (above); `make` and `bash <script>` are untraced; the OpenCode adapter depends on the plugin being loaded; native Claude Code and Codex sessions, and hook timeouts, were not tested in the review. A host started from Bash does fire the prompt hook (native evidence of 2026-10-16), so the gate denies a Bash call whose `claude`, `codex` or `opencode` prompt is a consent phrase; a host started from inside a script or an interpreter's code is not read, and so is a phrase built at run time (`$(echo approve)`, or a shell variable other than a `for` loop's), written to a file by `tee` and read back with `<`, handed on by `xargs`, read from a file an earlier call wrote (`claude -p < file`), or placed after an option value such as `sudo -u x`. The gate does read an argument, a here-string, a heredoc, text piped through any stages or a brace group, a file the same command wrote, `if`/`while`/`do` bodies and a `for` loop's values.
- **Validated on one version only:** `verify`'s per-rule conda environment record for `snakemake --use-conda` was checked against one real run (Snakemake 9.27.0 with conda 24.9.2). Other versions are not validated, and a run wrapped in a script is a gap, not a record.

For what the tool does promise, see [The control model](control-model.md) and [Gaps and passes](gaps-and-passes.md).
