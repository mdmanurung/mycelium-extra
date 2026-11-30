# Questions file schema

`scripts/build_deck.py` reads one JSON object. It fails with every problem listed, each as a path such as `questions[0].options[1].basis[2].src`. Text fields are plain text; write `` `code` `` for code or a path and it renders as code. HTML is escaped.

## Deck

| Field | Required | Meaning |
|---|---|---|
| `slug` | yes | Lowercase letters, digits, `-`. The page is `.mycelium-extra-artifacts/grill-<slug>.html`. |
| `title` | no | Two to four words; the page title. Default `Grill Deck`. |
| `lead` | no | One sentence on the title slide. |
| `questions` | yes | One or more question objects. Each becomes a column. |

## Question

| Field | Required | Meaning |
|---|---|---|
| `id` | yes | Unique, `[a-z][a-z0-9-]*`. Used in slide links. |
| `ud` | yes | Unique decision label, such as `UD-25` or `Q1`. No `:`. The copied line is `<ud>: option <key>`. |
| `short` | yes | Three or four words for the summary table. |
| `question` | yes | The question, as a sentence. |
| `why` | yes | List of one or two sentences on why it is open. |
| `gloss` | no | Terms a reader may not know. |
| `trade` | yes | `{text, tag, src}`: the trade-off in one sentence, evidence-tagged. |
| `keyline` | no | One line under the options. |
| `details` | no | List of paragraphs for the "Wording and basis" drawer. |
| `kind` | no | `choice` (default), `seed` or `no_default`. The last two forbid a recommendation and a package default. |
| `recorded` | no | `{key, date, src}`: the answer already in the plan. Absent for an open row. |
| `options` | yes | Two or more options. |
| `rows` | yes | The consequences matrix: one row per thing a reader asks. |
| `matrix_note` | no | A line above the matrix. |
| `evidence` | yes | Figures or the no-figure form. |
| `unknowns` | yes | What is not known and what would settle it. May be `[]`. |
| `notes` | no | List of paragraphs for the "Notes and sources" drawer. |

## Option

| Field | Required | Meaning |
|---|---|---|
| `key` | yes | Unique within the question (`1`, `A`). |
| `name`, `gist`, `full` | yes | Short name, one-line gist, full wording. |
| `hours`, `hours_if_only_documented` | no | Effort in hours; draws a bar. Leave out when not estimated. |
| `undo` | yes | `{text, tag}`: how hard it is to undo. |
| `basis` | yes | Evidence lines (below). At least one. |
| `package_default` | no | `{package, version, value}`. Marks the option as the package default. |
| `recommended` | no | At most one option. Needs `package_default`, or `recommendation_evidence`. |
| `recommendation_evidence` | no | Names the paper, repo count or measured benchmark that supports a recommendation that is not a package default. |
| `candidate` | no | `true` shows "candidate, not in plan". |

## Evidence line

`{tag, text, src}`. `tag` is one of:

- `measured`: a number in a saved file. `src` required.
- `stated`: a repo file says it. `src` required.
- `estimate`: arithmetic on repo text. `src` required.
- `judgement`: reasoned here. `src` optional.
- `unknown`: nothing found. `src` optional.
- `na`: no number applies.
- `note`: a user note.

## Matrix row

`{label, cells}`. `cells` holds one cell per option, in option order. A cell is `{shape, head, sub?, tag, items, go?}`. `shape` is `change`, `none`, `risk` or `unk`. `items` are evidence lines, at least one. `go` is a list of `{text, to}` with `to` one of `consequences`, `evidence`, `answer`.

## Evidence: figures

`{kind: "figures", figures, caveats?, matters?, note?, gloss?, keyline?}`. The first figure fills the slide and the rest sit under "Other figures". Each figure: `{path, take, alt, caption, inspected, round?, flag?}`.

- `path` is a saved image (png, jpg, gif, webp, svg) that exists, relative to `--root`. A file under 200 bytes, or a PNG without the PNG header, is rejected as a stub.
- `take` is the finding as a sentence. `alt` describes the image. `caption` says what it shows.
- `inspected` says what you saw when you opened it. It is required: a figure counts only after it was opened.
- `caveats` is a list of `{lead, text, tag, src, detail?}`.

## Evidence: no figure

`{kind: "none", finding, lead, fallback, fallback_src, searched, columns, rows, src?}`. `fallback` is the reason a table stands in (`table fallback: <reason>`). `columns` names three columns. Each row is `{name, what, raw, shape, verdict}`. The slide states `unsupported: no inspected figure` and that a plot needs the user's approval.

## Unknown

`{text, fix, affects, only_user?}`. `affects` lists option keys. `only_user: true` marks what only the user can settle.

## Checks the builder makes

- A consequence line without a tag, or a `measured`, `stated` or `estimate` line without `src`.
- A figure path that does not exist, is not an image or is a stub; a figure without `inspected`.
- A recommended option with no `package_default` and no `recommendation_evidence`; a recommendation on a `seed` or `no_default` question; more than one recommended option.
- A duplicate question id, decision label or option key.
- A row with a cell count that differs from the option count; `recorded.key` or `affects` naming no option.
