# Plan rows and where each answer goes

Each row is an impactful choice: its own `user` row in the `grill` plan. Where the engine has a default, show it as the recommended answer and name the engine as its source. A seed value, and a row with no default, is asked with no recommended value.

| Row | auto-optimize-code | tusoskill | `tree.py` | Default to show |
|---|---|---|---|---|
| Objective and direction | `init --objective --direction max\|min` | `init --metric --direction higher\|lower` | `--readout` | none |
| Representative run: command and input | `init --command` (holds `{seed}` and `{out}`) | baseline and candidate commands in the benchmark card | `--run-cmd` | none |
| What must not move, and by how much | `init --gates`, `--tests` | protected files, guardrail metrics | `--margin` | auto-optimize-code: outputs match the baseline's |
| Runs per candidate | `init --runs` | repeated-run requirement in the card | `--replicates` | auto-optimize-code, `init --runs`: 5 (installed copy read 2026-12-08; it states no version) |
| Seed values | `init --seed-base` | seeds in the card | in `--margin`'s words | none |
| Stop rule | its stop criterion, and `--floor` for a minimized objective | `init --max-iterations` | `--stop-rule` | tusoskill: 50 iterations |
| Repair cap | a dated line under *Rules added during the search* in `spec.md` | a retry cap in the benchmark card | `--repair-cap` | none |
| Sealed test split | external validation, or none | the split no candidate sees | the card | none |
| Rubric (only for an arena) | not used | the card | `--rubric` | none |

Record a setting changed in auto-optimize-code with `autoopt.py config --set <key>=<value> --reason "<the user's words>"`.
