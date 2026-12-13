# BatchTIPSY input and output lane

Reference for `fresh_tipsy.btc`. Read this before writing a BatchTIPSY handoff.

## Why the lane exists

A BatchTIPSY run is only usable when three things hold:

1. every species slot holds a code the `03_input` template defines;
2. every analysis unit carries a site index;
3. the output is read as coniferous **plus** deciduous merchantable volume.

Each of those failed silently in the wild, and each failure compiled a track
with no yield: the optimizer priced it as met and the simulator wrote `NaN`.

## Species codes

`vriSpecies.txt` in the install maps VRI codes to the TIPSY species used for
height and volume in the coastal and interior variants. Genus-level group codes
(`B`, `H`, `S`, `Ac`, `Mb`) are VRI codes, not template codes: the template has
no `<code>_si` column for them, and BatchTIPSY refuses them with

```text
No Provincial Site Productivity
The Planted species #1 code 'B' doesn't link to a Provincial Site Productivity site index!
```

`resolve_species` therefore resolves in a fixed order: a template code is kept;
otherwise the table's species for the row's zone (height column first) when the
unit has a site index for it; otherwise the unit's own stands, most frequent
first; otherwise the table's species again so another source can price it. A
code with no template species raises.

## Site indices

`resolve_site_index` takes candidates in priority order and returns the first
positive, finite value with its source and stand count. A unit no source can
price raises `SiteIndexError`. Callers supply the candidates; the package owns
the order and the refusal.

## Output

`merchantable_volume` sums `MVcon_<age>` and `MVdec_<age>`. Reading `MVcon`
alone compiles an all-zero curve for every deciduous unit. `validate_btc_output`
rejects a run with error rows, with no rows, or with a feature that has no
volume at any age. `curve_is_usable` rejects a curve with fewer than three
points or no positive value.

## Bundle integration

`replace_treated_curves` refuses a bound unit with no replacement curve and a
replacement curve that is empty, degenerate, or all zero. Units without a
managed feature identifier are not part of the yield input and are not bound.

## Workflow

`workflows/btc_lane.yaml` chains the four provider nodes declared in
`fresh_tipsy.integrations.freshforge`: `prepare_input`, `run_batchtipsy`,
`validate_output`, and `integrate_bundle`. Each node fails rather than skipping a
unit, and the rules stay in `fresh_tipsy.btc` rather than in the document.

## Evidence

- The failure mode above was observed on a real handoff: twelve rows rejected,
  twelve empty output rows, and a bundle whose treated curves were `NaN`.
- Deciduous units integrated from `MVcon` alone produced all-zero curves while
  the same rows carried volume in `MVdec`.
- A rejected row compiled as a one-point curve, which prices as zero at every
  age.
