"""The BatchTIPSY input/output lane: species codes, site indices, and curves.

This package owns the rules that make a BatchTIPSY run usable:

- every species code must be one the ``03_input`` template defines;
- every analysis unit must carry a site index from a named source;
- merchantable volume is coniferous plus deciduous;
- a run that reports an error row, or a feature without a curve, is a failure.

Nothing here skips a unit it cannot price: it raises.
"""

from __future__ import annotations

from fresh_tipsy.btc.bundle import (
    AuCurveBinding,
    bundle_points_by_curve,
    feature_curve_map,
    read_au_table,
    read_curve_points,
    replace_treated_curves,
    write_curve_points,
)
from fresh_tipsy.btc.errors import (
    BtcError,
    BtcInputError,
    BtcOutputError,
    BundleIntegrationError,
    SiteIndexError,
    SpeciesResolutionError,
)
from fresh_tipsy.btc.input import (
    SPECIES_SLOTS,
    AnalysisUnitContext,
    InputReport,
    SiteIndexFill,
    prepare_btc_input,
    read_btc_input,
    write_btc_input,
)
from fresh_tipsy.btc.output import (
    CurvePoint,
    curve_is_usable,
    interpolate_curve,
    merchantable_volume,
    read_btc_output,
    treated_curve_points,
    validate_btc_output,
)
from fresh_tipsy.btc.site_index import (
    SiteIndexCandidate,
    SiteIndexValue,
    resolve_site_index,
)
from fresh_tipsy.btc.species import (
    COASTAL_ZONES,
    SpeciesResolution,
    VriSpecies,
    canonical_code,
    read_vri_species,
    resolve_species,
    template_species,
)

__all__ = [
    "COASTAL_ZONES",
    "SPECIES_SLOTS",
    "AnalysisUnitContext",
    "AuCurveBinding",
    "BtcError",
    "BtcInputError",
    "BtcOutputError",
    "BundleIntegrationError",
    "CurvePoint",
    "InputReport",
    "SiteIndexCandidate",
    "SiteIndexError",
    "SiteIndexFill",
    "SiteIndexValue",
    "SpeciesResolution",
    "SpeciesResolutionError",
    "VriSpecies",
    "bundle_points_by_curve",
    "canonical_code",
    "curve_is_usable",
    "feature_curve_map",
    "interpolate_curve",
    "merchantable_volume",
    "prepare_btc_input",
    "read_au_table",
    "read_btc_input",
    "read_btc_output",
    "read_curve_points",
    "read_vri_species",
    "replace_treated_curves",
    "resolve_site_index",
    "resolve_species",
    "template_species",
    "treated_curve_points",
    "validate_btc_output",
    "write_btc_input",
    "write_curve_points",
]
