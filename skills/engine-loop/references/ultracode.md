# Ultracode steps

Run these only when the user typed `--ultracode` with the skill. That typed flag is the opt-in the Workflow tool asks for.

## The gate

The review and arena agents run code. A `/goal` pause is kept per session, and in a probe on 2026-12-08 a Workflow agent's `CLAUDE_CODE_SESSION_ID` was the main session's. If a Workflow agent's run is still denied, ask the user to type `gate off`, and `gate on` afterwards. Run the review before `/goal clear`, or its agents need approval.

## Parallel targets

Use one search per independent target (a function, a method), each with its own `WORK` or run root.

Start them from the main session, not from a Workflow. In a probe on 2026-12-08, a `general-purpose` Workflow agent had no Agent tool, and auto-optimize-code needs subagents.

Timing searches that share a machine disturb each other's numbers. Before starting more than one, ask the user whether the objective is time or memory, and whether each search gets its own node. This is their row.

## Review the winner

Call the Workflow tool with this script and `args: {"repo": "<path>", "branch": "exp/<winner>", "base": "<commit>", "evidence": "<card, ledger and log paths>"}`.

```js
export const meta = {
  name: 'engine-loop-review',
  description: 'Four independent reviewers try to refute an engine search winner',
}
const LENSES = {
  leakage: 'Did the winner read test labels, protected files, split order or file names, or tune on the scored split?',
  statistics: 'Is the gain larger than run-to-run noise, and does it hold on every split and seed in the ledger?',
  code: 'Does the diff change behaviour outside the objective, special-case the benchmark input, or drop a check?',
  blast_radius: 'Which callers of each changed export would see a different result? Prove each by running code.',
}
const SCHEMA = {
  type: 'object',
  properties: {
    refuted: {type: 'boolean'},
    findings: {type: 'array', items: {type: 'object', properties: {where: {type: 'string'}, problem: {type: 'string'}, how_known: {type: 'string'}}, required: ['where', 'problem', 'how_known']}},
    not_checked: {type: 'array', items: {type: 'string'}},
  },
  required: ['refuted', 'findings', 'not_checked'],
}
const names = Object.keys(LENSES)
const results = await parallel(names.map(name => () => agent(
  `Repository ${args.repo}. Compare ${args.base}..${args.branch}. Evidence: ${args.evidence}.\n` +
  `Try to refute that the winner is a real, safe improvement. ${LENSES[name]}\n` +
  'Change no file in the repository. Set refuted=true only with a finding you can point at. List what you could not check.',
  {label: name, schema: SCHEMA})))
return names.map((name, i) => ({lens: name, result: results[i]}))
```

Show the user every finding and every `not_checked` line before the promotion plan. A reviewer that returned `null` did not review: say so.

## Arena of siblings

Use it when sibling candidates answer one decision and the score alone does not rank them. The rubric is the user's `Rubric` row, approved before any sibling runs. Call the Workflow tool with `args: {"rubric": "<criteria>", "cmd": "<approved command>", "out": "<absolute folder outside the repo>", "siblings": ["<branch>", "<branch>"]}`.

```js
export const meta = {
  name: 'engine-loop-arena',
  description: 'Run sibling candidates, then score them on a rubric fixed first',
  phases: [{title: 'Run'}, {title: 'Score'}],
}
if (!args.rubric) throw new Error('no rubric: fix it before the runs')
const RUN = {
  type: 'object',
  properties: {branch: {type: 'string'}, exit: {type: 'integer'}, readout: {type: 'string'}, log: {type: 'string'}},
  required: ['branch', 'exit', 'readout', 'log'],
}
const SCORE = {
  type: 'object',
  properties: {winner: {type: 'string'}, scores: {type: 'string'}, why: {type: 'string'}},
  required: ['winner', 'scores', 'why'],
}
const runs = await parallel(args.siblings.map((branch, i) => () => agent(
  `In your worktree run git switch --detach ${branch}, then run exactly: ${args.cmd}\n` +
  `Write all output and the log under ${args.out}/${i}. Change no tracked file. Quote the readout line from the log. ` +
  'If an input is missing from the worktree, report a non-zero exit and name it.',
  {label: `run:${branch}`, phase: 'Run', schema: RUN, isolation: 'worktree'})))
const ok = runs.filter(r => r && r.exit === 0)
if (ok.length < 2) return {runs, verdict: null, note: 'fewer than two siblings ran'}
const verdict = await agent(
  `Score each sibling on each criterion of this rubric, from the logs, then pick one.\nRubric: ${args.rubric}\n` +
  `Runs: ${JSON.stringify(ok)}`, {phase: 'Score', schema: SCORE})
return {runs, verdict}
```

The pick is advice. Record it in the winner's `answer --summary`, and let the approved re-run produce the reported number.
