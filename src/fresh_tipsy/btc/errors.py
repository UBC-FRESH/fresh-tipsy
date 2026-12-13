"""Errors raised by the BatchTIPSY input/output lane."""

from __future__ import annotations


class BtcError(RuntimeError):
    """Base class for every BatchTIPSY lane failure."""


class SpeciesResolutionError(BtcError):
    """Raised when a raw species code cannot be mapped to a template species."""


class SiteIndexError(BtcError):
    """Raised when no site-index source can price an analysis unit."""


class BtcInputError(BtcError):
    """Raised when a BatchTIPSY input table is unusable."""


class BtcOutputError(BtcError):
    """Raised when a BatchTIPSY output table is unusable."""


class BundleIntegrationError(BtcError):
    """Raised when treated curves cannot be integrated into a bundle."""
