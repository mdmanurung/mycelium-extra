# Task tracker and lab notebook

Mycelium Extra files each request that changes files, keeps its evidence, and writes a lab notebook. It is on in every project: a git repository or a folder with `.living/`. It never runs in your home folder. Claude Code only.

## What you type

| Word | Effect |
|---|---|
| `accept` or `accept <task>` | The agent works through the checklist without asking to continue |
| `note: <text>` | The text is added to today's notebook page |
| `tracker off`, `tracker on` | Stops or resumes the tracker in this project |

`accept` does not cover permission prompts, a choice that changes an analysis result, the analysis gate's approval, or push, merge and delete.

## What it writes

| Path | Holds |
|---|---|
| `todo/<date>-<slug>.md` | Status, filed and finished dates, result, what needs you, next step, checklist, what was not checked, what did not work, choices made, file links, figures, request, reason and cited commands |
| `labbook/<date>.md` | An entry when a task closes, waits or is blocked, or the session ends; your notes. Appended only |
| `labbook/README.md` | Open aims, dead ends, index by date |
| `labbook/week-<year>-W<nn>.md` | A summary of last week, made at the first session of a week |
| `.mycelium-extra/tasks/` | The command and edit log (`E1`, `E2`, ...) and the tracker's state |

In a project without `.living/`, a `todo/` or `labbook/` folder the tracker creates is listed in `.git/info/exclude`. In an R package it is added to `.Rbuildignore`.

## How a task closes

A task is filed at the first file change after your request. Later requests join it until it is done. A ticked line must cite a successful log id, such as `(E4)`. When every line is ticked and the **Result** and **Needs you** lines are filled, the task closes.

The agent is stopped once, then let go, when: the task has no checklist; a ticked line has no successful id; a finished task has no result; or you accepted the checklist and a line is still open. Setting Status to `waiting` or `blocked` ends the last case.

## Turn it off or remove it

- One project: type `tracker off`. `tracker on` resumes it.
- Every project: uninstall the plugin. There is no global switch.
- What stays behind: `todo/` task files, `labbook/`, `.mycelium-extra/`, and the lines it added to `.git/info/exclude` and `.Rbuildignore`. Delete them yourself.

With Mycelium, each task also gets a row in `todo/TODO_REGISTRY.md`.

## Limits

- A hook checks that cited commands succeeded. It cannot check that they prove the line.
- A pipeline or `;` chain can hide a failure; the log says so beside it. A background command has no known result, and an interrupted one counts as failed.
- While a handoff is armed, a new session does not list open tasks.
- Files changed by shell commands are found through git. Ignored files are not seen.
- Two sessions in one project get separate tasks if both were active in the last 30 minutes; their file lists can overlap.
- Common secret forms are redacted. Check task files before you commit them.
- The guard on the log refuses recognised writes only.
