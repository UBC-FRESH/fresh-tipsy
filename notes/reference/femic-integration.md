# FEMIC integration (P6.4)

Date: 2026-11-09
Status: fresh-tipsy adapter and contract complete; FEMIC adoption merged to FEMIC `main` as `58dd34b` (pull request UBC-FRESH/femic#614)
Scope: optional dependency, thin adapter, provenance pass-through, and skip-safe test
Related: [`../../src/fresh_tipsy/integrations/femic.py`](../../src/fresh_tipsy/integrations/femic.py), [`../adr/0004-femic-package-boundary.md`](../adr/0004-femic-package-boundary.md), [`api.md`](api.md), [`release-assets.md`](release-assets.md)

## Optional dependency for FEMIC

Add `fresh-tipsy` as an optional dependency, not a vendored copy:

```toml
[project.optional-dependencies]
fresh-tipsy = ["fresh-tipsy>=0.1"]
```

FEMIC keeps its existing path when the extra is absent. A release should pin the
same data-manifest version and record the package version in output metadata.

## Thin adapter

FEMIC can call the adapter from `fresh_tipsy.integrations`:

```python
from pathlib import Path

from fresh_tipsy.integrations import query_growth, recover_products, run_economics

result = query_growth(
    Path("/data/fresh-tipsy/manifest.json"),
    Path("/opt/tipsy"),
    {"species_code": "PLI", "site_index": 20, "age": 80, "pnc": "N"},
)
payload = result.as_dict()
```

The payload contains:

```text
status
result
provenance
evidence
warnings
error
fresh_tipsy_version
data_manifest_sha256
```

`recover_products` forces `.taf`, and `run_economics` accepts the shared
scenario mapping. `asset_provenance` returns one catalog asset with its source
path and checksum.

FEMIC should store `fresh_tipsy_version`, `data_manifest_sha256`, and
`provenance` with its output. It should not copy the source table or relabel
model output as a measured field grade.

## Skip-safe test

In FEMIC:

```python
import pytest

fresh_tipsy = pytest.importorskip("fresh_tipsy")
from fresh_tipsy.integrations import query_growth
```

Use a tiny synthetic manifest fixture for the call. When the optional package or
data is absent, the test skips; a skip is not a pass. The fresh-tipsy adapter
tests cover success, product/economics wrappers, provenance, and structured
errors.

## Back-link documentation

The FEMIC change should add:

- the optional `fresh-tipsy` dependency and version floor;
- a short adapter description linking to this note;
- the provenance/version/hash fields in output docs;
- a changelog entry for the optional integration.

That change is not applied here because it is an external repository change
requiring separate approval. The current FEMIC worktree has unrelated changes
and must not be overwritten.

## Boundaries

- No `fresh-tipsy` module is copied into FEMIC.
- No raw TIPSY table is committed or bundled.
- FAN$IER remains unparsed and unvalidated.
- The adapter does not claim full FEMIC parity or a measured grade.
- The adapter is optional; a missing package is a clean skip, not an error.

## Adoption (Phase 8)

FEMIC adopted the optional dependency and a thin adapter, merged to FEMIC `main`
as `58dd34b`:

- `pyproject.toml` carries the `fresh-tipsy` extra (`fresh-tipsy>=0.1.0`).
- `src/femic/fresh_tipsy.py` exposes `available`, `query_growth`,
  `recover_products`, `run_economics`, and `asset_provenance`. It passes the
  adapter payload through unchanged and returns a structured `unavailable`
  payload with `error.code == "fresh_tipsy_unavailable"` when the extra is
  absent, so no FEMIC stage changes without it.
- `tests/test_fresh_tipsy_adapter.py` covers the unavailable contract and the
  provenance fields of a real call.
- `docs/reference/contracts/fresh-tipsy-adapter.rst` records the contract, with
  its contracts-index entry, the `llms.txt` link, and an import-safe section in
  `docs/guides/fresh-tipsy-integration.rst`.

### Merge record

- Parent issue: UBC-FRESH/femic#613 (phase 144, `feature/p144-fresh-tipsy-adapter`).
- Pull request: UBC-FRESH/femic#614, merged 2026-12-13 as `58dd34b`.
- Checks at the merge head: docs-pages `build`, `package-release-checks`,
  `ground-classifier-guard`, and `guard` all passed.
- The phase was rebuilt on current FEMIC `main` (`096996a`, which already carried
  the optional extra and the guide from pull request #611). The first local
  `feature/fresh-tipsy-adapter` branch had been cut from a stale local main and
  carried unrelated unpublished commits, so it was not used as the pull-request
  source and was never merged.
- The contract held both ways at the merge: with the extra installed the adapter
  returns the payload with `fresh_tipsy_version` and `data_manifest_sha256`; with
  `fresh_tipsy` blocked at import, all four calls return `status ==
  "unavailable"` with `error.code == "fresh_tipsy_unavailable"`.

