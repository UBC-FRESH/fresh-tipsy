"""Replace a model-input bundle's treated curves with BatchTIPSY curves.

The bundle stores long-format curve points and maps every analysis unit to a
treated curve. Integrating a BatchTIPSY run means replacing those points. This
module refuses anything that would silently compile a unit without yield: a
missing feature, an empty curve, and an all-zero curve are all errors.
"""

from __future__ import annotations

import csv
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from fresh_tipsy.btc.errors import BundleIntegrationError
from fresh_tipsy.btc.output import CurvePoint, curve_is_usable


@dataclass(frozen=True)
class AuCurveBinding:
    """One analysis unit's treated curve.

    Parameters
    ----------
    au_id : int
        Analysis-unit identifier.
    feature_id : int
        BatchTIPSY feature identifier of the unit's managed stand.
    treated_curve_id : int
        Bundle curve the unit's treated yield is stored in.
    """

    au_id: int
    feature_id: int
    treated_curve_id: int

    def as_dict(self) -> dict[str, object]:
        """Return a JSON-ready record of the binding.

        Returns
        -------
        dict of str to object
            The analysis unit, feature, and treated curve.
        """
        return {
            "au_id": self.au_id,
            "feature_id": self.feature_id,
            "treated_curve_id": self.treated_curve_id,
        }


def read_au_table(path: str | Path) -> tuple[AuCurveBinding, ...]:
    """Read the analysis units that have a managed BatchTIPSY feature.

    Units without a managed feature identifier are not part of the yield input,
    so they are not bound to a curve.

    Parameters
    ----------
    path : str or pathlib.Path
        Path to the bundle's ``au_table.csv``.

    Returns
    -------
    tuple of AuCurveBinding
        One binding per unit that has a managed feature.

    Raises
    ------
    BundleIntegrationError
        If the table lacks the required columns.
    """
    required = {"au_id", "source_managed_local_au_id", "treated_curve_id"}
    with Path(path).open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        fieldnames = set(reader.fieldnames or ())
        missing = required - fieldnames
        if missing:
            raise BundleIntegrationError(f"{Path(path).name}: missing columns {sorted(missing)}")
        bindings: list[AuCurveBinding] = []
        for row in reader:
            feature = str(row.get("source_managed_local_au_id") or "").strip()
            if not feature:
                continue
            bindings.append(
                AuCurveBinding(
                    au_id=int(float(str(row["au_id"]))),
                    feature_id=int(float(feature)),
                    treated_curve_id=int(float(str(row["treated_curve_id"]))),
                )
            )
    return tuple(bindings)


def feature_curve_map(bindings: Sequence[AuCurveBinding]) -> dict[int, int]:
    """Return the feature-to-treated-curve mapping for a set of bindings.

    Parameters
    ----------
    bindings : sequence of AuCurveBinding
        Analysis units with a managed BatchTIPSY feature.

    Returns
    -------
    dict of int to int
        Feature identifier to treated-curve identifier.
    """
    return {binding.feature_id: binding.treated_curve_id for binding in bindings}


def replace_treated_curves(
    *,
    existing: Sequence[CurvePoint],
    replacement: Sequence[CurvePoint],
    bindings: Sequence[AuCurveBinding],
) -> tuple[CurvePoint, ...]:
    """Return the bundle's curve points with the treated curves replaced.

    Parameters
    ----------
    existing : sequence of CurvePoint
        Points currently in the bundle.
    replacement : sequence of CurvePoint
        Points from the BatchTIPSY run.
    bindings : sequence of AuCurveBinding
        Analysis units whose treated curves must be replaced.

    Returns
    -------
    tuple of CurvePoint
        The merged points, sorted by curve and age.

    Raises
    ------
    BundleIntegrationError
        If a bound unit has no replacement curve, or if a replacement curve is
        empty, degenerate, or all zero.
    """
    by_curve: dict[int, list[CurvePoint]] = {}
    for point in replacement:
        by_curve.setdefault(point.curve_id, []).append(point)

    for binding in bindings:
        points = by_curve.get(binding.treated_curve_id, [])
        if not points:
            raise BundleIntegrationError(
                f"AU {binding.au_id} (feature {binding.feature_id}) has no replacement curve "
                f"{binding.treated_curve_id}"
            )
        if not curve_is_usable(points):
            raise BundleIntegrationError(
                f"AU {binding.au_id} (feature {binding.feature_id}) would replace curve "
                f"{binding.treated_curve_id} with an unusable curve "
                f"({len(points)} points)"
            )

    treated = {binding.treated_curve_id for binding in bindings}
    merged = [point for point in existing if point.curve_id not in treated]
    for curve_id in sorted(by_curve):
        if curve_id in treated:
            merged.extend(by_curve[curve_id])
    return tuple(sorted(merged, key=lambda point: (point.curve_id, point.x)))


def read_curve_points(path: str | Path) -> tuple[CurvePoint, ...]:
    """Read long-format curve points.

    Parameters
    ----------
    path : str or pathlib.Path
        Path to a ``curve_points_table.csv``.

    Returns
    -------
    tuple of CurvePoint
        The points, in file order.

    Raises
    ------
    BundleIntegrationError
        If the table lacks the required columns.
    """
    required = {"curve_id", "x", "y"}
    with Path(path).open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        missing = required - set(reader.fieldnames or ())
        if missing:
            raise BundleIntegrationError(f"{Path(path).name}: missing columns {sorted(missing)}")
        return tuple(
            CurvePoint(
                curve_id=int(float(str(row["curve_id"]))),
                x=float(str(row["x"])),
                y=float(str(row["y"])),
            )
            for row in reader
        )


def write_curve_points(path: str | Path, points: Sequence[CurvePoint]) -> None:
    """Write long-format curve points.

    Parameters
    ----------
    path : str or pathlib.Path
        Destination CSV path.
    points : sequence of CurvePoint
        Points to write.
    """
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["curve_id", "x", "y"])
        for point in points:
            # repr keeps full float precision; a rounded value would silently
            # change a curve the caller just validated.
            writer.writerow([point.curve_id, repr(float(point.x)), repr(float(point.y))])


def bundle_points_by_curve(points: Sequence[CurvePoint]) -> Mapping[int, tuple[CurvePoint, ...]]:
    """Group points by curve identifier.

    Parameters
    ----------
    points : sequence of CurvePoint
        Points to group.

    Returns
    -------
    mapping of int to tuple of CurvePoint
        Points per curve, sorted by age.
    """
    grouped: dict[int, list[CurvePoint]] = {}
    for point in points:
        grouped.setdefault(point.curve_id, []).append(point)
    return {
        curve_id: tuple(sorted(grouped[curve_id], key=lambda point: point.x))
        for curve_id in sorted(grouped)
    }
