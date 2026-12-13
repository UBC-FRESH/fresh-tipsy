# ADR 0005: Own the BatchTIPSY lane rules in the package

Status: proposed
Date: 2026-12-12
Issues: TBD

## Context

A BatchTIPSY handoff fails silently in three ways: a species code the input
template does not define leaves the row with an all-zero site index and the
model rejects it; reading only the coniferous volume column compiles an
all-zero curve for deciduous units; and a rejected row compiles as a one-point
curve. Each failure reaches the compiled dataset as a track with no yield, and
the optimizer then prices that track as met.

Every caller that re-derived these rules wrote its own version and each version
skipped the units it could not price. The details belong in one tested place.

## Decision

`fresh_tipsy.btc` owns the lane rules and exposes them as functions:

- `resolve_species` maps a raw VRI code to a template species, in a fixed order,
  and raises when no template species exists.
- `resolve_site_index` returns the first source that carries a positive, finite
  value, with its source and stand count, and raises when no source can price
  the unit.
- `prepare_btc_input` rewrites a raw table into one the model accepts and
  refuses a row it cannot price.
- `merchantable_volume` sums coniferous and deciduous volume;
  `validate_btc_output` rejects a run with error rows or a feature without a
  curve; `curve_is_usable` rejects degenerate and all-zero curves.
- `replace_treated_curves` refuses a missing, empty, degenerate, or all-zero
  replacement.

Callers supply data through the `AnalysisUnitContext` protocol - zones, stand
species, priced species, and site-index candidates - so the package stays free
of raster and dataframe dependencies while the rules stay in one place.

The lane is also published as a FreshForge provider
(`fresh_tipsy.integrations.freshforge`) with the workflow document
`workflows/btc_lane.yaml`, so a caller runs a known-good sequence instead of
re-deriving it.

## Consequences

Easier:

- one tested implementation of the rules, with unit and contract tests;
- a caller cannot silently skip a unit, because every path raises;
- provenance travels with every value: species reason, site-index source, and
  stand count.

Harder:

- callers must implement the protocol and supply site-index candidates;
- a handoff that used to "work" by dropping units now fails until the input is
  fixed.

## Alternatives considered

- Keep the rules in each caller. Rejected: three callers already wrote three
  versions, and each one skipped units it could not price.
- Let the package read rasters and dataframes directly. Rejected: it would add
  heavy dependencies to a package that is deliberately standard-library only.
- Fall back to the base curve when a unit cannot be priced. Rejected: that is
  the silent skip this decision exists to remove.
