"""Build a BatchTIPSY ``03_input`` table that the model will accept.

The raw table is written from VRI data and carries genus-level species codes and
all-zero site-index columns for the units those codes cannot price. This module
rewrites it into a table the model accepts, and refuses to emit anything it
cannot price: every species slot must hold a template species, every row must
carry a positive site index, and densities must be integers.
"""

from __future__ import annotations

import csv
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from fresh_tipsy.btc.errors import BtcInputError
from fresh_tipsy.btc.site_index import SiteIndexCandidate, resolve_site_index
from fresh_tipsy.btc.species import (
    SpeciesResolution,
    VriSpecies,
    canonical_code,
    resolve_species,
    template_species,
)

SPECIES_SLOTS: tuple[str, ...] = (
    *(f"planted_species{index}" for index in range(1, 6)),
    *(f"natural_species{index}" for index in range(1, 6)),
)
"""Species columns of a BatchTIPSY input row, in order."""


class AnalysisUnitContext(Protocol):
    """What a caller can say about one analysis unit.

    The package owns the rules; the caller owns the data. A caller implements
    this protocol over its own stands, raster, and parameter table.
    """

    def zone(self, feature_id: int) -> str:
        """Return the BEC zone of the unit's input row."""

    def stand_species(self, feature_id: int) -> tuple[str, ...]:
        """Return the unit's stand species codes, most frequent first."""

    def priced_species(self, feature_id: int) -> frozenset[str]:
        """Return the species prefixes the unit has a site index for."""

    def site_index_candidates(
        self, feature_id: int, species: str
    ) -> tuple[SiteIndexCandidate, ...]:
        """Return the unit's site-index sources for one species, in priority order."""


@dataclass(frozen=True)
class SiteIndexFill:
    """One site index written into the input.

    Parameters
    ----------
    feature_id : int
        Input row identifier.
    species : str
        Template species the value prices.
    column : str
        Site-index column the value was written to.
    value : float
        Site index in metres at breast-height age 50.
    source : str
        Source the value came from.
    stands : int
        Number of stands the value was computed from.
    """

    feature_id: int
    species: str
    column: str
    value: float
    source: str
    stands: int

    def as_dict(self) -> dict[str, object]:
        """Return a JSON-ready record of the fill.

        Returns
        -------
        dict of str to object
            Every field of the fill.
        """
        return {
            "feature_id": self.feature_id,
            "species": self.species,
            "column": self.column,
            "value": self.value,
            "source": self.source,
            "stands": self.stands,
        }


@dataclass(frozen=True)
class InputReport:
    """What :func:`prepare_btc_input` changed.

    Parameters
    ----------
    remapped : tuple of SpeciesResolution
        Species codes rewritten to template codes.
    site_index_fills : tuple of SiteIndexFill
        Site indices written into the table.
    """

    remapped: tuple[SpeciesResolution, ...]
    site_index_fills: tuple[SiteIndexFill, ...]

    def as_dict(self) -> dict[str, object]:
        """Return a JSON-ready record of the report.

        Returns
        -------
        dict of str to object
            The remapped codes and the site-index fills.
        """
        return {
            "remapped": [resolution.as_dict() for resolution in self.remapped],
            "site_index_fills": [fill.as_dict() for fill in self.site_index_fills],
        }


def read_btc_input(path: str | Path) -> tuple[tuple[str, ...], list[dict[str, str]]]:
    """Read a BatchTIPSY input table.

    Parameters
    ----------
    path : str or pathlib.Path
        Path to the CSV table.

    Returns
    -------
    tuple of (tuple of str, list of dict of str to str)
        The column names and the rows.

    Raises
    ------
    BtcInputError
        If the table has no header or no ``feature_id`` column.
    """
    with Path(path).open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        fieldnames = tuple(reader.fieldnames or ())
        rows = [dict(row) for row in reader]
    if not fieldnames:
        raise BtcInputError(f"{Path(path).name}: no header row")
    if "feature_id" not in fieldnames:
        raise BtcInputError(f"{Path(path).name}: no feature_id column")
    return fieldnames, rows


def write_btc_input(
    path: str | Path, fieldnames: Sequence[str], rows: Sequence[Mapping[str, str]]
) -> None:
    """Write a BatchTIPSY input table.

    Parameters
    ----------
    path : str or pathlib.Path
        Destination CSV path.
    fieldnames : sequence of str
        Column names, in order.
    rows : sequence of mapping of str to str
        Rows to write.
    """
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(fieldnames))
        writer.writeheader()
        for row in rows:
            writer.writerow({name: row.get(name, "") for name in fieldnames})


def _feature_id(row: Mapping[str, str]) -> int:
    """Return the integer feature identifier of a row."""
    try:
        return int(float(str(row.get("feature_id", "")).strip()))
    except ValueError as error:
        raise BtcInputError(f"row has no numeric feature_id: {row.get('feature_id')!r}") from error


def _positive(value: str | None) -> bool:
    """Return whether a site-index cell holds a positive, finite number."""
    if value is None:
        return False
    text = str(value).strip()
    if not text:
        return False
    try:
        number = float(text)
    except ValueError:
        return False
    return math.isfinite(number) and number > 0


def prepare_btc_input(
    rows: Sequence[Mapping[str, str]],
    *,
    fieldnames: Sequence[str],
    species_table: Mapping[str, VriSpecies],
    context: AnalysisUnitContext,
) -> tuple[list[dict[str, str]], InputReport]:
    """Rewrite a raw input table into one BatchTIPSY will accept.

    Parameters
    ----------
    rows : sequence of mapping of str to str
        Raw input rows.
    fieldnames : sequence of str
        Column names of the table.
    species_table : mapping of str to VriSpecies
        Rows of the install's species table.
    context : AnalysisUnitContext
        Caller-supplied data about each analysis unit.

    Returns
    -------
    tuple of (list of dict of str to str, InputReport)
        The prepared rows and a report of what changed.

    Raises
    ------
    BtcInputError
        If a species has no site-index column, if a row has no species, or if a
        row still has no site index after every source was tried.
    """
    template = template_species(fieldnames)
    si_columns = {
        str(name)[:-3].lower(): str(name) for name in fieldnames if str(name).endswith("_si")
    }
    prepared: list[dict[str, str]] = []
    remapped: list[SpeciesResolution] = []
    fills: list[SiteIndexFill] = []

    for raw_row in rows:
        row = {str(name): str(raw_row.get(name, "") or "") for name in fieldnames}
        feature_id = _feature_id(row)
        zone = context.zone(feature_id)
        priced = context.priced_species(feature_id)
        stands = context.stand_species(feature_id)

        codes: list[str] = []
        for slot in SPECIES_SLOTS:
            raw_code = row.get(slot, "").strip()
            if not raw_code:
                continue
            resolution = resolve_species(
                raw_code,
                zone=zone,
                template=template,
                table=species_table,
                priced=priced,
                stand_species=stands,
            )
            if resolution.mapped_code != canonical_code(raw_code):
                remapped.append(resolution)
            row[slot] = resolution.mapped_code
            codes.append(resolution.mapped_code)
            # A resolved species always owns a column: the template is read from
            # the same field names.
            column = si_columns[resolution.mapped_code[:2].lower()]
            if not _positive(row.get(column)):
                value = resolve_site_index(
                    context.site_index_candidates(feature_id, resolution.mapped_code)
                )
                row[column] = f"{value.value:.1f}"
                fills.append(
                    SiteIndexFill(
                        feature_id=feature_id,
                        species=resolution.mapped_code,
                        column=column,
                        value=value.value,
                        source=value.source,
                        stands=value.stands,
                    )
                )

        if not codes:
            raise BtcInputError(f"feature {feature_id}: no species in the row")

        for name in fieldnames:
            if "density" in str(name):
                row[str(name)] = str(int(float(row[str(name)] or 0)))
            elif str(name).startswith("genetic_worth"):
                row[str(name)] = f"{float(row[str(name)] or 0):.1f}"
        prepared.append(row)

    return prepared, InputReport(remapped=tuple(remapped), site_index_fills=tuple(fills))
