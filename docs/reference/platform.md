# Platform

What mycelium-extra needs to run, and where each value is written. Each row quotes one file. When two files disagree, the file named in the row is the source and this page is wrong. `tests/test_ci_pins.py` fails when the floor, the CI images, the Node version or the tested Mycelium versions on this page differ from those files.

## Python

| Topic | Value | Source |
|---|---|---|
| Floor | 3.12 | `hooks/mxpy`: `sys.version_info < (3, 12)`; `hooks/gate_run.py`: `sys.version_info < (3, 12)` |
| Applies to | all 1.x releases | decision UD-33 |
| Launcher candidates | `python3.14`, `python3.13`, `python3.12` | `hooks/mxpy`: `for name in python3.14 python3.13 python3.12; do` |
| Override | `MYCELIUM_EXTRA_PYTHON`, used as is | `hooks/mxpy` header comment |
| CI image | `python:3.12-bookworm` | `.github/workflows/ci.yml`: `{image: "python:3.12-bookworm", locale: C}`, the oldest supported, run under C as bare HPC shells do |
| CI image | `python:3.14-bookworm` | `.github/workflows/ci.yml`: `{image: "python:3.14-bookworm", locale: C.UTF-8}` |
| Older interpreters | reported, not run | `hooks/gate_run.py` stays parseable by Python 3.6 and reports through `on_error`: "mycelium-extra needs Python 3.12 or later, but the hook ran" |
| Dependencies | standard library only | `docs/archive/roadmap/README.md`: "Stdlib only; Python 3.12 or later for hooks and skill scripts" |

## Node

| Topic | Value | Source |
|---|---|---|
| Node | 22 | `.github/workflows/ci.yml`: `node-version: 22`, the job `OpenCode adapter (node)`, which runs `node --test opencode/tests/gate.test.js` |

Node is needed only for the OpenCode adapter tests. The hooks and skills do not use it.

## Hosts

| Host | Version the repo states | Source |
|---|---|---|
| Claude Code | not stated | `docs/installation.md` names no version |
| Codex CLI | 0.160.0 or later | `docs/installation.md`: "Needs Codex CLI 0.160.0 or later." |
| OpenCode | V2; qualified on 2.0.32 | `docs/installation.md`: "Qualified on OpenCode 2.0.32." |

The differences between hosts are in the table `Host compatibility` in `docs/installation.md`.

## Mycelium

| Source | Value |
|---|---|
| `skills/init/scripts/gate_init.py:29` | `TESTED_MYCELIUM = ("0.9.3", "0.11.0")` |
| `docs/installation.md:118` | "Extra is tested against Mycelium 0.9.3 and 0.11.0" |
| Pinned version | TODO-MYCELIUM-PIN: the user names the pinned version |

The two sources do not agree and this page changes neither. The pin is open until the user names the version.

## GitHub Actions

Actions stay on major tags (decision UD-34), for example `actions/checkout@v7` in `.github/workflows/ci.yml`. They are not pinned to a commit.

## R

R is optional. A missing R is reported as a gap, never as a pass. No file states an R version: **not stated**.

| Use | Source |
|---|---|
| scilintr on R code | `docs/installation.md`: "R with scilintr" |
| `Rscript -e` calling `scilintr::lint_project()` | `skills/verify/SKILL.md` |
| Regenerating `docs/example.md` | `docs/development.md`: "with a real `scilintr` and an `Rscript` whose R has it" |
| CI | `docs/development.md`: "CI images have no R, Snakemake or Quarto" |
