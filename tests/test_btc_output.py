"""Tests for reading and checking a BatchTIPSY output table."""

from __future__ import annotations

import math
from pathlib import Path

import pytest

from fresh_tipsy.btc import (
    BtcOutputError,
    CurvePoint,
    curve_is_usable,
    interpolate_curve,
    merchantable_volume,
    read_btc_output,
    treated_curve_points,
    validate_btc_output,
)

_AGES = (0, 50, 100)


def _row(feature_id: str, **values: str) -> dict[str, str]:
    row = {"feature_id": feature_id, "MVcon_0": "0", "MVdec_0": "0"}
    row.update(values)
    return row


def test_merchantable_volume_sums_coniferous_and_deciduous() -> None:
    """A deciduous unit's volume is in MVdec and is not lost."""
    row = _row("1", MVcon_50="0", MVdec_50="154.3", MVcon_100="", MVdec_100="295.0")
    volumes = merchantable_volume(row, _AGES)
    assert volumes[1] == pytest.approx(154.3)
    assert volumes[2] == pytest.approx(295.0)


def test_merchantable_volume_is_nan_without_any_value() -> None:
    """A row with neither column at an age yields nan, not zero."""
    volumes = merchantable_volume(_row("1"), _AGES)
    assert math.isnan(volumes[1])


def test_validate_accepts_a_complete_run() -> None:
    """A run with a curve for every feature passes."""
    validate_btc_output(
        [_row("1", MVcon_50="12.0", MVcon_100="40.0")],
        error_rows=(),
        ages=_AGES,
    )


def test_validate_rejects_error_rows() -> None:
    """A run that reported an error row is a failure."""
    with pytest.raises(BtcOutputError) as error:
        validate_btc_output(
            [_row("1", MVcon_50="1.0")],
            error_rows=[{"Details": "The Planted species #1 code 'B' ..."}],
            ages=_AGES,
        )
    assert "rejected 1 rows" in str(error.value)


def test_validate_rejects_an_empty_output() -> None:
    """A run that wrote no rows is a failure."""
    with pytest.raises(BtcOutputError):
        validate_btc_output([], error_rows=(), ages=_AGES)


def test_validate_rejects_a_feature_without_volume() -> None:
    """A feature with no volume at any age is a failure."""
    with pytest.raises(BtcOutputError):
        validate_btc_output([{"feature_id": "7"}], error_rows=(), ages=_AGES)


def test_treated_curve_points_maps_features_to_curves() -> None:
    """Every mapped feature contributes one point per age."""
    points = treated_curve_points(
        [_row("21003", MVcon_50="10", MVcon_100="20")],
        curve_of_feature={21003: 1221003},
        ages=_AGES,
    )
    assert [(point.curve_id, point.x, point.y) for point in points] == [
        (1221003, 0.0, 0.0),
        (1221003, 50.0, 10.0),
        (1221003, 100.0, 20.0),
    ]
    assert points[0].as_dict()["curve_id"] == 1221003


def test_treated_curve_points_requires_every_mapped_feature() -> None:
    """A mapped feature missing from the output is a failure."""
    with pytest.raises(BtcOutputError):
        treated_curve_points([_row("1", MVcon_50="1")], curve_of_feature={2: 5}, ages=_AGES)


def test_curve_is_usable_rejects_degenerate_and_zero_curves() -> None:
    """A one-point or all-zero curve cannot price a harvest."""
    assert curve_is_usable([CurvePoint(1, 0.0, 0.0)]) is False
    assert curve_is_usable([CurvePoint(1, 0.0, 0.0), CurvePoint(1, 10.0, 0.0)]) is False
    assert (
        curve_is_usable(
            [CurvePoint(1, 0.0, 0.0), CurvePoint(1, 10.0, 5.0), CurvePoint(1, 20.0, 9.0)]
        )
        is True
    )


def test_interpolate_curve_clamps_and_interpolates() -> None:
    """The curve contract is linear between points and clamped outside them."""
    points = [CurvePoint(1, 0.0, 0.0), CurvePoint(1, 10.0, 20.0)]
    assert interpolate_curve(points, [-5.0, 0.0, 5.0, 10.0, 20.0]) == (0.0, 0.0, 10.0, 20.0, 20.0)


def test_interpolate_curve_rejects_an_empty_curve() -> None:
    """A curve with no points cannot be interpolated."""
    with pytest.raises(BtcOutputError):
        interpolate_curve([], [0.0])


def test_read_btc_output_reads_rows(tmp_path: Path) -> None:
    """The reader returns rows keyed by column."""
    path = tmp_path / "04_output.csv"
    path.write_text("feature_id,MVcon_50\n1,12.5\n", encoding="utf-8")
    rows = read_btc_output(path)
    assert rows == [{"feature_id": "1", "MVcon_50": "12.5"}]
