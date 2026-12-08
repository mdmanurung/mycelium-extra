# Mycelium Extra

**Use an LLM for analysis without handing it your judgement.**

Mycelium Extra keeps analysis decisions with the researcher. Before a run it shows each consequential choice with its source. After a run it shows where the record departs from the approved plan, and it shows an unchecked item as a gap. Whether researchers decide better or faster with it was not tested.

It is a plugin for Claude Code, Codex and OpenCode. It works alongside [Mycelium](https://github.com/arjunrajlaboratory/mycelium) or in an ordinary repository.

## The loop

The agent proposes and runs. You decide what the analysis is. The record shows whether it ran that way.

| Step | You type | What happens |
|---|---|---|
| [Plan](docs/plan.md) | `/mycelium-extra:grill <question>` | The agent writes a numbered plan. Each choice says who made it: you, the repository, or a labelled default. Nothing runs. |
| [Approve](docs/approve.md) | `approve` | You read one summary card and approve it. Until then the gate denies the runs the plan covers. |
| Run | ask the agent | The approved steps run. Each leaves a receipt: what ran, on which inputs, with what result. |
| [Verify](docs/verify.md) | `/mycelium-extra:verify <hash>` | The receipts are compared with the plan. A planned run with no receipt shows as a gap, not a pass. |
| [Hand off](docs/handoff.md) | `/mycelium-extra:handoff` | A short file tells the next session where you stopped. |

[Why it works this way](docs/why.md) explains the idea behind the loop. You can follow it with any tool, or by hand.

## What it does not promise

The approval gate denies a covered run that no approval names, of the command forms it reads. Runs it does not read are listed under [Limits](docs/approval-gate.md#limits): for example `make`, an unlisted `bash script.sh`, and a run you start in your own terminal. It is not a security boundary: an agent set on getting around it can. A run can match its plan and still be wrong science, because `verify` checks what ran, not whether the method is right.

## Install

Every host needs Python 3.12 or later.

```bash
# Claude Code
claude plugin marketplace add mdmanurung/mycelium-extra
claude plugin install mycelium-extra@mycelium-extra

# Codex (CLI 0.160.0 or later; then trust the plugin hooks in /hooks)
codex plugin marketplace add mdmanurung/mycelium-extra
codex plugin add mycelium-extra@mycelium-extra
```

OpenCode points its `skills` and `plugins` settings at a checkout. Updates, OpenCode and older systems are in [Installation](docs/installation.md).

On Claude Code, a [task tracker](docs/reference/task-tracker.md) is on in every git or Mycelium project: it files requests that change files into `todo/` and keeps a lab notebook in `labbook/`. Type `tracker off` to stop it in a project. For the 1.0.0 release candidate, see [installation](docs/installation.md#the-100-release-candidate).

## Learn more

- [Documentation site](https://mdmanurung.github.io/mycelium-extra/): the loop, one page per step.
- [Walkthrough](docs/walkthrough.md): one simulated study from question to checked result. [A worked example](docs/example.md) keeps the full real session.
- [Commands](docs/commands.md): every typed command and skill. The [jobs page](docs/concepts/jobs.md) maps all 36 skills to what they are for.
- [Development](docs/development.md) and [Decisions](docs/decisions.md): tests, releases, and choices that still bind.

## Citation

Citation metadata is in `CITATION.cff`. DOI: `TODO-DOI`.

## Contributing and license

See [CONTRIBUTING.md](CONTRIBUTING.md). MIT, see [LICENSE](LICENSE). The bundled analysis template keeps Mycelium's MIT notice in [MYCELIUM_LICENSE](skills/new-analysis/templates/MYCELIUM_LICENSE). Skills adapted from Matt Pocock's MIT-licensed skills carry his notice in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
