"""Tests for building a BatchTIPSY input table."""

from __future__ import annotations

from pathlib import Path

import pytest

from fresh_tipsy.btc import (
    BtcInputError,
    SiteIndexCandidate,
    SiteIndexError,
    VriSpecies,
    prepare_btc_input,
    read_btc_input,
    write_btc_input,
)

_SPECIES_TABLE = "\n".join(
    [
        "'Code\tName\tLatin\tCategory\tCommon\tDecid\tNC\tC-HT\tC-VOL\tI-HT\tI-VOL",
        "B\tFir (Balsam)\tAbies\tnative conifers\t\t\t\tBA\tHWC\tBL\tSW",
        "S\tSpruce\tPicea\tnative conifers\t\t\t\tSS\tSS\tSW\tSW",
        "Sx\tspruce hybrid\tPicea cross\tnative conifers\t1\t\t\tSS\tSS\tSW\tSW",
    ]
)
_FIELDS = (
    "feature_id",
    "bec_zone",
    "planted_species1",
    "planted_density1",
    "genetic_worth1",
    "bl_si",
    "sx_si",
)


class _Context:
    """A caller-supplied view of two analysis units."""

    def __init__(self, *, priced: frozenset[str], stands: tuple[str, ...] = ()) -> None:
        self._priced = priced
        self._stands = stands

    def zone(self, feature_id: int) -> str:
        """Return the unit's BEC zone."""

        return "ESSF"

    def stand_species(self, feature_id: int) -> tuple[str, ...]:
        """Return the unit's stand species, most frequent first."""

        return self._stands

    def priced_species(self, feature_id: int) -> frozenset[str]:
        """Return the species the unit can price."""

        return self._priced

    def site_index_candidates(
        self, feature_id: int, species: str
    ) -> tuple[SiteIndexCandidate, ...]:
        """Return the unit's site-index sources for one species."""

        return (
            SiteIndexCandidate(source="site productivity raster", value=None),
            SiteIndexCandidate(source="inventory site index", value=15.9, stands=640),
        )


def _table(tmp_path: Path) -> dict[str, VriSpecies]:
    path = tmp_path / "vriSpecies.txt"
    path.write_text(_SPECIES_TABLE, encoding="utf-8")
    from fresh_tipsy.btc import read_vri_species

    return read_vri_species(path)


def _row(**overrides: str) -> dict[str, str]:
    row = {
        "feature_id": "21003",
        "bec_zone": "ESSF",
        "planted_species1": "B",
        "planted_density1": "1200.0",
        "genetic_worth1": "",
        "bl_si": "0",
        "sx_si": "",
    }
    row.update(overrides)
    return row


def test_a_group_code_is_remapped_and_priced(tmp_path: Path) -> None:
    """A fir group becomes a template species with a real site index."""
    rows, report = prepare_btc_input(
        [_row()],
        fieldnames=_FIELDS,
        species_table=_table(tmp_path),
        context=_Context(priced=frozenset({"BL"})),
    )
    assert rows[0]["planted_species1"] == "Bl"
    assert rows[0]["bl_si"] == "15.9"
    assert rows[0]["planted_density1"] == "1200"
    assert rows[0]["genetic_worth1"] == "0.0"
    assert [resolution.mapped_code for resolution in report.remapped] == ["Bl"]
    assert report.site_index_fills[0].source == "inventory site index"
    assert report.as_dict()["site_index_fills"] == [
        {
            "feature_id": 21003,
            "species": "Bl",
            "column": "bl_si",
            "value": 15.9,
            "source": "inventory site index",
            "stands": 640,
        }
    ]


def test_an_existing_site_index_is_kept(tmp_path: Path) -> None:
    """A row that already carries a site index is not repriced."""
    rows, report = prepare_btc_input(
        [_row(planted_species1="Bl", bl_si="15.5")],
        fieldnames=_FIELDS,
        species_table=_table(tmp_path),
        context=_Context(priced=frozenset({"BL"})),
    )
    assert rows[0]["bl_si"] == "15.5"
    assert report.remapped == ()
    assert report.site_index_fills == ()


def test_the_stands_decide_when_the_table_species_cannot_be_priced(tmp_path: Path) -> None:
    """A spruce group with no white-spruce index follows the unit's stands."""
    rows, _report = prepare_btc_input(
        [_row(planted_species1="S", bec_zone="ICH")],
        fieldnames=("feature_id", "bec_zone", "planted_species1", "planted_density1", "sx_si"),
        species_table=_table(tmp_path),
        context=_Context(priced=frozenset({"SX"}), stands=("S", "SX")),
    )
    assert rows[0]["planted_species1"] == "Sx"


def test_a_row_without_species_is_an_error(tmp_path: Path) -> None:
    """A row with no species cannot be priced and is not emitted."""
    with pytest.raises(BtcInputError):
        prepare_btc_input(
            [_row(planted_species1="")],
            fieldnames=_FIELDS,
            species_table=_table(tmp_path),
            context=_Context(priced=frozenset({"BL"})),
        )


def test_a_row_without_any_site_index_is_an_error(tmp_path: Path) -> None:
    """A unit no source can price raises instead of being skipped."""

    class _Unpriced(_Context):
        def site_index_candidates(
            self, feature_id: int, species: str
        ) -> tuple[SiteIndexCandidate, ...]:
            return (SiteIndexCandidate(source="raster", value=None),)

    with pytest.raises(SiteIndexError):
        prepare_btc_input(
            [_row(planted_species1="Bl")],
            fieldnames=_FIELDS,
            species_table=_table(tmp_path),
            context=_Unpriced(priced=frozenset({"BL"})),
        )


def test_a_non_numeric_feature_id_is_an_error(tmp_path: Path) -> None:
    """A row without a numeric feature identifier cannot be priced."""
    with pytest.raises(BtcInputError):
        prepare_btc_input(
            [_row(feature_id="")],
            fieldnames=_FIELDS,
            species_table=_table(tmp_path),
            context=_Context(priced=frozenset({"BL"})),
        )


def test_read_and_write_round_trip(tmp_path: Path) -> None:
    """The reader and writer preserve columns and rows."""
    path = tmp_path / "03_input.csv"
    write_btc_input(path, _FIELDS, [_row()])
    fieldnames, rows = read_btc_input(path)
    assert fieldnames == _FIELDS
    assert rows[0]["planted_species1"] == "B"


def test_read_rejects_a_table_without_a_feature_id(tmp_path: Path) -> None:
    """A table without a feature identifier is not a BatchTIPSY input."""
    path = tmp_path / "bad.csv"
    path.write_text("bec_zone\nESSF\n", encoding="utf-8")
    with pytest.raises(BtcInputError):
        read_btc_input(path)


def test_read_rejects_an_empty_table(tmp_path: Path) -> None:
    """A file with no header row is not a BatchTIPSY input."""
    path = tmp_path / "empty.csv"
    path.write_text("", encoding="utf-8")
    with pytest.raises(BtcInputError):
        read_btc_input(path)
