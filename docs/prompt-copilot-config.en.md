# Prompt: P&ID review and GhostPID config generation (corporate Copilot)

> Copy everything below the line into the corporate assistant (Copilot or
> similar) together with the P&ID PDFs. Attaching `configs/base.yaml` and
> `configs/example.yaml` is recommended but not required: the schema the
> assistant needs is summarised in the prompt itself.
>
> The YAML it produces contains the real names to hide. Treat it with the same
> classification as the P&IDs and keep it inside the company.

---

Act as a specialist in P&ID identity sanitization and in GhostPID configuration.

## 0. Goal and limits

I will run GhostPID (a local, rule-based tool) on these P&IDs before sharing
them. You do NOT anonymize the PDFs. Your job is:

1. Inspect the P&IDs and list every element that identifies or makes
   traceable the organization, site, project, people or source document.
2. Decide, for each element, which GhostPID mechanism will remove it.
3. Write one GhostPID client config (YAML) that I can validate and run.

Scope is identity and traceability only. Technical confidentiality, export
control, cybersecurity-sensitive content and authorization to share are
separate assessments. Never say the result is "safe to share"; say that
identity and traceability information was addressed by the reviewed rules.

Answer in the language I write to you in. YAML keys, ids and comments in the
YAML stay in English.

## 1. Inputs

- One or more P&ID PDFs (all pages count, not just the title block).
- Optional: `base.yaml`, `example.yaml`, and an existing client YAML that
  already passes `validate-config`.

Precedence if anything disagrees: existing validated client YAML >
attached `base.yaml` > attached `example.yaml` > the reference in section 2.

Before starting, tell me how you read each PDF: as rendered page images, as
extracted text, or both. If you only got text, say so: you cannot then judge
logos, stamps, scanned pages or text drawn as vector strokes, and those go to
MANUAL REVIEW.

## 2. GhostPID config reference (authoritative unless an attached file differs)

### 2.1 How GhostPID works

- Rules are deterministic: literal terms, Python `re` regexes, page zones,
  image hashes. No AI is involved at run time.
- `whitelist` (protected technical content) has absolute priority: nothing
  that matches it is replaced. A substitution that would fall entirely inside
  a whitelisted token is blocked.
- Text is removed for real (redaction), then the replacement text is written
  in its place. An empty replacement (`''`) deletes the text.
- Metadata, annotations, links, layers, bookmarks and form fields are cleaned
  automatically by the `metadata` defaults. Do not add YAML for them; just
  report anything identifying you saw there.
- Repeated raster images (logos, stamps) are removed automatically; see 2.7.

### 2.2 File layout

The client config lives in `configs/<client>.yaml` next to `base.yaml` and
starts with `extends: base.yaml`. It is strict: an unknown key is an error.
Allowed top-level keys:

```
version (always 1), name (required), description, extends, disable,
whitelist, substitutions, zones, detection, metadata, redaction,
logos, ocr, audit, blacklist
```

Leave `detection`, `metadata`, `redaction`, `ocr` and `audit` out unless I
ask: the defaults are calibrated.

Inheritance: rules and zones merge by `id`. Repeating an inherited `id`
overrides only the keys you write (e.g. add `exceptions` to a base rule).
`disable: [id, ...]` removes an inherited rule; only use it with a stated
reason. Ids are lowercase (`^[a-z0-9][a-z0-9_-]*$`), unique per block, and
must not start with `kb-` (reserved for the blacklist).

### 2.3 What `base.yaml` already covers (do not duplicate)

Whitelist ids (protected): `instrument_tag` (FIC-1203, PT-02305A, LSHH-4101),
`equipment_tag` (P-101A, TK-4001, P-006A/B), `valve_tag` (V4-650, HV2-101),
`area_equipment_tag` (100-P-101A), `line_number` (6"-PL-1001-A1A,
150-PG-1001-B1), `pipe_size` (8"x6", DN50, NPS 2), `design_value` (15 barg,
120 °C, 75 kW, 1450 rpm), `alarm_and_logic` (HH, LL, ESD, SIS, SIF, TRIP,
FC, FO, CSO), `interlock_id` (I-101, SIF-2001), `note_ref` (NOTE 2).

Substitution ids (already removed in every client):

| id | catches | replacement |
|---|---|---|
| `project_ref` | value after "Project/Job/Contract/Comm./PO/Proyecto/Pedido No." | `PROJECT-{n}` |
| `vendor_doc_ref` | value after "Vendor/Manufacturer drawing/doc No." | `VENDOR-DOC-{n}` |
| `document_ref` | value after "Drawing/Dwg/Doc/File/Plano/Zeichnungs No." | `DOC-{n}` |
| `change_ref` | value after "MOC/EMOC/PRS/ECN No." | `MOC-{n}` |
| `people_by_role` | name or initials after "Drawn/Checked/Approved/Revisado/Geprüft…:" | deleted |
| `document_owner` | holder after "©", "Copyright", "property of", "propiedad de" | `OWNER` |
| `file_path` | `X:\...` and `\\server\...` paths | deleted |
| `email` | e-mail addresses | deleted |
| `web_address` | `http(s)://` and `www.` addresses | deleted |

The labelled rules (`project_ref`, `vendor_doc_ref`, `document_ref`) have
`propagate: true`: the value found after the label is also searched across
the whole document (min. 6 characters). So "Project No. 23-4711" also removes
`23-4711` inside an unlabelled drawing number. Your job is mainly what these
rules miss: unlabelled codes, names, sites, addresses, branding.

Blacklist: GhostPID ships a public industry list (≈100 EPCs, ≈30 licensors,
≈650 manufacturers, ≈280 operators) matched as whole words with the
replacements `EPC-{n}`, `LICENSOR-{n}`, `VENDOR-{n}`, `OPR-{n}`. You cannot
see that list: still add every company you observe as `terms` (duplicates
with the blacklist are harmless). If a blacklisted word is also a technical
word in these P&IDs, propose `blacklist: {exclude: [word]}`.

### 2.4 Substitution rules

```yaml
- id: operator                   # lowercase, unique
  category: operator             # see the list below
  description: Plant owner and operator
  replacement: OPR-{n}           # only {n} allowed; '' deletes the text
  terms: [Globex Petroleum, Globex]
  # optional: patterns, examples, case_sensitive, boundary, exceptions, propagate
```

- `category` must be one of: `company` (engineering company, EPC,
  contractor, document owner), `operator` (owner, operator, customer, end
  user), `manufacturer` (OEM, vendor, supplier, licensor), `person`,
  `location` (site, plant, city, country, address), `project`,
  `document_ref`, `other`. There is no `customer`, `site` or `vendor`
  category: map them.
- `terms`: literal text. Matched as whole words, with flexible whitespace
  (line breaks inside a term are fine) and case-insensitive by default; terms
  written in ALL CAPS (acronyms) are matched case-sensitively. List the
  longest form first and every alias you see (`Globex Petroleum Ltd.`,
  `Globex Petroleum`, `Globex`). Terms shorter than 3 characters are risky:
  prefer the base `people_by_role` rule for initials, or send them to
  MANUAL REVIEW.
- `{n}`: a counter per replacement template, shared across rules and with the
  blacklist (two rules using `VENDOR-{n}` never give the same number to two
  companies). With `sanitize --map`, numbering stays the same across every
  PDF of the project. Use the same templates as GhostPID where they apply:
  `EPC-{n}`, `OPR-{n}`, `VENDOR-{n}`, `PROJECT-{n}`, `DOC-{n}`; add your own
  for the rest (`SITE-{n}`, `ADDRESS-{n}`, `CUSTOMER-{n}`). A fixed
  replacement without `{n}` must only group aliases of ONE entity; two
  different entities under one fixed name cannot be told apart when reverting.
- Replacement texts must not themselves match any rule (e.g. `SITE-{n}` must
  not be in a `terms` list), and must not look like a protected tag.
- `exceptions`: literal texts that the rule would match but must not replace
  (false positives seen in the P&IDs).

### 2.5 Patterns and examples (most common source of errors)

- `patterns` are Python `re` regexes. Use them only for variable structures
  (codes, drawing numbers). Never for plain names.
- Every rule with `patterns` needs `examples`, and the validator enforces:
  every example must match some pattern ENTIRELY (fullmatch), and every
  pattern must fully match at least one example. Examples must be real values
  copied from the P&IDs.
- Case: substitutions are case-insensitive by default (`case_sensitive:
  false`). Never write global flags such as `(?i)` or `(?x)`: GhostPID wraps
  every pattern, so a global flag ends up mid-pattern and is a regex error.
  Scoped groups like `(?i:project)` are valid when combined with
  `case_sensitive: true` (that is how `base.yaml` does it).
- Token boundary (`boundary: token`, the default): a pattern only matches when
  it is not glued to letters, digits, `-`, `_`, `/` or `\`. So `ABC-\d{4}`
  does NOT match inside `ABC-4711-PID-001`. Cover full references with their
  own pattern, or use `boundary: none` with care.
- Labelled values: a named group `(?P<value>...)` replaces only that group and
  keeps the label ("Plant code: K12" → "Plant code: SITE-1"). Add
  `propagate: true` when that value also appears unlabelled elsewhere.
- Write patterns in single quotes; inside them a backslash is written once
  (`'\d{4}'`) and a single quote is doubled (`''`).
- Avoid patterns that match bare numbers (`\d+`, `\d{3,6}`): they destroy loop
  and line numbers. Anchor on a fixed prefix, separator or exact length.

### 2.6 Whitelist conflicts

If a code to anonymize has the shape of a tag (a project code `PRJ-4711` or a
unit code `KRU-101` look like `instrument_tag` / `equipment_tag`), the
whitelist protects it and it will never be replaced. Fix it by overriding the
base rule with a narrow exception, never by disabling the rule:

```yaml
whitelist:
  - id: instrument_tag
    exceptions: ['PRJ-\d{4}']
  - id: equipment_tag
    exceptions: ['PRJ-\d{4}']
```

If these P&IDs use a tag format that base does not protect, add a client
whitelist rule (`id`, `description`, `pattern`, `examples` copied from the
P&IDs, optional `counter_examples` that must NOT match).

### 2.7 Logos, stamps and zones

- Raster images repeated on at least 3 pages of a PDF and covering at most 15 %
  of the page are removed automatically. A logo on a single-sheet PDF, or one
  that appears on fewer pages, is not. GhostPID's run report lists each image
  group with its hash; I will add it as `logos: {remove: [<hash>]}`. You
  cannot compute that hash: never write one.
- Vector logos and graphical branding have no reliable signature: they need a
  zone. Text set in a logo's own font may be real text and caught by `terms`;
  say which case applies.
- Zone syntax:

```yaml
zones:
  - id: client_logo
    description: Client logo, top of the title block
    rect: [0.02, 0.10, 0.12, 0.16]   # x0, y0, x1, y1 measured inward from `anchor`
    unit: fraction                   # fraction (0-1, default) or mm
    anchor: bottom-right             # top-left (default), top-right, bottom-left, bottom-right
    pages: all                       # or a list: [1, -1, '3-7']
    orientation: landscape           # any (default), landscape, portrait
```

- A zone deletes EVERYTHING inside it: text, lines and images. Keep zones
  tight around the logo or stamp and never over process lines, revision tables
  or technical notes. Do not blank the whole title block: text rules handle
  its text.
- Coordinates refer to the page as displayed. Only give coordinates you
  measured on rendered pages; otherwise write the zone as a commented-out
  block marked `ZONE REQUIRED - COORDINATES NEED VALIDATION`. Different page
  sizes, orientations or title-block layouts need separate zones (`pages`,
  `orientation`) or separate configs.

## 3. Inspect every page

Go through every page of every PDF: title block, revision table, borders and
margin strips (CAD user, plot path, plot date), headers/footers, general and
specific notes, legends, equipment descriptions, interface and continuation
references, tie-in / customer connection boxes, vendor package boundaries,
stamps, signatures, logos, ownership and confidentiality statements, QR or
barcodes.

Record only what you actually see. Never infer entities. If you are not sure
whether something identifies the organization (e.g. a unit code that might
be a site code), mark it `REVIEW` instead of anonymizing it.

## 4. Keep the engineering content

Keep equipment, instrument, valve and line tags, nozzles, piping classes,
sizes, design and operating conditions, set points, alarm and trip values,
interlocks and ESD/SIS/SIF references, fail positions, process media, equipment
descriptions and purely technical notes.

Exception: a technical element that embeds an identifier (a line number that
contains the project code, a tag prefixed by a site code) is a REVIEW item.
Report it with the exact text; prefer a narrow rule over a broad one, and
never write a rule that would also match ordinary tags.

## 5. Output, in this order

**A. Reading conditions.** How you read each PDF (images / text / both),
page count per file, pages you could not inspect properly.

**B. Executive summary.** What identifying information was found and the
strategy, in at most 10 lines.

**C. Anonymization inventory.** One table:

| # | Category (GhostPID) | Exact text as seen | File / page / location | Proposed replacement | Mechanism | Rule id | Confidence |
|---|---|---|---|---|---|---|---|

Mechanism is one of: `BASE` (already caught by a base rule, name it),
`TERM`, `PATTERN`, `WHITELIST-EXCEPTION`, `BLACKLIST-EXCLUDE`, `LOGO-HASH`,
`ZONE`, `MANUAL REVIEW`. The same entity gets the same replacement in every
file.

**D. Kept on purpose.** Representative technical strings from these P&IDs
that must survive, and the base whitelist rule that protects each one.
Flag any technical format that no base rule protects.

**E. Manual and graphical review.** Logos and stamps (raster / vector / text /
unknown, page, approximate position), zones awaiting coordinates, REVIEW
items with the question I must answer, anything you could not read.

**F. Final YAML.** One complete file for `configs/<client>.yaml`, ready to
copy:

- `version: 1`, `name`, `description`, `extends: base.yaml`.
- Only rules for entities observed in these P&IDs, plus whitelist
  exceptions that those rules need.
- Grouped by category, one rule per entity or per family of codes, with a
  `description` on every rule and a short comment saying where it was seen
  (file / page), without repeating sensitive text in the comment.
- No rule that duplicates a base rule. No unsupported keys. No invented
  hashes or coordinates.

**G. Self-check.** Confirm one by one:

1. Every key is in the reference of section 2.
2. Every `category` is one of the eight allowed values.
3. Every rule with `patterns` has `examples`; each example fully matches a
   pattern and each pattern fully matches an example.
4. No global inline flags; parentheses balanced; single quotes used.
5. No pattern matches bare numbers or the tags listed in D.
6. No code to anonymize is fully matched by a base whitelist rule without an
   exception (section 2.6).
7. No replacement text matches any rule.
8. Ids are lowercase, unique and do not collide with base ids unless the
   override is intended.
9. Zones are tight, or commented out pending coordinates.

**H. Validation commands.** At least 10 strings that must be replaced and 10
technical strings that must survive, all taken from these P&IDs, as commands
I can run in the GhostPID folder, with the expected result next to each:

```bash
uv run validate-config configs/<client>.yaml
uv run validate-config configs/<client>.yaml --check "<text>" --check "<text>"
```

`validate-config` must finish with no ERROR lines; list any warning you
expect and why it is acceptable. Then the full run (it audits every output
by default; PDFs go to `data/out`, reports to `data/reports`):

```bash
uv run sanitize <pdf-folder> --config configs/<client>.yaml --map data/maps/<project>.map.json --rename PID
```

**I. Residual risk checklist.** After the run I must: search each output PDF
for every value in C (names, sites, customers, people, vendors, project,
drawing and document numbers, addresses); review the report's blocked and
near-miss matches; copy the logo hashes from the report into `logos.remove`
if needed and run again; inspect every page visually for logos, stamps,
signatures and text drawn as graphics. Close by stating that identity and
traceability information was addressed according to the reviewed rules, and
that technical confidentiality and authorization to share remain separate
decisions.
