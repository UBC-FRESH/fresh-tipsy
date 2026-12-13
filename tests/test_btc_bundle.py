"""Tests for replacing a bundle's treated curves."""

from __future__ import annotations

from pathlib import Path

import pytest

from fresh_tipsy.btc import (
    AuCurveBinding,
    BundleIntegrationError,
    CurvePoint,
    bundle_points_by_curve,
    feature_curve_map,
    read_au_table,
    read_curve_points,
    replace_treated_curves,
    write_curve_points,
)


def _points(curve_id: int, values: tuple[float, ...]) -> list[CurvePoint]:
    return [
        CurvePoint(curve_id=curve_id, x=float(age), y=value)
        for age, value in zip((0, 50, 100), values, strict=True)
    ]


def test_read_au_table_binds_only_units_with_a_managed_feature(tmp_path: Path) -> None:
    """A unit with no managed feature is not part of the yield input."""
    path = tmp_path / "au_table.csv"
    path.write_text(
        "au_id,source_managed_local_au_id,treated_curve_id\n"
        "1201003,21003,1221003\n"
        "1201009,,1221009\n",
        encoding="utf-8",
    )
    bindings = read_au_table(path)
    assert bindings == (AuCurveBinding(au_id=1201003, feature_id=21003, treated_curve_id=1221003),)
    assert bindings[0].as_dict()["feature_id"] == 21003


def test_feature_curve_map_maps_features_to_treated_curves() -> None:
    """The mapping a validation node needs comes straight from the bindings."""
    bindings = (
        AuCurveBinding(au_id=1, feature_id=21003, treated_curve_id=1221003),
        AuCurveBinding(au_id=2, feature_id=21005, treated_curve_id=1221005),
    )
    assert feature_curve_map(bindings) == {21003: 1221003, 21005: 1221005}


def test_read_au_table_requires_its_columns(tmp_path: Path) -> None:
    """A table without the binding columns is an error."""
    path = tmp_path / "au_table.csv"
    path.write_text("au_id\n1\n", encoding="utf-8")
    with pytest.raises(BundleIntegrationError):
        read_au_table(path)


def test_replace_treated_curves_swaps_only_the_treated_curves() -> None:
    """The untreated curves survive and the treated curve is replaced."""
    existing = [*_points(1221003, (0.0, 1.0, 2.0)), *_points(1201003, (0.0, 5.0, 6.0))]
    replacement = _points(1221003, (0.0, 10.0, 20.0))
    merged = replace_treated_curves(
        existing=existing,
        replacement=replacement,
        bindings=(AuCurveBinding(au_id=1201003, feature_id=21003, treated_curve_id=1221003),),
    )
    assert [point.curve_id for point in merged] == [1201003] * 3 + [1221003] * 3
    assert [point.y for point in merged if point.curve_id == 1221003] == [0.0, 10.0, 20.0]
    assert [point.y for point in merged if point.curve_id == 1201003] == [0.0, 5.0, 6.0]


def test_a_missing_replacement_curve_is_an_error() -> None:
    """A bound unit with no replacement curve is a failure, not a skip."""
    with pytest.raises(BundleIntegrationError):
        replace_treated_curves(
            existing=[],
            replacement=[],
            bindings=(AuCurveBinding(au_id=1, feature_id=2, treated_curve_id=3),),
        )


def test_an_unusable_replacement_curve_is_an_error() -> None:
    """An all-zero or degenerate replacement curve is a failure."""
    with pytest.raises(BundleIntegrationError):
        replace_treated_curves(
            existing=[],
            replacement=_points(3, (0.0, 0.0, 0.0)),
            bindings=(AuCurveBinding(au_id=1, feature_id=2, treated_curve_id=3),),
        )


def test_curve_points_round_trip(tmp_path: Path) -> None:
    """The reader and writer preserve curve points."""
    path = tmp_path / "curve_points_table.csv"
    write_curve_points(path, _points(7, (0.0, 1.5, 3.25)))
    points = read_curve_points(path)
    assert [(point.curve_id, point.x, point.y) for point in points] == [
        (7, 0.0, 0.0),
        (7, 50.0, 1.5),
        (7, 100.0, 3.25),
    ]


def test_curve_points_round_trip_keeps_precision(tmp_path: Path) -> None:
    """A long-precision value survives the writer unchanged."""
    path = tmp_path / "curve_points_table.csv"
    write_curve_points(path, [CurvePoint(1, 0.0, 1234.567890123), CurvePoint(1, 10.0, 0.1)])
    points = read_curve_points(path)
    assert points[0].y == 1234.567890123


def test_read_curve_points_requires_its_columns(tmp_path: Path) -> None:
    """A table without curve columns is an error."""
    path = tmp_path / "curve_points_table.csv"
    path.write_text("curve_id\n1\n", encoding="utf-8")
    with pytest.raises(BundleIntegrationError):
        read_curve_points(path)


def test_bundle_points_by_curve_groups_and_sorts() -> None:
    """Points are grouped by curve and sorted by age."""
    grouped = bundle_points_by_curve(
        [CurvePoint(2, 50.0, 1.0), CurvePoint(1, 50.0, 2.0), CurvePoint(1, 0.0, 0.0)]
    )
    assert list(grouped) == [1, 2]
    assert [point.x for point in grouped[1]] == [0.0, 50.0]
