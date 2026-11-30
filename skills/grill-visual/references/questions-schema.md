# Questions file schema

`scripts/build_deck.py` reads one JSON object. It fails with every problem listed, each as a path such as `questions[0].options[1].basis[2].src`. Text fields are plain text; write `` `code` `` for code or a path and it renders as code. HTML is escaped.

## Deck

| Field | Required | Meaning |
|---|---|---|
| `slug` | yes | Lowercase letters, digits, `-`. The page is `.mycelium-extra-artifacts/grill-<slug>.html`. |
| `title` | no | Two to four words; the page title. Default `Grill Deck`. |
| `lead` | no | One sentence on the title slide. Not `approve`, `approved` or `granted`: the page approves nothing. |
| `questions` | yes | One or more question objects. Each becomes a column. |

## Question

| Field | Required | Meaning |
|---|---|---|
| `id` | yes | Unique, `[a-z][a-z0-9-]*`. Used in slide links. |
| `ud` | yes | Unique decision label, such as `UD-25` or `Q1`: 1 to 16 letters, digits or `-`. The copied line is `<ud>: option <key>`. |
| `short` | yes | Three or four words for the summary table. |
| `question` | yes | The question, as a sentence. |
| `why` | yes | List of one or two sentences on why it is open. |
| `gloss` | no | Terms a reader may not know. |
| `trade` | yes | `{text, tag, src}`: the trade-off in one sentence, evidence-tagged. |
| `keyline` | no | One line under the options. |
| `details` | no | List of paragraphs for the "Wording and basis" drawer. |
| `kind` | yes | `choice`, `seed` or `no_default`. The last two forbid a recommendation and a package default. A `choice` whose question or option names mention a seed is refused. |
| `recorded` | no | `{key, date?, src}`: the answer already in the plan. `src` is the plan line (`PLAN.md:193`). Absent for an open row. |
| `options` | yes | Two or more options. |
| `rows` | yes | The consequences matrix: at least two rows, one per thing a reader asks. Include the effect on the headline result and the effort to undo. |
| `matrix_note` | no | A line above the matrix. |
| `evidence` | yes | Figures or the no-figure form. |
| `unknowns` | yes | What is not known and what would settle it. May be `[]` only when no evidence line is tagged `unknown`. |
| `notes` | no | List of paragraphs for the "Notes and sources" drawer. |

## Option

| Field | Required | Meaning |
|---|---|---|
| `key` | yes | Unique within the question: 1 to 8 letters or digits (`1`, `A`). |
| `name`, `gist`, `full` | yes | Short name, one-line gist, full wording. |
| `hours`, `hours_if_only_documented` | no | Effort in hours, 0 to 1000; draws a bar. Leave out when not estimated. |
| `hours_src` | with hours | Where the hours come from (`PLAN.md:25`). |
| `undo` | yes | An evidence line `{text, tag, src}`: how hard it is to undo. |
| `basis` | yes | Evidence lines (below). At least one. |
| `package_default` | no | `{package, version, value, src}`: the package's own default and where you read it. The version is a real version (not `latest`); the package is not this repo. At most one option. |
| `recommended` | no | `true` or `false`, on at most one option. It must be the option with `package_default`. |
| `recommendation_evidence` | no | `{kind, ref, src, default_fails}`: recommends another option than the default. `kind` is `paper`, `repo_count` or `benchmark`; `default_fails` says how the default fails on this data. Without a package default in the question no option is recommended. |
| `alternative_evidence` | with a default | `{kind, ref, src}` on every option that is not the package default, when the question has one. Without it, show the default alone. |
| `candidate` | no | `true` shows "candidate, not in plan". |

## Evidence line

`{tag, text, src}`. `tag` is one of:

- `measured`: a number in a saved file. `src` required and names that file.
- `stated`: a repo file says it. `src` required.
- `estimate`: arithmetic on repo text. `src` required.
- `judgement`: reasoned here. `src` optional.
- `unknown`: nothing found. `src` optional.
- `na`: no number applies.
- `note`: a user note. `src` required: the chat or plan line.

## Matrix row

`{label, cells}`. `cells` holds one cell per option, in option order. A cell is `{shape, head, sub?, tag, items, go?}`. The cell `tag` may not be stronger than its strongest line (order: measured, stated, estimate, note, judgement, unknown, na). Every option needs at least one line that is not `na`. `shape` is `change`, `none`, `risk` or `unk`. `items` are evidence lines, at least one. `go` is a list of `{text, to}` with `to` one of `consequences`, `evidence`, `answer`.

## Evidence: figures

`{kind: "figures", figures, caveats?, matters?, note?, gloss?, keyline?}`. Each figure gets its own evidence slide in the question's column; the caveats sit on the first. Each figure: `{path, take, alt, caption, inspected, data_src, round?, flag?}`.

- `path` is a saved image (png, jpg, gif, webp, svg) that exists under `--root`. A path outside the root, or under `.mycelium-extra-artifacts/`, is refused. A file under 200 bytes, a raster image without its real header, a raster image under 50 px on a side, or an SVG that does not parse or draws nothing is rejected as a stub. All figures of a deck together stay under 11 MB. The page shows each file's sha256 and size.
- `take` is the finding as a sentence. `alt` describes the image. `caption` says what it shows.
- `inspected` says what you saw when you opened it, in a sentence of at least five words. A figure counts only after it was opened.
- `data_src` names the data file behind the plotted numbers.
- `caveats` is a list of `{lead, text, tag, src, detail?}`.

## Evidence: no figure

`{kind: "none", finding, lead, fallback, fallback_src, searched, columns, rows, src?}`. `fallback` starts with `table fallback:` and gives the reason a table stands in. `columns` names three columns. Each row is `{name, what, raw, shape, verdict, src}`. The slide states `unsupported: no inspected figure` and that a plot needs the user's approval.

## Unknown

`{text, fix, affects, only_user?}`. `fix` names a file, a command or a person (three words or more). `affects` lists option keys. `only_user: true` marks what only the user can settle.

## Checks the builder makes

- A consequence line without a tag, or a sourced line without `src` (a `measured` line must name a file).
- A figure path that does not exist, sits outside the root, is not an image or is a stub; a figure without `inspected` or `data_src`; more than 11 MB of figures.
- A recommended option that is not the package default and has no `recommendation_evidence`; a recommendation with no package default in the question; an alternative to a default without `alternative_evidence`; a recommendation on a `seed` or `no_default` question; more than one recommended option.
- A duplicate question id, decision label or option key; a key or label that would forge an answer line.
- A row with a cell count that differs from the option count; `recorded.key` or `affects` naming no option.
- Malformed input of any kind (a caveat that is not an object, an infinite `hours`, `NaN`): listed as an error, never a traceback.
