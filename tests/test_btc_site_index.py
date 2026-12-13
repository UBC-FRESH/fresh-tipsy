"""Tests for the site-index source rule."""

from __future__ import annotations

import pytest

from fresh_tipsy.btc import (
    SiteIndexCandidate,
    SiteIndexError,
    resolve_site_index,
)


def test_the_first_usable_source_wins() -> None:
    """Sources are tried in order and the first positive value is used."""
    value = resolve_site_index(
        (
            SiteIndexCandidate(source="raster", value=None, stands=0),
            SiteIndexCandidate(source="inventory", value=18.4, stands=120),
            SiteIndexCandidate(source="parameters", value=99.0, stands=0),
        )
    )
    assert value.value == 18.4
    assert value.source == "inventory"
    assert value.stands == 120
    assert value.as_dict()["source"] == "inventory"


def test_unusable_values_are_skipped() -> None:
    """Zero, negative, and non-finite values never price a unit."""
    value = resolve_site_index(
        (
            SiteIndexCandidate(source="zero", value=0.0),
            SiteIndexCandidate(source="negative", value=-3.0),
            SiteIndexCandidate(source="nan", value=float("nan")),
            SiteIndexCandidate(source="parameters", value=12.5),
        )
    )
    assert value.source == "parameters"


def test_no_source_is_an_error() -> None:
    """A unit no source can price raises instead of being skipped."""
    with pytest.raises(SiteIndexError):
        resolve_site_index((SiteIndexCandidate(source="raster", value=None),))
    with pytest.raises(SiteIndexError):
        resolve_site_index(())


def test_candidate_record_is_json_ready() -> None:
    """A candidate exposes its source, value, and stand count."""
    candidate = SiteIndexCandidate(source="raster", value=15.5, stands=42)
    assert candidate.as_dict() == {"source": "raster", "value": 15.5, "stands": 42}
