"""Tests for the BatchTIPSY species-code rules."""

from __future__ import annotations

from pathlib import Path

import pytest

from fresh_tipsy.btc import (
    SpeciesResolutionError,
    VriSpecies,
    canonical_code,
    read_vri_species,
    resolve_species,
    template_species,
)

_SPECIES_TABLE = "\n".join(
    [
        "'Code\tName\tLatin\tCategory\tCommon\tDecid\tNC\tC-HT\tC-VOL\tI-HT\tI-VOL",
        "Ac\tpoplar\tPopulus balsamifera\tnative hardwoods\t\t1\t\tACB\tAT\tACB\tAT",
        "B\tFir (Balsam)\tAbies\tnative conifers\t\t\t\tBA\tHWC\tBL\tSW",
        "H\tHemlock\tTsuga\tnative conifers\t\t\t\tHWC\tHWC\tHWI\tHWI",
        "Mb\tbigleaf maple\tAcer macrophyllum\tnative hardwoods\t1\t1\t\tDR\tDR\tDR\tDR",
        "S\tSpruce\tPicea\tnative conifers\t\t\t\tSS\tSS\tSW\tSW",
        "Sx\tspruce hybrid\tPicea cross\tnative conifers\t1\t\t\tSS\tSS\tSW\tSW",
    ]
)
_TEMPLATE = frozenset({"AT", "BA", "BL", "CW", "DR", "FD", "HM", "HW", "PL", "SS", "SW", "SX"})


def _table(tmp_path: Path) -> dict[str, VriSpecies]:
    path = tmp_path / "vriSpecies.txt"
    path.write_text(_SPECIES_TABLE, encoding="utf-8")
    return read_vri_species(path)


def test_read_vri_species_parses_flags_and_codes(tmp_path: Path) -> None:
    """The table reader keeps codes, flags, and both zone columns."""
    table = _table(tmp_path)
    maple = table["Mb"]
    assert maple.name == "bigleaf maple"
    assert maple.deciduous is True
    assert maple.common is True
    assert maple.interior_height == "DR"
    assert table["B"].coastal_height == "BA"
    assert maple.as_dict()["code"] == "Mb"


def test_read_vri_species_rejects_a_short_row(tmp_path: Path) -> None:
    """A row without the eleven columns is an error, not a silent skip."""
    path = tmp_path / "vriSpecies.txt"
    path.write_text("'Code\tName\nB\tFir\n", encoding="utf-8")
    with pytest.raises(SpeciesResolutionError):
        read_vri_species(path)


def test_template_species_reads_the_site_index_columns() -> None:
    """Every ``<species>_si`` column defines a template species."""
    assert template_species(["feature_id", "hw_si", "sx_si", "oaf1"]) == frozenset({"HW", "SX"})


def test_canonical_code_matches_the_template_spelling() -> None:
    """Codes are written with a capital first letter and lower-case remainder."""
    assert canonical_code("HWC") == "Hwc"
    assert canonical_code(" bl ") == "Bl"


def test_a_template_code_is_kept(tmp_path: Path) -> None:
    """A code the template already defines is not rewritten."""
    resolution = resolve_species("Bl", zone="ESSF", template=_TEMPLATE, table=_table(tmp_path))
    assert resolution.mapped_code == "Bl"
    assert resolution.reason == "template code"
    assert resolution.as_dict()["raw_code"] == "Bl"


def test_the_table_species_is_used_when_the_unit_can_price_it(tmp_path: Path) -> None:
    """An interior fir group resolves to the table's interior height species."""
    resolution = resolve_species(
        "B",
        zone="ESSF",
        template=_TEMPLATE,
        table=_table(tmp_path),
        priced=frozenset({"BL"}),
    )
    assert resolution.mapped_code == "Bl"
    assert resolution.reason == "VRI table interior_height"


def test_the_coastal_column_is_used_in_a_coastal_zone(tmp_path: Path) -> None:
    """A coastal hemlock group resolves to the coastal variant."""
    resolution = resolve_species(
        "H",
        zone="CWH",
        template=_TEMPLATE,
        table=_table(tmp_path),
        priced=frozenset({"HW"}),
    )
    assert resolution.mapped_code == "Hwc"
    assert resolution.reason == "VRI table coastal_height"


def test_the_volume_column_is_used_when_the_height_species_is_not_a_template_code(
    tmp_path: Path,
) -> None:
    """A poplar group falls through to the volume column's aspen code."""
    resolution = resolve_species(
        "Ac",
        zone="ICH",
        template=_TEMPLATE,
        table=_table(tmp_path),
        priced=frozenset({"AT"}),
    )
    assert resolution.mapped_code == "At"
    assert resolution.reason == "VRI table interior_volume"


def test_the_units_stands_decide_when_the_table_species_cannot_be_priced(tmp_path: Path) -> None:
    """A spruce group with no white-spruce site index follows the stands."""
    resolution = resolve_species(
        "S",
        zone="ICH",
        template=_TEMPLATE,
        table=_table(tmp_path),
        priced=frozenset({"SX"}),
        stand_species=("S", "SW", "SX"),
    )
    assert resolution.mapped_code == "Sx"
    assert "stand species SX" in resolution.reason


def test_an_unpriced_table_species_is_still_returned(tmp_path: Path) -> None:
    """The table's species survives so another source can price it."""
    resolution = resolve_species(
        "Mb",
        zone="CWH",
        template=_TEMPLATE,
        table=_table(tmp_path),
        priced=frozenset(),
    )
    assert resolution.mapped_code == "Dr"
    assert "no priced species" in resolution.reason


def test_an_unknown_code_is_an_error(tmp_path: Path) -> None:
    """A code the species table does not carry cannot be resolved."""
    with pytest.raises(SpeciesResolutionError):
        resolve_species("Zz", zone="ICH", template=_TEMPLATE, table=_table(tmp_path))


def test_a_group_without_any_template_species_is_an_error(tmp_path: Path) -> None:
    """A group whose table species are all outside the template cannot be priced."""
    table = _table(tmp_path)
    with pytest.raises(SpeciesResolutionError):
        resolve_species(
            "B",
            zone="ESSF",
            template=frozenset({"PL"}),
            table=table,
            priced=frozenset({"PL"}),
        )
