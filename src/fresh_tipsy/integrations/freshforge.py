"""FreshForge provider for the BatchTIPSY lane.

The provider declares four node types and runs them over the lane API in
:mod:`fresh_tipsy.btc`. Validation is non-mutating; execution happens only when
FreshForge calls :meth:`FreshTipsyFreshForgeProvider.run_node`.

The provider never skips a unit it cannot price: the lane API raises, and the
node fails with a diagnostic.
"""

from __future__ import annotations

import json
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from freshforge.execution import RunContext
from freshforge.providers import NodeTypeMetadata, ProviderMetadata
from freshforge.records import (
    Diagnostic,
    DiagnosticSeverity,
    ProviderRunResult,
    RunStatus,
    WorkflowNode,
)

from fresh_tipsy.btc import (
    AnalysisUnitContext,
    BtcError,
    CurvePoint,
    prepare_btc_input,
    read_au_table,
    read_btc_input,
    read_btc_output,
    read_curve_points,
    read_vri_species,
    replace_treated_curves,
    treated_curve_points,
    validate_btc_output,
    write_btc_input,
    write_curve_points,
)
from fresh_tipsy.version import __version__

FRESH_TIPSY_PROVIDER_ID = "fresh_tipsy.btc"
FRESH_TIPSY_PROVIDER_VERSION = __version__

CommandRunner = Callable[[tuple[str, ...]], subprocess.CompletedProcess[str]]
ContextFactory = Callable[[Path], AnalysisUnitContext]

_DEFAULT_AGES: tuple[int, ...] = tuple(range(0, 351, 10))


@dataclass(frozen=True)
class _NodeContract:
    """One node type the provider declares.

    Parameters
    ----------
    id : str
        Node type identifier.
    name : str
        Display name.
    description : str
        What the node does.
    inputs : tuple of str
        Required input keys.
    outputs : tuple of str
        Output keys the node publishes.
    parameters : tuple of str
        Required parameter keys.
    artifacts : tuple of str
        Artifact keys the node writes.
    """

    id: str
    name: str
    description: str
    inputs: tuple[str, ...]
    outputs: tuple[str, ...]
    parameters: tuple[str, ...]
    artifacts: tuple[str, ...]


_NODE_CONTRACTS: tuple[_NodeContract, ...] = (
    _NodeContract(
        id="prepare_input",
        name="Prepare BatchTIPSY input",
        description="Remap species codes to template species and price every analysis unit.",
        inputs=("raw_input",),
        outputs=("prepared_input", "report"),
        parameters=("species_table", "prepared_input", "report"),
        artifacts=("prepared_input", "report"),
    ),
    _NodeContract(
        id="run_batchtipsy",
        name="Run BatchTIPSY",
        description="Run the unattended BatchTIPSY seam over the prepared input.",
        inputs=("prepared_input",),
        outputs=("output", "errors"),
        parameters=("executable", "output", "errors"),
        artifacts=("output", "errors"),
    ),
    _NodeContract(
        id="validate_output",
        name="Validate BatchTIPSY output",
        description="Refuse error rows and features without a curve, then extract treated curves.",
        inputs=("output", "errors"),
        outputs=("curves",),
        parameters=("curve_map",),
        artifacts=(),
    ),
    _NodeContract(
        id="integrate_bundle",
        name="Integrate treated curves",
        description="Replace the bundle's treated curves, refusing unusable replacements.",
        inputs=("curves", "au_table", "bundle_points"),
        outputs=("bundle",),
        parameters=("bundle",),
        artifacts=("bundle",),
    ),
)


def _diagnostic(code: str, message: str, location: str) -> Diagnostic:
    """Return an error diagnostic."""
    return Diagnostic(
        severity=DiagnosticSeverity.ERROR,
        code=code,
        message=message,
        location=location,
    )


def _as_mapping(value: object) -> dict[str, object]:
    """Return a string-keyed mapping for a workflow field."""
    if not isinstance(value, dict):
        return {}
    return {str(key): item for key, item in value.items()}


