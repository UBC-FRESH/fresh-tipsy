"""Read and check a BatchTIPSY output table.

BatchTIPSY writes one row per input feature and splits merchantable volume into
coniferous (``MVcon_*``) and deciduous (``MVdec_*``) columns; a deciduous unit
carries its volume in ``MVdec`` and leaves ``MVcon`` at zero. Reading ``MVcon``
alone compiles an all-zero yield curve, so this module always sums the two, and
refuses an output that has an error row or a feature without a curve.
"""

from __future__ import annotations

import csv
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

from fresh_tipsy.btc.errors import BtcOutputError


@dataclass(frozen=True)
class CurvePoint:
    """One point of a long-format curve.

    Parameters
    ----------
    curve_id : int
        Curve identifier in the bundle or dataset.
    x : float
        Age.
    y : float
        Value at that age.
    """

    curve_id: int
    x: float
    y: float

    def as_dict(self) -> dict[str, object]:
        """Return a JSON-ready record of the point.

        Returns
        -------
        dict of str to object
            The curve identifier, age, and value.
        """
        return {"curve_id": self.curve_id, "x": self.x, "y": self.y}


def read_btc_output(path: str | Path) -> list[dict[str, str]]:
    """Read a BatchTIPSY output or error table.

    Parameters
    ----------
    path : str or pathlib.Path
        Path to the CSV table.

    Returns
    -------
    list of dict of str to str
        The rows, keyed by column name.
    """
    with Path(path).open(newline="", encoding="utf-8") as handle:
        return [dict(row) for row in csv.DictReader(handle)]


def _finite(value: str | None) -> float | None:
    """Return a finite float for a cell, or ``None``."""
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        number = float(text)
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def merchantable_volume(row: Mapping[str, str], ages: Sequence[int]) -> tuple[float, ...]:
    """Return a row's merchantable volume per age.

    Parameters
    ----------
    row : mapping of str to str
        One BatchTIPSY output row.
    ages : sequence of int
        Ages to read, for example ``range(0, 351, 10)``.

    Returns
    -------
    tuple of float
        Coniferous plus deciduous merchantable volume per age; ``nan`` where the
        row carries neither.
    """
    volumes: list[float] = []
    for age in ages:
        parts = [
            number
            for number in (_finite(row.get(f"MVcon_{age}")), _finite(row.get(f"MVdec_{age}")))
            if number is not None
        ]
        volumes.append(float(sum(parts)) if parts else math.nan)
    return tuple(volumes)


def validate_btc_output(
    rows: Sequence[Mapping[str, str]],
    *,
    error_rows: Sequence[Mapping[str, str]] = (),
    ages: Sequence[int],
) -> None:
    """Check that a BatchTIPSY run produced a curve for every feature.

    Parameters
    ----------
    rows : sequence of mapping of str to str
        Output rows.
    error_rows : sequence of mapping of str to str
        Rows of the run's error table.
    ages : sequence of int
        Ages the run was asked for.

    Raises
    ------
    BtcOutputError
        If the run reported an error row, or if a feature has no finite volume
        at any age.
    """
    if error_rows:
        details = "; ".join(
            str(row.get("Details") or row.get("Title") or row) for row in error_rows[:3]
        )
        raise BtcOutputError(f"the yield model rejected {len(error_rows)} rows: {details}")
    if not rows:
        raise BtcOutputError("the yield model wrote no output rows")
    for row in rows:
        volumes = merchantable_volume(row, ages)
        if not any(math.isfinite(value) for value in volumes):
            raise BtcOutputError(
                f"feature {row.get('feature_id')}: no merchantable volume at any age"
            )


def treated_curve_points(
    rows: Sequence[Mapping[str, str]],
    *,
    curve_of_feature: Mapping[int, int],
    ages: Sequence[int],
) -> tuple[CurvePoint, ...]:
    """Return treated-curve points for every feature that has a curve.

    Parameters
    ----------
    rows : sequence of mapping of str to str
        Output rows.
    curve_of_feature : mapping of int to int
        Feature identifier to treated-curve identifier.
    ages : sequence of int
        Ages to read.

    Returns
    -------
    tuple of CurvePoint
        Points for every feature present in ``curve_of_feature``.

    Raises
    ------
    BtcOutputError
        If a mapped feature is missing from the output.
    """
    by_feature = {int(float(str(row["feature_id"]))): row for row in rows}
    points: list[CurvePoint] = []
    for feature_id, curve_id in sorted(curve_of_feature.items()):
        row = by_feature.get(feature_id)
        if row is None:
            raise BtcOutputError(f"feature {feature_id} is missing from the output")
        for age, volume in zip(ages, merchantable_volume(row, ages), strict=True):
            points.append(CurvePoint(curve_id=curve_id, x=float(age), y=volume))
    return tuple(points)


def interpolate_curve(points: Sequence[CurvePoint], ages: Sequence[float]) -> tuple[float, ...]:
    """Return a curve's values on an age grid.

    The interpolation matches the curve-table contract: values are linear
    between breakpoints and clamp outside the curve's own age range.

    Parameters
    ----------
    points : sequence of CurvePoint
        Points of one curve.
    ages : sequence of float
        Ages to read.

    Returns
    -------
    tuple of float
        One value per requested age.

    Raises
    ------
    BtcOutputError
        If the curve has no points.
    """
    ordered = sorted(points, key=lambda point: point.x)
    if not ordered:
        raise BtcOutputError("cannot interpolate a curve with no points")
    values: list[float] = []
    for age in ages:
        if age <= ordered[0].x:
            values.append(ordered[0].y)
            continue
        if age >= ordered[-1].x:
            values.append(ordered[-1].y)
            continue
        for left, right in pairwise(ordered):
            if left.x <= age <= right.x:
                span = right.x - left.x
                weight = 0.0 if span == 0 else (age - left.x) / span
                values.append(left.y + weight * (right.y - left.y))
                break
    return tuple(values)


def curve_is_usable(points: Sequence[CurvePoint]) -> bool:
    """Return whether a curve can price a harvest.

    Parameters
    ----------
    points : sequence of CurvePoint
        Points of one curve.

    Returns
    -------
    bool
        ``True`` when the curve has at least three points and at least one
        positive, finite value.
    """
    if len(points) < 3:
        return False
    return any(math.isfinite(point.y) and point.y > 0 for point in points)
