"""End-to-end tests for the shipped BatchTIPSY workflow document."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from freshforge.execution import run_workflow
from freshforge.loading import load_workflow
from freshforge.providers import ProviderRegistry
from freshforge.records import DiagnosticSeverity, RunStatus, WorkflowRunResult

from fresh_tipsy.btc import SiteIndexCandidate
from fresh_tipsy.integrations.freshforge import FreshTipsyFreshForgeProvider

WORKFLOW = Path(__file__).resolve().parents[1] / "workflows" / "btc_lane.yaml"

_SPECIES_TABLE = "\n".join(
    [
        "'Code\tName\tLatin\tCategory\tCommon\tDecid\tNC\tC-HT\tC-VOL\tI-HT\tI-VOL",
        "B\tFir (Balsam)\tAbies\tnative conifers\t\t\t\tBA\tHWC\tBL\tSW",
    ]
)
_RAW_INPUT = (
    "feature_id,bec_zone,planted_species1,planted_density1,genetic_worth1,bl_si\n"
    "21003,ESSF,B,1200,,0\n"
)
_AU_TABLE = "au_id,source_managed_local_au_id,treated_curve_id\n1201003,21003,1221003\n"
_BUNDLE_POINTS = "curve_id,x,y\n1221003,0,0.0\n1221003,50,1.0\n1221003,100,2.0\n"


class _Context:
    """An analysis-unit context that prices one unit."""

    def zone(self, feature_id: int) -> str:
        """Return the unit's BEC zone."""

        return "ESSF"

    def stand_species(self, feature_id: int) -> tuple[str, ...]:
        """Return the unit's stand species."""

        return ("B",)

    def priced_species(self, feature_id: int) -> frozenset[str]:
        """Return the species the unit can price."""

        return frozenset({"BL"})

    def site_index_candidates(
        self, feature_id: int, species: str
    ) -> tuple[SiteIndexCandidate, ...]:
        """Return the unit's site-index sources."""

        return (SiteIndexCandidate(source="site productivity raster", value=15.9, stands=640),)


def _workspace(tmp_path: Path) -> None:
    """Write the files the workflow document refers to."""

    (tmp_path / "data").mkdir()
    (tmp_path / "install").mkdir()
    (tmp_path / "bundle").mkdir()
    (tmp_path / "data" / "03_input.csv").write_text(_RAW_INPUT, encoding="utf-8")
    (tmp_path / "install" / "vriSpecies.txt").write_text(_SPECIES_TABLE, encoding="utf-8")
    (tmp_path / "bundle" / "au_table.csv").write_text(_AU_TABLE, encoding="utf-8")
    (tmp_path / "bundle" / "curve_points_table.csv").write_text(_BUNDLE_POINTS, encoding="utf-8")


def _runner(output_body: str, error_body: str) -> object:
    """Return a BatchTIPSY command runner that writes fixed tables."""

    def _run(command: tuple[str, ...]) -> subprocess.CompletedProcess[str]:
        Path(command[3]).write_text(output_body, encoding="utf-8")
        Path(command[4]).write_text(error_body, encoding="utf-8")
        return subprocess.CompletedProcess(command, 0, "", "")

    return _run


def _run_workflow(tmp_path: Path, *, output_body: str, error_body: str) -> WorkflowRunResult:
    """Run the shipped document against a fake BatchTIPSY."""

    _workspace(tmp_path)
    provider = FreshTipsyFreshForgeProvider(
        context_factory=lambda _path: _Context(),
        command_runner=_runner(output_body, error_body),  # type: ignore[arg-type]
    )
    registry = ProviderRegistry()
    registry.register(provider)
    spec, diagnostics = load_workflow(WORKFLOW)
    assert spec is not None
    assert not [item for item in diagnostics if item.severity is DiagnosticSeverity.ERROR]
    return run_workflow(spec, registry=registry, workdir=tmp_path)


_GOOD_OUTPUT = "feature_id,MVcon_0,MVcon_50,MVdec_50,MVcon_100,MVdec_100\n21003,0,0,154.3,0,295.0\n"
_EMPTY_ERRORS = "feature_id,Details\n"


def test_the_lane_workflow_runs_end_to_end(tmp_path: Path) -> None:
    """The document prepares, runs, validates, and integrates in one pass."""
    result = _run_workflow(tmp_path, output_body=_GOOD_OUTPUT, error_body=_EMPTY_ERRORS)
    assert result.status is RunStatus.SUCCESS
    assert [node.id for node in result.nodes] == [
        "prepare_input",
        "run_batchtipsy",
        "validate_output",
        "integrate_bundle",
    ]
    assert [node.ok for node in result.nodes] == [True, True, True, True]
    prepared = (tmp_path / "work" / "03_input_btc.csv").read_text(encoding="utf-8")
    assert "Bl" in prepared
    assert "15.9" in prepared
    bundle = (tmp_path / "work" / "curve_points_table.csv").read_text(encoding="utf-8")
    assert "154.3" in bundle


def test_the_workflow_fails_on_an_error_row(tmp_path: Path) -> None:
    """A run that reported an error row fails the workflow at validation."""
    result = _run_workflow(
        tmp_path,
        output_body=_GOOD_OUTPUT,
        error_body="feature_id,Details\n21003,No Provincial Site Productivity\n",
    )
    assert result.status is RunStatus.FAILED
    failed = [node.id for node in result.nodes if not node.ok]
    assert failed == ["validate_output"]
    assert "No Provincial Site Productivity" in result.diagnostics[-1].message


def test_the_workflow_fails_on_an_unusable_replacement(tmp_path: Path) -> None:
    """An all-zero curve fails the workflow at integration, not silently."""
    result = _run_workflow(
        tmp_path,
        output_body=("feature_id,MVcon_0,MVcon_50,MVdec_50,MVcon_100,MVdec_100\n21003,0,0,0,0,0\n"),
        error_body=_EMPTY_ERRORS,
    )
    assert result.status is RunStatus.FAILED
    failed = [node.id for node in result.nodes if not node.ok]
    assert failed == ["integrate_bundle"]
    assert "unusable curve" in result.diagnostics[-1].message


def test_the_workflow_fails_when_a_feature_has_no_curve(tmp_path: Path) -> None:
    """A mapped feature missing from the output fails at validation."""
    result = _run_workflow(
        tmp_path,
        output_body="feature_id,MVcon_50,MVdec_50\n99999,1.0,0.0\n",
        error_body=_EMPTY_ERRORS,
    )
    assert result.status is RunStatus.FAILED
    assert [node.id for node in result.nodes if not node.ok] == ["validate_output"]


def test_the_workflow_fails_without_a_context_factory(tmp_path: Path) -> None:
    """The document cannot prepare an input the provider cannot price."""
    _workspace(tmp_path)
    registry = ProviderRegistry()
    registry.register(
        FreshTipsyFreshForgeProvider(
            command_runner=_runner(_GOOD_OUTPUT, _EMPTY_ERRORS)  # type: ignore[arg-type]
        )
    )
    spec, _diagnostics = load_workflow(WORKFLOW)
    assert spec is not None
    result = run_workflow(spec, registry=registry, workdir=tmp_path)
    assert result.status is RunStatus.FAILED
    assert [node.id for node in result.nodes if not node.ok] == ["prepare_input"]


def test_the_prepared_report_records_the_lane_decisions(tmp_path: Path) -> None:
    """The workflow writes the species and site-index provenance it used."""
    result = _run_workflow(tmp_path, output_body=_GOOD_OUTPUT, error_body=_EMPTY_ERRORS)
    assert result.status is RunStatus.SUCCESS
    report = json.loads((tmp_path / "work" / "03_input_btc.json").read_text(encoding="utf-8"))
    assert report["remapped"][0]["mapped_code"] == "Bl"
    assert report["site_index_fills"][0]["source"] == "site productivity raster"
