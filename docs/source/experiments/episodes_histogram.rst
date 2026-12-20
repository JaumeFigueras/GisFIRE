Episodes histogram
==================

The histogram of the episodes' flashes: how many episodes a network gives of each size.
It reads the episodes file of :doc:`lightning_episodes` (its ``flashes`` column only),
sets the number of bins with Sturges's formula and spaces them equally on a logarithmic
axis, since the episodes' flashes span several orders of magnitude. A PNG, 12 cm wide
at 600 dpi, in English or Catalan.

.. contents::
   :local:
   :depth: 1

.. automodule:: gisfire_experiments.network_lightning_study.episodes_histogram
   :members:
