# Workflows

Known-good FreshForge workflow documents. Each one chains provider nodes that
are implemented and tested in this package; the rules live in
`src/fresh_tipsy/`, not in the document.

## `btc_lane.yaml`

The BatchTIPSY lane:

1. `fresh_tipsy.btc.prepare_input` remaps every species code to a template
   species and prices every analysis unit from a named site-index source.
2. `fresh_tipsy.btc.run_batchtipsy` runs the unattended BatchTIPSY seam.
3. `fresh_tipsy.btc.validate_output` refuses error rows and features without a
   curve, then extracts treated curves as coniferous plus deciduous volume.
4. `fresh_tipsy.btc.integrate_bundle` replaces the bundle's treated curves and
   refuses a missing, empty, degenerate, or all-zero replacement.

No node skips a unit it cannot price. The lane rules are documented in
[`../notes/reference/btc-lane.md`](../notes/reference/btc-lane.md) and the API
in [`../docs/api/btc.rst`](../docs/api/btc.rst).

Paths in the document are placeholders relative to the run working directory;
a caller supplies its own input, install, and bundle paths, and an
analysis-unit context factory for the preparation node.
