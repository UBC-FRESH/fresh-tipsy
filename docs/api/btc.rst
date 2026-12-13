``fresh_tipsy.btc``
===================

The BatchTIPSY input/output lane. These modules own the rules that make a
BatchTIPSY run usable, and they refuse anything they cannot price:

- a species code must be one the ``03_input`` template defines;
- an analysis unit must carry a site index from a named source;
- merchantable volume is coniferous plus deciduous;
- a run that reports an error row, or a feature without a curve, is a failure.

Nothing here skips a unit it cannot price.

Species codes
-------------

.. automodule:: fresh_tipsy.btc.species
   :members:
   :show-inheritance:

Site indices
------------

.. automodule:: fresh_tipsy.btc.site_index
   :members:
   :show-inheritance:

Input tables
------------

.. automodule:: fresh_tipsy.btc.input
   :members:
   :show-inheritance:

Output tables
-------------

.. automodule:: fresh_tipsy.btc.output
   :members:
   :show-inheritance:

Bundle integration
------------------

.. automodule:: fresh_tipsy.btc.bundle
   :members:
   :show-inheritance:

Errors
------

.. automodule:: fresh_tipsy.btc.errors
   :members:
   :show-inheritance:
