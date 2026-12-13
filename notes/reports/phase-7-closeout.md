# Phase close-out report: P7 BatchTIPSY input and output lane

Phase: P7 BatchTIPSY input and output lane
Parent issue: #46
Pull request: #47, `feature/p7-btc-lane` into `main`
Evidence head: `ae91289`, the head that the gates and the CI runs below cover
Report commit: the commit that adds this report. Its CI run is posted on the pull request.
Date: 2026-12-13
Status: queued for approval. Not merged.

## Recommendation

Approve these actions. The agent carries them out in this order, and reads back each result.

1. Squash-merge pull request #47, and delete the branch `feature/p7-btc-lane`.
2. Close parent issue #46 with a closeout comment that cites the merge commit.
3. No next phase is planned in `ROADMAP.md`; the lane is complete and the callers
   consume it as a package dependency.

Settings changes, each with its exact command. Each one runs only after its own approval.

- None.

## 1. Objectives and acceptance

| Criterion | Evidence | Status |
| --- | --- | --- |
| A unit that cannot be priced raises instead of being skipped | `resolve_species`, `resolve_site_index`, `prepare_btc_input`, `validate_btc_output`, and `replace_treated_curves` raise on every unpriceable path; `tests/test_btc_workflow.py` asserts the workflow fails at `prepare_input`, `validate_output`, and `integrate_bundle` | met |
| Merchantable volume is coniferous plus deciduous | `merchantable_volume` sums `MVcon_<age>` and `MVdec_<age>`; `tests/test_btc_output.py` and the workflow test assert a deciduous row's volume is read | met |
| Every published value carries its source | `SpeciesResolution.reason`, `SiteIndexValue.source`, and `SiteIndexFill` record the species rule, the site-index source, and the stand count; `InputReport.as_dict()` is written by the workflow | met |
| The lane is callable as a documented API and as a workflow | `docs/api/btc.rst`, `docs/api/freshforge.rst`, `workflows/btc_lane.yaml`, and the `freshforge.providers` entry point | met |

## 2. Workflow compliance

- Parent issue before the branch: issue #46 was created at 2026-12-13T00:12:38Z,
  and the branch was created after it.
- Branch from `main`: merge-base `1ce7d14`.
- Commit messages that start with task IDs: 5 of 5.
- Gates for each commit: section 3.
- Roadmap and changelog in step: `719bd5c` activated the phase and updated both;
  `aa0da8d` recorded P7.1-P7.6 completion.
- Child issues closed with closeout evidence: none. P7 tasks are the parent
  issue's checklist; see section 5.
- Approval gates: the issue, branch, commits, push, and pull request were carried
  out on the maintainer's instruction to proceed without further approval.

## 3. Gate evidence

`python scripts/dashboard.py` at `ae91289`:

```text
GATE       STATUS   SECONDS
lint       GREEN       0.07
format     GREEN       0.08
types      GREEN       0.48
tests      GREEN      22.02
validator  GREEN       0.28
docs       GREEN       0.74

OVERALL: GREEN. Every gate passed.
```

## 4. CI evidence

| Run ID | Head commit | Conclusion | Notes |
| --- | --- | --- | --- |
| 49045795146 | `aa0da8d` | failure | `ModuleNotFoundError: No module named 'freshforge'`; the provider dependency was missing from `requirements-dev.txt` |
| 49046011079 | `ae91289` | success | the dependency was added and the provider and workflow tests ran |

## 5. Deviations

| Deviation | Cause | Remedy |
| --- | --- | --- |
| No child issues for P7.1-P7.6 | The tasks were tracked in the parent issue's checklist | Recorded here; no code impact |
| The first CI run failed | The provider's dependency was not installed in CI | Added `freshforge==0.1.0a5` to `requirements-dev.txt` in `ae91289` |

## 6. Next phase

No next phase is planned. The lane is complete: callers prepare, run, validate,
and integrate through `fresh_tipsy.btc` or through the workflow document, and the
portal's drivers are thin adapters over the same API.

## 7. Decision

- [ ] Approve as written.
- [ ] Approve with the changes stated here: <changes>.
