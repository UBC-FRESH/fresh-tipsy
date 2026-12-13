"""Tests for the BatchTIPSY FreshForge provider and its workflow document."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from freshforge.execution import RunContext
from freshforge.loading import load_workflow
from freshforge.providers import NodeTypeMetadata
from freshforge.records import RunStatus, WorkflowNode

from fresh_tipsy.btc import SiteIndexCandidate
from fresh_tipsy.integrations.freshforge import (
    FRESH_TIPSY_PROVIDER_ID,
    FreshTipsyFreshForgeProvider,
    provider_factory,
)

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


def _workspace(tmp_path: Path) -> dict[str, Path]:
    species = tmp_path / "vriSpecies.txt"
    species.write_text(_SPECIES_TABLE, encoding="utf-8")
    raw = tmp_path / "03_input.csv"
    raw.write_text(_RAW_INPUT, encoding="utf-8")
    return {"species": species, "raw": raw}


def _node(node_type: str, **fields: object) -> WorkflowNode:
    return WorkflowNode(id="node", provider=f"{FRESH_TIPSY_PROVIDER_ID}.{node_type}", **fields)


def _node_type(provider: FreshTipsyFreshForgeProvider, node_type: str) -> NodeTypeMetadata:
    return next(item for item in provider.metadata().node_types if item.id == node_type)


def test_metadata_declares_the_four_node_types() -> None:
    """The provider publishes the lane's four node types."""
    metadata = FreshTipsyFreshForgeProvider().metadata()
    assert metadata.id == FRESH_TIPSY_PROVIDER_ID
    assert [item.id for item in metadata.node_types] == [
        "prepare_input",
        "run_batchtipsy",
        "validate_output",
        "integrate_bundle",
    ]


def test_validate_node_reports_missing_fields() -> None:
    """A node without its required parameters is reported, not run."""
    provider = FreshTipsyFreshForgeProvider()
    node_type = _node_type(provider, "prepare_input")
    diagnostics = provider.validate_node(_node("prepare_input"), node_type, location="nodes.node")
    codes = {diagnostic.code for diagnostic in diagnostics}
    assert "fresh_tipsy.validation.parameters.missing" in codes
    assert "fresh_tipsy.validation.inputs.missing" in codes


def test_prepare_input_writes_a_prepared_table_and_report(tmp_path: Path) -> None:
    """The node remaps the species, prices the unit, and writes both artifacts."""
    paths = _workspace(tmp_path)
    provider = FreshTipsyFreshForgeProvider(context_factory=lambda _path: _Context())
    context = RunContext(workflow_id="lane", workdir=tmp_path)
    node = _node(
        "prepare_input",
        inputs={"raw_input": str(paths["raw"])},
        parameters={
            "species_table": str(paths["species"]),
            "prepared_input": "work/prepared.csv",
            "report": "work/report.json",
        },
        outputs={"prepared_input": "prepared_input", "report": "report"},
        artifacts={"prepared_input": "work/prepared.csv", "report": "work/report.json"},
    )
    result = provider.run_node(node, _node_type(provider, "prepare_input"), context=context)
    assert result.status is RunStatus.SUCCESS
    prepared = (tmp_path / "work" / "prepared.csv").read_text(encoding="utf-8")
    assert "Bl" in prepared
    assert "15.9" in prepared
    report = json.loads((tmp_path / "work" / "report.json").read_text(encoding="utf-8"))
    assert report["remapped"][0]["mapped_code"] == "Bl"


def test_prepare_input_without_a_context_factory_fails(tmp_path: Path) -> None:
    """The provider refuses to prepare an input it cannot price."""
    paths = _workspace(tmp_path)
    provider = FreshTipsyFreshForgeProvider()
    context = RunContext(workflow_id="lane", workdir=tmp_path)
    node = _node(
        "prepare_input",
        inputs={"raw_input": str(paths["raw"])},
        parameters={
            "species_table": str(paths["species"]),
            "prepared_input": "work/prepared.csv",
            "report": "work/report.json",
        },
        outputs={"prepared_input": "prepared_input", "report": "report"},
    )
    result = provider.run_node(node, _node_type(provider, "prepare_input"), context=context)
    assert result.status is RunStatus.FAILED
    assert result.diagnostics[0].code == "fresh_tipsy.execution.context_missing"


def test_run_batchtipsy_publishes_outputs(tmp_path: Path) -> None:
    """A successful run publishes the output and error paths."""

    def _runner(command: tuple[str, ...]) -> subprocess.CompletedProcess[str]:
        Path(command[3]).write_text("feature_id,MVcon_50,MVdec_50\n21003,10.0,0.0\n")
        Path(command[4]).write_text("feature_id,Details\n")
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = FreshTipsyFreshForgeProvider(command_runner=_runner)
    context = RunContext(workflow_id="lane", workdir=tmp_path)
    node = _node(
        "run_batchtipsy",
        inputs={"prepared_input": "prepared.csv"},
        parameters={
            "executable": "tipsybtc-wine.sh",
            "output": "work/04_output.csv",
            "errors": "work/04_error.csv",
        },
        outputs={"output": "output", "errors": "errors"},
    )
    result = provider.run_node(node, _node_type(provider, "run_batchtipsy"), context=context)
    assert result.status is RunStatus.SUCCESS
    assert result.outputs["output"].endswith("04_output.csv")


def test_run_batchtipsy_reports_a_failed_run(tmp_path: Path) -> None:
    """A non-zero exit is a node failure with the model's own message."""

    def _runner(command: tuple[str, ...]) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(command, 2, "", "wine: not found")

    provider = FreshTipsyFreshForgeProvider(command_runner=_runner)
    context = RunContext(workflow_id="lane", workdir=tmp_path)
    node = _node(
        "run_batchtipsy",
        inputs={"prepared_input": "prepared.csv"},
        parameters={
            "executable": "tipsybtc-wine.sh",
            "output": "work/04_output.csv",
            "errors": "work/04_error.csv",
        },
        outputs={"output": "output", "errors": "errors"},
    )
    result = provider.run_node(node, _node_type(provider, "run_batchtipsy"), context=context)
    assert result.status is RunStatus.FAILED
    assert "wine: not found" in result.diagnostics[0].message


def _output_files(tmp_path: Path, *, errors: str = "feature_id,Details\n") -> tuple[Path, Path]:
    output = tmp_path / "04_output.csv"
    output.write_text(
        "feature_id,MVcon_0,MVcon_50,MVdec_50,MVcon_100,MVdec_100\n21003,0,0,154.3,0,295.0\n",
        encoding="utf-8",
    )
    error = tmp_path / "04_error.csv"
    error.write_text(errors, encoding="utf-8")
    return output, error


def test_validate_output_extracts_coniferous_and_deciduous_volume(tmp_path: Path) -> None:
    """A deciduous row's volume is read from MVdec, not lost."""
    output, errors = _output_files(tmp_path)
    curve_map = tmp_path / "curve_map.json"
    curve_map.write_text(json.dumps({"21003": 1221003}), encoding="utf-8")
    provider = FreshTipsyFreshForgeProvider()
    context = RunContext(workflow_id="lane", workdir=tmp_path)
    node = _node(
        "validate_output",
        inputs={"output": str(output), "errors": str(errors)},
        parameters={"curve_map": str(curve_map), "ages": [0, 50, 100]},
        outputs={"curves": "curves"},
    )
    result = provider.run_node(node, _node_type(provider, "validate_output"), context=context)
    assert result.status is RunStatus.SUCCESS
    curves = result.outputs["curves"]
    assert isinstance(curves, list)
    assert [point["y"] for point in curves] == [0.0, 154.3, 295.0]


