"""VRI species codes and the BatchTIPSY input template's species vocabulary.

BatchTIPSY reads a ``03_input`` table whose species slots must hold codes the
template defines. Every code has a matching ``<code>_si`` site-index column, and
the model refuses any other code with ``No Provincial Site Productivity``. VRI
data also carries genus-level group codes (``B``, ``H``, ``S``, ``Ac``, ``Mb``);
the install's ``vriSpecies.txt`` maps each of those to the TIPSY species used
for height and volume in the coastal and interior variants.

This module owns that mapping rule. It never guesses: a code that cannot be
resolved to a template species raises :class:`SpeciesResolutionError`.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from fresh_tipsy.btc.errors import SpeciesResolutionError

COASTAL_ZONES: frozenset[str] = frozenset({"CWH", "MH", "CDF"})
"""BEC zones whose TIPSY species come from the coastal columns."""

_ZONE_COLUMNS: dict[str, tuple[str, str]] = {
    "coastal": ("coastal_height", "coastal_volume"),
    "interior": ("interior_height", "interior_volume"),
}


@dataclass(frozen=True)
class VriSpecies:
    """One row of the install's ``vriSpecies.txt`` table.

    Parameters
    ----------
    code : str
        VRI species code as written in the table.
    name : str
        Common name.
    latin : str
        Scientific name.
    category : str
        Table category, for example ``native conifers``.
    common : bool
        Whether the species is a common commercial species.
    deciduous : bool
        Whether the species is deciduous.
    non_commercial : bool
        Whether the species is non-commercial.
    coastal_height : str
        TIPSY species used for coastal height curves.
    coastal_volume : str
        TIPSY species used for coastal volume curves.
    interior_height : str
        TIPSY species used for interior height curves.
    interior_volume : str
        TIPSY species used for interior volume curves.
    """

    code: str
    name: str
    latin: str
    category: str
    common: bool
    deciduous: bool
    non_commercial: bool
    coastal_height: str
    coastal_volume: str
    interior_height: str
    interior_volume: str

    def as_dict(self) -> dict[str, object]:
        """Return a JSON-ready record of the species row.

        Returns
        -------
        dict of str to object
            Every field of the row.
        """
        return {
            "code": self.code,
            "name": self.name,
            "latin": self.latin,
            "category": self.category,
            "common": self.common,
            "deciduous": self.deciduous,
            "non_commercial": self.non_commercial,
            "coastal_height": self.coastal_height,
            "coastal_volume": self.coastal_volume,
            "interior_height": self.interior_height,
            "interior_volume": self.interior_volume,
        }


@dataclass(frozen=True)
class SpeciesResolution:
    """The template species chosen for one raw code.

    Parameters
    ----------
    raw_code : str
        Code as written in the raw input.
    mapped_code : str
        Template species code to write into the input.
    reason : str
        Why this code was chosen.
    """

    raw_code: str
    mapped_code: str
    reason: str

    def as_dict(self) -> dict[str, object]:
        """Return a JSON-ready record of the resolution.

        Returns
        -------
        dict of str to object
            The raw code, the mapped code, and the reason.
        """
        return {
            "raw_code": self.raw_code,
            "mapped_code": self.mapped_code,
            "reason": self.reason,
        }


def _flag(value: str) -> bool:
    """Return whether a ``vriSpecies.txt`` flag column is set."""
    return value.strip() not in ("", "0")


def read_vri_species(path: str | Path) -> dict[str, VriSpecies]:
    """Read the install's ``vriSpecies.txt`` table.

    Parameters
    ----------
    path : str or pathlib.Path
        Path to the tab-separated species table.

    Returns
    -------
    dict of str to VriSpecies
        Species rows keyed by their code.

    Raises
    ------
    SpeciesResolutionError
        If a row does not carry the eleven expected columns.
    """
    lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    table: dict[str, VriSpecies] = {}
    for line in lines[1:]:
        if not line.strip():
            continue
        parts = line.rstrip("\n").split("\t")
        if len(parts) < 11:
            raise SpeciesResolutionError(
                f"{Path(path).name}: expected 11 columns, found {len(parts)} in {line[:60]!r}"
            )
        code = parts[0].strip().strip("'")
        table[code] = VriSpecies(
            code=code,
            name=parts[1].strip(),
            latin=parts[2].strip(),
            category=parts[3].strip(),
            common=_flag(parts[4]),
            deciduous=_flag(parts[5]),
            non_commercial=_flag(parts[6]),
            coastal_height=parts[7].strip(),
            coastal_volume=parts[8].strip(),
            interior_height=parts[9].strip(),
            interior_volume=parts[10].strip(),
        )
    return table


def template_species(fieldnames: Sequence[str]) -> frozenset[str]:
    """Return the species a BatchTIPSY input template defines.

    Parameters
    ----------
    fieldnames : sequence of str
        Column names of a ``03_input`` table.

    Returns
    -------
    frozenset of str
        Upper-case species prefixes that own a ``<species>_si`` column.
    """
    return frozenset(str(name)[:-3].upper() for name in fieldnames if str(name).endswith("_si"))


def canonical_code(code: str) -> str:
    """Return the template's spelling of a species code.

    Parameters
    ----------
    code : str
        Species code in any case, for example ``HWC`` or ``bl``.

    Returns
    -------
    str
        The code with a capital first letter and lower-case remainder.
    """
    stripped = code.strip()
    return stripped[:1].upper() + stripped[1:].lower()


def _table_candidates(row: VriSpecies, zone: str) -> tuple[tuple[str, str], ...]:
    """Return the table's TIPSY species for one zone, height column first."""
    columns = _ZONE_COLUMNS["coastal" if zone.strip().upper() in COASTAL_ZONES else "interior"]
    return tuple((getattr(row, column), column) for column in columns)


def resolve_species(
    raw_code: str,
    *,
    zone: str,
    template: frozenset[str],
    table: Mapping[str, VriSpecies],
    priced: frozenset[str] = frozenset(),
    stand_species: Sequence[str] = (),
) -> SpeciesResolution:
    """Resolve one raw species code to a BatchTIPSY template species.

    The rule is fixed and ordered:

    1. a code the template already defines is kept;
    2. the VRI table's species for the row's zone, height column first, provided
       the analysis unit has a site index for it;
    3. the analysis unit's own stands, most frequent first, provided the template
       knows the species and the unit has a site index for it;
    4. the VRI table's species for the zone even when the unit has no site index
       for it, so the caller can price it from another source.

    Parameters
    ----------
    raw_code : str
        Code as written in the raw input.
    zone : str
        BEC zone of the row, used to pick coastal or interior species.
    template : frozenset of str
        Species the template defines, from :func:`template_species`.
    table : mapping of str to VriSpecies
        Rows of the install's species table.
    priced : frozenset of str
        Species prefixes the analysis unit has a site index for.
    stand_species : sequence of str
        Species codes of the analysis unit's stands, most frequent first.

    Returns
    -------
    SpeciesResolution
        The chosen template species and the reason it was chosen.

    Raises
    ------
    SpeciesResolutionError
        If no template species can be resolved for the code.
    """
    raw = raw_code.strip()
    if raw[:2].upper() in template:
        return SpeciesResolution(
            raw_code=raw, mapped_code=canonical_code(raw), reason="template code"
        )

    row = table.get(raw) or table.get(canonical_code(raw)) or table.get(raw.upper())
    if row is None:
        raise SpeciesResolutionError(f"no VRI species row for code {raw!r}")

    fallback: SpeciesResolution | None = None
    for candidate, column in _table_candidates(row, zone):
        species = candidate.strip()
        if not species or species.upper() == "NC":
            continue
        if species[:2].upper() not in template:
            continue
        resolution = SpeciesResolution(
            raw_code=raw,
            mapped_code=canonical_code(species),
            reason=f"VRI table {column}",
        )
        if species[:2].upper() in priced:
            return resolution
        if fallback is None:
            fallback = resolution

    for stand_code in stand_species:
        stand_row = table.get(stand_code) or table.get(canonical_code(stand_code))
        candidates: list[tuple[str, str]] = [(stand_code, "stand species")]
        if stand_row is not None:
            candidates.extend(
                (value.strip(), column) for value, column in _table_candidates(stand_row, zone)
            )
        for candidate, column in candidates:
            if not candidate or candidate.upper() == "NC":
                continue
            if candidate[:2].upper() in template and candidate[:2].upper() in priced:
                return SpeciesResolution(
                    raw_code=raw,
                    mapped_code=canonical_code(candidate),
                    reason=f"stand species {stand_code} ({column})",
                )

    if fallback is not None:
        return SpeciesResolution(
            raw_code=fallback.raw_code,
            mapped_code=fallback.mapped_code,
            reason=f"{fallback.reason}; no priced species for this unit",
        )
    raise SpeciesResolutionError(
        f"code {raw!r} in zone {zone!r} has no template species "
        f"(table offers {row.coastal_height}/{row.coastal_volume}/"
        f"{row.interior_height}/{row.interior_volume})"
    )