def _missing_keys(
    *, required: Sequence[str], actual: object, field_name: str, location: str
) -> list[Diagnostic]:
    """Return diagnostics for every required key that is absent or blank."""
    present = _as_mapping(actual)
    diagnostics: list[Diagnostic] = []
    for name in required:
        value = present.get(name)
        if value is None or (isinstance(value, str) and not value.strip()):
            diagnostics.append(
                _diagnostic(
                    f"fresh_tipsy.validation.{field_name}.missing",
                    f"Node {field_name} is missing {name!r}.",
                    f"{location}.{field_name}",
                )
            )
    return diagnostics


def _resolve_path(value: object, context: RunContext) -> Path:
    """Resolve a workflow-declared path against the run working directory."""
    path = Path(str(value))
    if path.is_absolute():
        return path
    return Path(context.resolve_path(path))


def _input(node: WorkflowNode, name: str, context: RunContext) -> object:
    """Return one node input, following a ``node_id.key`` reference when present."""
    value = _as_mapping(node.inputs).get(name)
    if isinstance(value, str) and "." in value:
        source_id, key = value.rsplit(".", maxsplit=1)
        outputs = context.completed_outputs.get(source_id, {})
        if key in outputs:
            return outputs[key]
        artifacts = context.completed_artifacts.get(source_id, {})
        if key in artifacts:
            return artifacts[key]
    return value


def _parameter(node: WorkflowNode, name: str) -> object:
    """Return one node parameter.

    Parameters
    ----------
    node : WorkflowNode
        Workflow node.
    name : str
        Parameter key.

    Returns
    -------
    object
        The parameter value.

    Raises
    ------
    KeyError
        If the parameter is absent.
    """
    parameters = _as_mapping(node.parameters)
    if name not in parameters:
        raise KeyError(f"node parameter {name!r} is required")
    return parameters[name]


def _points_from(value: object) -> tuple[CurvePoint, ...]:
    """Return curve points from a node input or a JSON file path."""
    if isinstance(value, (str, Path)):
        payload = json.loads(Path(str(value)).read_text(encoding="utf-8"))
    else:
        payload = value
    if not isinstance(payload, list):
        raise ValueError("curves input must be a list of points or a JSON file path")
    points: list[CurvePoint] = []
    for entry in payload:
        if not isinstance(entry, dict):
            raise ValueError("every curve point must be a mapping")
        points.append(
            CurvePoint(
                curve_id=int(entry["curve_id"]),
                x=float(entry["x"]),
                y=float(entry["y"]),
            )
        )
    return tuple(points)


def _failed(code: str, message: str, location: str) -> ProviderRunResult:
    """Return a failed provider result carrying one diagnostic."""
    return ProviderRunResult(
        status=RunStatus.FAILED,
        diagnostics=(_diagnostic(code, message, location),),
    )


class FreshTipsyFreshForgeProvider:
    """FreshForge provider for the BatchTIPSY lane.

    Parameters
    ----------
    context_factory : callable or None
        Builds the analysis-unit context for a prepared input path. The provider
        refuses to prepare an input without one, because the package does not
        read rasters or dataframes itself.
    command_runner : callable or None
        Runs the BatchTIPSY command. Defaults to :func:`subprocess.run`.
    """

    def __init__(
        self,
        *,
        context_factory: ContextFactory | None = None,
        command_runner: CommandRunner | None = None,
    ) -> None:
        self._context_factory = context_factory
        self._command_runner = command_runner or _default_command_runner

    def metadata(self) -> ProviderMetadata:
        """Return the provider metadata and its node types.

        Returns
        -------
        ProviderMetadata
            Provider id, version, and node contracts.
        """
        return ProviderMetadata(
            id=FRESH_TIPSY_PROVIDER_ID,
            version=FRESH_TIPSY_PROVIDER_VERSION,
            name="fresh-tipsy BatchTIPSY lane",
            description="Prepare, run, validate, and integrate a BatchTIPSY handoff.",
            node_types=tuple(
                NodeTypeMetadata(
                    id=contract.id,
                    name=contract.name,
                    description=contract.description,
                    inputs=contract.inputs,
                    outputs=contract.outputs,
                    parameters=contract.parameters,
                    artifacts=contract.artifacts,
                )
                for contract in _NODE_CONTRACTS
            ),
        )

    def validate_node(
        self,
        node: WorkflowNode,
        node_type: NodeTypeMetadata,
        *,
        location: str,
    ) -> Sequence[Diagnostic]:
        """Validate one node without executing it.

        Parameters
        ----------
        node : WorkflowNode
            Workflow node.
        node_type : NodeTypeMetadata
            Provider node metadata.
        location : str
            Diagnostic location prefix.

        Returns
        -------
        sequence of Diagnostic
            Findings for missing inputs, outputs, parameters, and artifacts.
        """
        diagnostics = _missing_keys(
            required=node_type.inputs, actual=node.inputs, field_name="inputs", location=location
        )
        diagnostics += _missing_keys(
            required=node_type.outputs,
            actual=node.outputs,
            field_name="outputs",
            location=location,
        )
        diagnostics += _missing_keys(
            required=node_type.parameters,
            actual=node.parameters,
            field_name="parameters",
            location=location,
        )
        diagnostics += _missing_keys(
            required=node_type.artifacts,
            actual=node.artifacts,
            field_name="artifacts",
            location=location,
        )
        return diagnostics

    def run_node(
        self,
        node: WorkflowNode,
        node_type: NodeTypeMetadata,
        *,
        context: RunContext,
    ) -> ProviderRunResult:
        """Execute one lane node and return provider-owned outputs.

        Parameters
        ----------
        node : WorkflowNode
            Workflow node.
        node_type : NodeTypeMetadata
            Provider node metadata.
        context : RunContext
            FreshForge run context.

        Returns
        -------
        ProviderRunResult
            Outputs, artifacts, and diagnostics for the node.
        """
        handlers: dict[str, Callable[[WorkflowNode, RunContext], ProviderRunResult]] = {
            "prepare_input": self._prepare_input,
            "run_batchtipsy": self._run_batchtipsy,
            "validate_output": self._validate_output,
            "integrate_bundle": self._integrate_bundle,
        }
        handler = handlers.get(str(node_type.id))
        if handler is None:
            return _failed(
                "fresh_tipsy.execution.unsupported",
                f"fresh-tipsy has no execution hook for node type {node_type.id!r}.",
                f"nodes.{node.id}",
            )
        try:
            return handler(node, context)
        except (BtcError, OSError, ValueError, KeyError) as error:
            return _failed(
                "fresh_tipsy.execution.failed",
                f"{type(error).__name__}: {error}",
                f"nodes.{node.id}",
            )

    def _prepare_input(self, node: WorkflowNode, context: RunContext) -> ProviderRunResult:
        """Rewrite a raw input table into one BatchTIPSY accepts."""
        raw_input = _resolve_path(_input(node, "raw_input", context), context)
        species_table = _resolve_path(_parameter(node, "species_table"), context)
        prepared_path = _resolve_path(_parameter(node, "prepared_input"), context)
        report_path = _resolve_path(_parameter(node, "report"), context)
        if self._context_factory is None:
            return _failed(
                "fresh_tipsy.execution.context_missing",
                "preparing an input needs an analysis-unit context factory.",
                f"nodes.{node.id}",
            )
        fieldnames, rows = read_btc_input(raw_input)
        table = read_vri_species(species_table)
        prepared_rows, report = prepare_btc_input(
            rows,
            fieldnames=fieldnames,
            species_table=table,
            context=self._context_factory(raw_input),
        )
        write_btc_input(prepared_path, fieldnames, prepared_rows)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report.as_dict(), indent=2) + "\n", encoding="utf-8")
        return ProviderRunResult(
            status=RunStatus.SUCCESS,
            outputs={"prepared_input": str(prepared_path), "report": report.as_dict()},
            artifacts={"prepared_input": str(prepared_path), "report": str(report_path)},
            data={"rows": len(prepared_rows)},
        )

    def _run_batchtipsy(self, node: WorkflowNode, context: RunContext) -> ProviderRunResult:
        """Run the BatchTIPSY seam over the prepared input."""
        executable = str(_parameter(node, "executable"))
        prepared = _resolve_path(_input(node, "prepared_input", context), context)
        output = _resolve_path(_parameter(node, "output"), context)
        errors = _resolve_path(_parameter(node, "errors"), context)
        output.parent.mkdir(parents=True, exist_ok=True)
        errors.parent.mkdir(parents=True, exist_ok=True)
        result = self._command_runner((executable, "/TSR", str(prepared), str(output), str(errors)))
        if result.returncode != 0 or not output.is_file():
            return _failed(
                "fresh_tipsy.execution.batchtipsy_failed",
                f"BatchTIPSY exited {result.returncode}: {result.stderr.strip()[-400:]}",
                f"nodes.{node.id}",
            )
        return ProviderRunResult(
            status=RunStatus.SUCCESS,
            outputs={"output": str(output), "errors": str(errors)},
            artifacts={"output": str(output), "errors": str(errors)},
            data={"returncode": result.returncode},
        )

    def _validate_output(self, node: WorkflowNode, context: RunContext) -> ProviderRunResult:
        """Validate a BatchTIPSY output and extract its treated curves."""
        output = _resolve_path(_input(node, "output", context), context)
        errors = _resolve_path(_input(node, "errors", context), context)
        curve_map_path = _resolve_path(_parameter(node, "curve_map"), context)
        ages_value = _as_mapping(node.parameters).get("ages")
        ages = (
            tuple(int(age) for age in ages_value) if isinstance(ages_value, list) else _DEFAULT_AGES
        )
        rows = read_btc_output(output)
        error_rows = read_btc_output(errors) if errors.is_file() else []
        validate_btc_output(rows, error_rows=error_rows, ages=ages)
        mapping_payload = json.loads(curve_map_path.read_text(encoding="utf-8"))
        curve_of_feature = {int(key): int(value) for key, value in mapping_payload.items()}
        points = treated_curve_points(rows, curve_of_feature=curve_of_feature, ages=ages)
        return ProviderRunResult(
            status=RunStatus.SUCCESS,
            outputs={"curves": [point.as_dict() for point in points]},
            data={"features": len(rows), "points": len(points)},
        )

    def _integrate_bundle(self, node: WorkflowNode, context: RunContext) -> ProviderRunResult:
        """Replace a bundle's treated curves with the validated curves."""
        au_table = _resolve_path(_input(node, "au_table", context), context)
        bundle_points = _resolve_path(_input(node, "bundle_points", context), context)
        destination = _resolve_path(_parameter(node, "bundle"), context)
        points = _points_from(_input(node, "curves", context))
        merged = replace_treated_curves(
            existing=read_curve_points(bundle_points),
            replacement=points,
            bindings=read_au_table(au_table),
        )
        write_curve_points(destination, merged)
        return ProviderRunResult(
            status=RunStatus.SUCCESS,
            outputs={"bundle": str(destination)},
            artifacts={"bundle": str(destination)},
            data={"points": len(merged)},
        )


def _default_command_runner(command: tuple[str, ...]) -> subprocess.CompletedProcess[str]:
    """Run a BatchTIPSY command and capture its output."""
    return subprocess.run(list(command), check=False, capture_output=True, text=True)


def provider_factory() -> FreshTipsyFreshForgeProvider:
    """Return a provider instance for FreshForge entry-point discovery.

    Returns
    -------
    FreshTipsyFreshForgeProvider
        A provider without an analysis-unit context factory; callers that run the
        lane supply one.
    """
    return FreshTipsyFreshForgeProvider()


__all__ = [
    "FRESH_TIPSY_PROVIDER_ID",
    "FRESH_TIPSY_PROVIDER_VERSION",
    "FreshTipsyFreshForgeProvider",
    "provider_factory",
]