def test_validate_output_refuses_error_rows(tmp_path: Path) -> None:
    """A run that reported an error row fails the node."""
    output, errors = _output_files(
        tmp_path, errors="feature_id,Details\n21003,No Provincial Site Productivity\n"
    )
    curve_map = tmp_path / "curve_map.json"
    curve_map.write_text(json.dumps({"21003": 1221003}), encoding="utf-8")
    provider = FreshTipsyFreshForgeProvider()
    context = RunContext(workflow_id="lane", workdir=tmp_path)
    node = _node(
        "validate_output",
        inputs={"output": str(output), "errors": str(errors)},
        parameters={"curve_map": str(curve_map)},
        outputs={"curves": "curves"},
    )
    result = provider.run_node(node, _node_type(provider, "validate_output"), context=context)
    assert result.status is RunStatus.FAILED
    assert "No Provincial Site Productivity" in result.diagnostics[0].message


def test_integrate_bundle_replaces_the_treated_curve(tmp_path: Path) -> None:
    """The node writes a bundle whose treated curve carries the new volume."""
    au_table = tmp_path / "au_table.csv"
    au_table.write_text(_AU_TABLE, encoding="utf-8")
    bundle_points = tmp_path / "curve_points_table.csv"
    bundle_points.write_text(_BUNDLE_POINTS, encoding="utf-8")
    provider = FreshTipsyFreshForgeProvider()
    context = RunContext(workflow_id="lane", workdir=tmp_path)
    context.completed_outputs["validate_output"] = {
        "curves": [
            {"curve_id": 1221003, "x": 0.0, "y": 0.0},
            {"curve_id": 1221003, "x": 50.0, "y": 154.3},
            {"curve_id": 1221003, "x": 100.0, "y": 295.0},
        ]
    }
    node = _node(
        "integrate_bundle",
        inputs={
            "curves": "validate_output.curves",
            "au_table": str(au_table),
            "bundle_points": str(bundle_points),
        },
        parameters={"bundle": "work/curve_points_table.csv"},
        outputs={"bundle": "bundle"},
    )
    result = provider.run_node(node, _node_type(provider, "integrate_bundle"), context=context)
    assert result.status is RunStatus.SUCCESS
    written = (tmp_path / "work" / "curve_points_table.csv").read_text(encoding="utf-8")
    assert "154.3" in written


def test_an_unknown_node_type_fails(tmp_path: Path) -> None:
    """A node type the provider does not implement fails cleanly."""
    provider = FreshTipsyFreshForgeProvider()
    context = RunContext(workflow_id="lane", workdir=tmp_path)
    result = provider.run_node(_node("unknown"), NodeTypeMetadata(id="unknown"), context=context)
    assert result.status is RunStatus.FAILED
    assert result.diagnostics[0].code == "fresh_tipsy.execution.unsupported"


def test_a_missing_parameter_fails_the_node(tmp_path: Path) -> None:
    """A node that omits a required parameter fails instead of guessing."""
    paths = _workspace(tmp_path)
    provider = FreshTipsyFreshForgeProvider(context_factory=lambda _path: _Context())
    context = RunContext(workflow_id="lane", workdir=tmp_path)
    node = _node(
        "prepare_input",
        inputs={"raw_input": str(paths["raw"])},
        parameters={"species_table": str(paths["species"])},
        outputs={"prepared_input": "prepared_input", "report": "report"},
    )
    result = provider.run_node(node, _node_type(provider, "prepare_input"), context=context)
    assert result.status is RunStatus.FAILED
    assert "KeyError" in result.diagnostics[0].message


def test_the_workflow_document_loads() -> None:
    """The shipped workflow document is a valid FreshForge document."""
    document = Path(__file__).resolve().parents[1] / "workflows" / "btc_lane.yaml"
    spec, diagnostics = load_workflow(document)
    assert spec is not None
    assert not [item for item in diagnostics if item.severity.value == "error"]
    assert [node.id for node in spec.nodes] == [
        "prepare_input",
        "run_batchtipsy",
        "validate_output",
        "integrate_bundle",
    ]


def test_provider_factory_returns_a_provider() -> None:
    """Entry-point discovery gets a provider instance."""
    provider = provider_factory()
    assert provider.metadata().id == FRESH_TIPSY_PROVIDER_ID
