"""Site-index sources for a BatchTIPSY analysis unit.

A site index can come from several places: the Provincial Site Productivity
raster over the unit's stands, the inventory site index of those stands, or the
lane's own parameter table. This module fixes the order and refuses to invent a
value: the first source that carries a positive, finite site index wins, and a
unit with no source raises :class:`SiteIndexError`.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from fresh_tipsy.btc.errors import SiteIndexError


@dataclass(frozen=True)
class SiteIndexCandidate:
    """One source's site index for an analysis unit.

    Parameters
    ----------
    source : str
        Human-readable source name, recorded in the lane report.
    value : float or None
        Site index, or ``None`` when the source has no value for the unit.
    stands : int
        Number of stands the value was computed from.
    """

    source: str
    value: float | None
    stands: int = 0

    def as_dict(self) -> dict[str, object]:
        """Return a JSON-ready record of the candidate.

        Returns
        -------
        dict of str to object
            The source, value, and stand count.
        """
        return {"source": self.source, "value": self.value, "stands": self.stands}


@dataclass(frozen=True)
class SiteIndexValue:
    """The site index chosen for an analysis unit.

    Parameters
    ----------
    value : float
        Site index in metres at breast-height age 50.
    source : str
        Source the value came from.
    stands : int
        Number of stands the value was computed from.
    """

    value: float
    source: str
    stands: int

    def as_dict(self) -> dict[str, object]:
        """Return a JSON-ready record of the value.

        Returns
        -------
        dict of str to object
            The value, its source, and the stand count.
        """
        return {"value": self.value, "source": self.source, "stands": self.stands}


def resolve_site_index(candidates: Sequence[SiteIndexCandidate]) -> SiteIndexValue:
    """Return the first candidate that carries a usable site index.

    Parameters
    ----------
    candidates : sequence of SiteIndexCandidate
        Sources in priority order.

    Returns
    -------
    SiteIndexValue
        The first candidate with a positive, finite value.

    Raises
    ------
    SiteIndexError
        If no candidate carries a usable value.
    """
    for candidate in candidates:
        value = candidate.value
        if value is None:
            continue
        if not math.isfinite(value) or value <= 0:
            continue
        return SiteIndexValue(value=value, source=candidate.source, stands=candidate.stands)
    sources = ", ".join(candidate.source for candidate in candidates) or "none"
    raise SiteIndexError(f"no site-index source priced this unit (tried: {sources})")
