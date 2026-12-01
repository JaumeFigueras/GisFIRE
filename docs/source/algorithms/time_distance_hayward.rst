Two-phase time-distance clustering (Hayward et al. 2023)
========================================================

.. contents::
   :local:
   :depth: 1

Groups lightning **flashes** into thunderstorms in two phases: first into small clusters
around a seed and its centroid, then the clusters into thunderstorms by how close their
centroids are, so that a mesoscale convective system, hours long and hundreds of
kilometres across, is one thunderstorm. It follows L. Hayward, M. Whitworth, N. Pepin and
S. Dorling, *Thunderstorm tracking in Northwest Europe for enhanced hazard preparedness*,
International Journal of Climatology **43** (2023) 4894–4916,
`doi:10.1002/joc.8123 <https://doi.org/10.1002/joc.8123>`_, section 2.2. It lives in
:mod:`gisfire_algorithms.thunderstorm.time_distance_hayward` and is stored as
``thunderstorm_experiment.algorithm = 'TIME_DISTANCE_HAYWARD_2023'``.

The rule
--------

The article clusters in three steps:

1. The first flash left is the **seed** of a new cluster. It and every flash within a
   distance *D1* **and** a time difference *T1* of it form the cluster, and leave the
   flashes still to cluster.
2. The cluster's **centroid**, the mean of its flashes' positions and times, is
   computed, and every flash left within *D1* and *T1* of it joins the cluster. Steps 1
   and 2 repeat until no flash is left.
3. The clusters whose centroids are within a distance *D2* and a time difference *T2* of
   one another are one **thunderstorm**.

Steps 1 and 2 are taken **once** each: a flash is compared with the seed, then with one
centroid, never with another flash, so they do not chain. A flash taken by a cluster is
not taken again. Step 3 **chains**: two clusters are in the same thunderstorm when a chain
of centroids, each within *D2* and *T2* of the next, links them; three clusters 15 min
and 25 km apart in a line are one thunderstorm, although the first and the last are
30 min and 50 km apart. It is the time-distance rule of
:doc:`time_distance_galanaki`, applied to the centroids (the code calls it), and what
lets a long-lived system stay one thunderstorm. A one-flash cluster takes part too, its
centroid being the flash.

Step 3 takes the centroid of the **whole** cluster, the flashes of both steps. Every
limit is inclusive; distances are Euclidean in the network's projected CRS, and the
centroid is the mean of *x*, *y* and *t* in it. The flashes are taken in time order (the
first by id among simultaneous ones), so the labels follow each thunderstorm's first
flash.

Parameters
----------

.. list-table::
   :header-rows: 1
   :widths: 30 15 55

   * - Field (flag)
     - Default
     - Meaning
   * - ``cluster_distance_km`` (``--cluster-distance``)
     - 14.5
     - *D1*, in km. The article's value, chosen against manual observations.
   * - ``cluster_time_difference_min`` (``--cluster-time-difference``)
     - 38
     - *T1*, in minutes, chosen with *D1*.
   * - ``storm_distance_km`` (``--storm-distance``)
     - 37
     - *D2*, in km. The article started from 2 · *D1* (29 km) and tuned it.
   * - ``storm_time_difference_min`` (``--storm-time-difference``)
     - 42
     - *T2*, in minutes: the time to travel 37 km at 53 km/h, the article's mean
       thunderstorm speed.
   * - ``min_flashes`` (``--min-flashes``)
     - 10
     - *N*\ :sub:`min`: smaller thunderstorms are not stored. The article's catalogue
       keeps three flashes or more, but its analysis leaves out those under 10, whose
       statistics it found unreliable; 10 is also Cellsearch's default.
   * - ``srid`` (``--srid``)
     - the provider's
     - The projected CRS the algorithm works in.

As in the other algorithms, each flash is represented by its most accurate stroke
(:func:`~gisfire_algorithms.thunderstorm.flashes.strokes_to_flashes`), and the builder
reads cloud-to-ground strokes only. No flash is filtered by its location error, as in the
article.

What is stored
--------------

The builder (:doc:`../applications/build_thunderstorms`) stores every kept thunderstorm in
the generic tables and nothing of its own, as for :doc:`time_distance_galanaki`:

- every stroke of the thunderstorm's flashes is linked;
- the concave hull is drawn over the flashes' representative strokes;
- the **area** is the concave hull's, in km², in the projected CRS (none with no hull).

The clusters of steps 1 and 2 are not stored; the summary counts them,
``clusters_total``, next to the thunderstorms (``cells_total``, ``cells_kept``).

A quiet gap longer than both *T1* and *T2* changes nothing: a cluster never takes a flash
more than *T1* from its seed or its centroid, and its centroid lies within its flashes'
span, so no cluster spans the gap and no two centroids across it are linked. A run is cut
there into pieces with the same result as one run over everything. For the same reason,
consecutive flashes of a thunderstorm are never more than the longer of *T1* and *T2*
apart, which is the *T* that the episodes' silence *G* must exceed
(:doc:`thunderstorm_rules`).

Differences from the article
----------------------------

- The article clusters ATDnet flashes, a long-range network that also detects some
  cloud flashes. GisFIRE clusters flashes from their most accurate stroke, ground strokes
  only.
- The article averages latitudes and longitudes; here the centroid and the distances are
  in metres of the network's projected CRS. The article does not say how it measures
  distances.
- The article's area is a kernel-density contour holding 99 % of the flashes; here it is
  the concave hull's, as for the other algorithms.
- The article's speed (from the first and last 10 % of flashes) is computed for every
  algorithm's storms, by the sweep (:doc:`storm_speed`); its distance travelled and its
  bearing are not.
- The article's code (in R) is not published, so the three steps are taken as its text
  and its Fig. 1 describe them.

API reference
-------------

.. automodule:: gisfire_algorithms.thunderstorm.time_distance_hayward
   :members:
   :show-inheritance:
