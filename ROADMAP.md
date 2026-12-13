# fresh-tipsy Roadmap

This roadmap is the plan of record and the issue tracker map for `fresh-tipsy`.
Keep it in step with the GitHub issues, `CHANGE_LOG.md`, and `notes/`.
`scripts/check_workflow.py` parses the phase headers, status lines, and
checkboxes below, so keep their format.

Every phase starts as `planned` with `Parent issue: TBD`. Activate a phase only
after its parent issue exists and the maintainer approves it.

## Issue Tracker Map

| Phase | Parent issue | Branch | Status |
| --- | --- | --- | --- |
| P0 Bootstrap and attribution | #1 | `feature/p0-bootstrap` | complete |
| P1 Source inventory and provenance | #3 | `feature/p1-source-inventory` | complete |
| P2 Table extraction and catalog | #10 | `feature/p2-table-extraction` | complete |
| P3 Growth query engine | #18 | `feature/p3-growth-engine` | complete |
| P4 Product recovery and economics | #25 | `feature/p4-product-economics` | complete |
| P5 CLI, API, web, and agent | #32 | `feature/p5-interfaces` | complete |
| P6 Validation, packaging, and femic integration | #39 | `feature/p6-release-integration` | complete |
| P7 BatchTIPSY input and output lane | #46 | `feature/p7-btc-lane` | complete |
| P8 Docs hosting and FEMIC adoption | #48 | `feature/p8-docs-and-femic` | complete |
| P9 FAN$IER tables and economics validation | #49 | `feature/p9-fansier-tables` | planned |

## Lifecycle Map

| Stage | Phases | Exit criteria |
| --- | --- | --- |
| Bootstrap and scope | P0, P1 | Attribution, source inventory, and provenance contract recorded |
| Build | P2, P3, P4 | Tables, growth queries, and product/economics layers pass their gates |
| Interfaces | P5 | Typed API, Typer CLI, FRESH-style web UI, and LLM tools pass tests |
| Verify and release | P6 | Golden checks, package build, release assets, and `femic` integration evidence |

## Conventions

- A phase is `P<n>`. A task is `P<n>.<m>`. A subtask is a checklist item inside
  the task's issue body. Three levels at most.
- Status values are `planned`, `active`, `pr-open`, `complete`, and `deferred`.
- A phase becomes `complete` only after its pull request merges to `main` and its
  parent issue closes.
- Every published artifact carries source, version, path, SHA256, and citation.
- `fresh-tipsy` is a reimplementation and interoperability layer. It does not
  claim authorship of TIPSY, FAN$IER, TASS, or BC government data.

## Phase 0: Bootstrap and attribution

Parent issue: #1
Branch: `feature/p0-bootstrap`
Status: complete

Goal: make the repository's public purpose, attribution, and agent contract
unambiguous before code lands.

- [x] P0.1 Adapt `README.md`, `AGENTS.md`, `CITATION.cff`, and `LICENSE`
- [x] P0.2 Add the source-attribution and no-authorship rules to the docs
- [x] P0.3 Confirm the workflow validator, tests, and docs build pass
- [x] P0.4 Create the GitHub repository and Phase 0 parent issue

Acceptance criteria:

- A reader can tell what `fresh-tipsy` is, what it is not, and which BC sources
  it depends on.
- The seed's validator and docs gates are green.
- Attribution language appears in `README.md`, `AGENTS.md`, and `CITATION.cff`.

## Phase 1: Source inventory and provenance

Parent issue: #3
Branch: `feature/p1-source-inventory`
Status: complete

Goal: locate every source table and output schema, then freeze the provenance
contract before extraction begins.

- [x] P1.1 Inventory TIPSY and FAN$IER installs, databases, reports, and samples (#4)
- [x] P1.2 Decode `.tab` and `.taf` grammar, filename fields, and header metadata (#5)
- [x] P1.3 Map `OutputColumns.txt`, report templates, and output columns to tables (#6)
- [x] P1.4 Write the data-provenance contract and source-citation manifest (#7)
- [x] P1.5 Capture tiny fixtures and a golden output inventory (#8)

Acceptance criteria:

- Every source file has a stable identifier, source version, path, and SHA256.
- The `.tab` and `.taf` parsers have a documented grammar and field-count rule.
- Product, lumber, residue, log-grade, and economics columns are classified.
- No raw government table is committed; only fixtures and manifests are tracked.

## Phase 2: Table extraction and catalog

Parent issue: #10
Branch: `feature/p2-table-extraction`
Status: complete

Goal: convert every TIPSY database table to a normalized, validated public
asset and make it discoverable.

- [x] P2.1 Implement the `.tab` parser and metadata inference (#11)
- [x] P2.2 Implement the `.taf` parser and fixed-width/tab-delimited handling (#12)
- [x] P2.3 Implement the table catalog and search index (#13)
- [x] P2.4 Write normalized Parquet/CSV plus a checksum manifest (#14)
- [x] P2.5 Add `fresh-tipsy db extract`, `validate`, and `catalog` CLI commands (#15)
- [x] P2.6 Add parser, schema, and catalog tests (#16)

Acceptance criteria:

- Every table round-trips through raw, normalized, and manifest forms.
- Field counts, age monotonicity, site-index ranges, and duplicate keys are
  validated.
- The catalog exposes species, site index, PNC, stock height, source version,
  row count, and columns.
- A user can browse and download tables without reading TIPSY documentation.

## Phase 3: Growth query engine

Parent issue: #18
Branch: `feature/p3-growth-engine`
Status: complete

Goal: query the extracted TASS/TIPSY yield surfaces with a stable Python API.

- [x] P3.1 Implement species/site-index/PNC/stock-height table selection (#19)
- [x] P3.2 Implement age interpolation and scenario extraction (#20)
- [x] P3.3 Expose volume, height, DBH, density, biomass, and carbon queries (#21)
- [x] P3.4 Compare queries against TIPSY outputs and FEMIC TSR curves (#22)
- [x] P3.5 Add property and regression tests for monotonicity and interpolation (#23)

Acceptance criteria:

- A query returns a typed, documented result with provenance.
- Query behavior matches golden TIPSY/FEMIC outputs within a stated tolerance.
- Unsupported species/site combinations fail explicitly, not by extrapolation.
- The engine never claims to reimplement TASS physics.

## Phase 4: Product recovery and economics

Parent issue: #25
Branch: `feature/p4-product-economics`
Status: complete

Goal: expose TIPSY product columns, residue categories, and FAN$IER-style
economics through a documented reimplementation.

- [x] P4.1 Map TIPSY lumber, residue, log-grade, and industrial-log columns (#26)
- [x] P4.2 Capture or extract golden product outputs from TIPSY/FAN$IER (#27)
- [x] P4.3 Implement product recovery with mass-balance checks (#28)
- [x] P4.4 Implement FAN$IER-style prices, costs, NPV, and sensitivity (#29)
- [x] P4.5 Add product/economics regression and boundary tests (#30)

Acceptance criteria:

- Lumber grades and dimensions sum to the reported lumber total.
- Residue categories reconcile with the source total where the source provides
  one.
- Product and economics outputs carry `source`, `model`, `evidence`, and
  `validation` labels.
- Grade output is labelled as model output, never as a measured BC log grade.

## Phase 5: CLI, API, web, and agent

Parent issue: #32
Branch: `feature/p5-interfaces`
Status: complete

Goal: make the package usable by people and agents through a typed API, CLI,
FRESH-style web UI, and bounded assistant tools.

- [x] P5.1 Build the Typer CLI and command contracts
- [x] P5.2 Build the FastAPI service and typed response models
- [x] P5.3 Build the FRESH-style table, curve, product, and economics UI
- [x] P5.4 Add LLM tools for catalog search, curve query, provenance, and economics
- [x] P5.5 Add API, CLI, UI, and assistant tests

Acceptance criteria:

- Every web/assistant answer exposes its source table and query inputs.
- The assistant cannot invent a table or omit provenance.
- CLI and API share the same typed service layer.
- The UI works without an LLM; the assistant is additive.

## Phase 6: Validation, packaging, and femic integration

Parent issue: #39
Branch: `feature/p6-release-integration`
Status: complete

Goal: prove the package, publish it, and make it a usable dependency for FEMIC.

- [x] P6.1 Run golden regression against TIPSY/FEMIC outputs
- [x] P6.2 Build and test the Python package and data manifest
- [x] P6.3 Publish release assets and a stable data manifest
- [x] P6.4 Add the FEMIC dependency and back-link documentation
- [x] P6.5 Write release notes, known gaps, and citation instructions

Acceptance criteria:

- A clean environment installs the package and downloads/uses the data assets.
- FEMIC can import `fresh_tipsy` and call a documented growth/product query.
- Golden checks and mass balances pass; known gaps are explicit.
- Release notes cite TIPSY, FAN$IER, and all source tables.

## Phase 7: BatchTIPSY input and output lane

Parent issue: #46
Branch: `feature/p7-btc-lane`
Status: complete

Goal: own the rules that make a BatchTIPSY run usable, so no caller re-derives
them and no unit is silently skipped.

- [x] P7.1 Resolve species codes against the input template
- [x] P7.2 Resolve site indices with a named source
- [x] P7.3 Prepare and validate input tables
- [x] P7.4 Validate output tables and extract treated curves
- [x] P7.5 Integrate treated curves with strict failure
- [x] P7.6 Publish the lane as a FreshForge provider and workflow documents

Acceptance criteria:

- A unit that cannot be priced raises instead of being skipped.
- Merchantable volume is coniferous plus deciduous.
- Every published value carries its source.
- The lane is callable as a documented API and as a workflow.

## Phase 8: Docs hosting and FEMIC adoption

Parent issue: #48
Branch: `feature/p8-docs-and-femic`
Status: complete

Goal: close the two gaps that block what the project already promises -
documentation published from the repository, and the FEMIC dependency adoption
the adapter has been waiting on.

- [x] P8.1 Rewrite the roadmap's next-steps notes and open the phase
- [x] P8.2 Make the docs publishable and record the settings change that is needed
- [x] P8.3 Adopt the fresh-tipsy dependency in FEMIC
- [x] P8.4 Record the adoption in the fresh-tipsy notes and close the gap

Acceptance criteria:

- The docs workflow builds every API page and deploys when the repository plan
  allows Pages; the exact settings change is recorded in the notes.
- FEMIC can import the adapter and call a documented query with provenance, and
  keeps its existing path when the extra is absent.
- The known-gaps entries for docs hosting and the FEMIC repository change carry
  evidence instead of a pending note.

## Phase 9: FAN$IER tables and economics validation

Parent issue: #49
Branch: `feature/p9-fansier-tables`
Status: planned

Goal: parse the FAN$IER default tables and validate the economics engine against
FAN$IER output, so economics stops being hand-checked.

- [ ] P9.1 Parse the FAN$IER default price, cost, product-suite, and NPV tables
- [ ] P9.2 Validate the economics engine against FAN$IER output
- [ ] P9.3 Document the defaults with their provenance and citation

Acceptance criteria:

- Default tables are parsed with source provenance and checksums.
- The economics engine reproduces FAN$IER output within a stated tolerance.
- No default is embedded without a citation; unavailable values stay unavailable.

## Detailed Next Steps Notes

1. Read `notes/plan/0001-program-plan.md` before opening any code task.
2. Read `notes/reference/tipsy-inventory.md` before touching table formats.
3. Phase 8 is active on `feature/p8-docs-and-femic`; its tasks are the child
   issues of #48.
4. Phase 9 is planned; activate it by creating `feature/p9-fansier-tables` and
   setting its status here and in the tracker map.
5. `notes/reference/known-gaps.md` is the source of the remaining gap list;
   close an entry only with evidence.

1. Create the GitHub repository and the Phase 0 parent issue. This needs
   maintainer approval.
2. Activate Phase 0 by setting its parent issue number and its status to
   `active`, here and in the tracker map.
3. Read `notes/plan/0001-program-plan.md` before opening any code task.
4. Read `notes/reference/tipsy-inventory.md` before touching table formats.
5. Do not implement Phase 3 or Phase 4 until Phase 1's provenance contract and
   Phase 2's parser tests are green.
