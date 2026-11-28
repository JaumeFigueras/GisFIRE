Build thunderstorms
===================

.. contents::
   :local:
   :depth: 1

Clusters one provider's lightning strokes into thunderstorms with one of the algorithms of
:doc:`../algorithms`, and stores the run as a **thunderstorm experiment**: the provider,
the period, the stroke filter, the algorithm with its complete parameters, the hull
settings and the version of ``gisfire_algorithms``, with every thunderstorm found, its
strokes and whatever the algorithm stores of its own. See
:doc:`../data_model/thunderstorm` for the tables.

Usage
-----

.. code-block:: console

   python3 -m src.apps.thunderstorms.build_thunderstorms \
       --provider MeteoCat --from 2020-07-13 --to 2020-07-14 \
       --algorithm cellsearch_tuomi_larjavaara

   python3 -m src.apps.thunderstorms.build_thunderstorms \
       --provider MeteoCat --from 2020-07-13 --to 2020-07-14 \
       --algorithm cellsearch_tuomi_larjavaara --time-distance-limit 50 --dry-run

   python3 -m src.apps.thunderstorms.build_thunderstorms \
       --provider USWFS --from 2019-06-30T12:00 --to 2019-07-01T12:00 \
       --algorithm cellsearch_tuomi_larjavaara

   python3 -m src.apps.thunderstorms.build_thunderstorms \
       --provider FMI --from 2018-07-01 --to 2018-08-01 \
       --algorithm time_distance_galanaki

   python3 -m src.apps.thunderstorms.build_thunderstorms \
       --provider FMI --from 2018-07-01 --to 2018-08-01 \
       --algorithm time_distance_hayward

   python3 -m src.apps.thunderstorms.build_thunderstorms \
       --algorithm cellsearch_tuomi_larjavaara --help

``--provider``, ``--from``, ``--to`` and ``--algorithm`` are required.

``--from`` and ``--to``
    The period, **half-open**: ``from <= date_time < to``, and ``--to`` must be later
    than ``--from``. A date (``2020-07-13``) is its midnight UTC; an instant with no
    offset (``2020-07-13T12:00``) is UTC; one with an offset (``2020-07-13T14:00+02:00``)
    is converted.
``--algorithm``
    ``cellsearch_tuomi_larjavaara`` (:doc:`../algorithms/cellsearch_tuomi_larjavaara`),
    ``time_distance_galanaki`` (:doc:`../algorithms/time_distance_galanaki`) or
    ``time_distance_hayward`` (:doc:`../algorithms/time_distance_hayward`).
    The algorithm's flags come from its parameters: each field becomes a flag named
    without its unit, ``attraction_radius_km`` becoming ``--attraction-radius KM``, with
    the field's type and default. A flag left out takes its default, and the experiment
    stores every parameter, defaults included. ``--algorithm NAME --help`` lists them.
    One default comes from the **provider**, not the algorithm: ``--srid``, the projected
    CRS the algorithm works in, is the provider's own grid when not given — EPSG:25831
    (ETRS89 / UTM 31N) for MeteoCat, EPSG:3067 (ETRS89 / TM35FIN) for FMI, EPSG:3338
    (NAD83 / Alaska Albers) for the Alaska network (``--provider USWFS``).
``--include-cloud-strokes``
    Reads the cloud strokes too. By default only **cloud-to-ground strokes** are read, as
    in the articles of both algorithms, whose data were ground strokes. The two are two
    experiments: the stored ``lightning_filter`` holds ``"cloud_to_ground": true`` for a
    ground-only run, and not for this one.
``--all-storms``
    Stores every thunderstorm. By default only the thunderstorms with a **zone flash**
    are stored, as rule 2 of :doc:`../algorithms/thunderstorm_rules` says (see `The
    zone`_ below). The two are two experiments: the stored ``lightning_filter`` holds the
    zone by default, and not with ``--all-storms``.
``--dry-run``
    Does everything — reads, clusters, writes — in one transaction and rolls it back, and
    logs what it would have stored. It still connects, and still refuses a configuration
    that is already stored.
``--log-file``, ``--log-level``
    Also write the log to a file; the verbosity (``GISFIRE_LOG_LEVEL``, ``INFO`` by
    default).

Settings are read from the environment (``.env``, see :doc:`../setup/configuration`) and
each can be overridden with ``--db-host``, ``--db-port``, ``--db-name``, ``--db-user``
and ``--db-password``. The database must be at revision ``e7147a41b62b`` or later
(``5353369ebdc8`` for FMI's strokes and the ``_3067`` views, ``92cfa94c65e5`` for the
Alaska network's strokes and the ``_3338`` views; ``make migrate``); the run
stops before anything else if a table is missing.

What it does
------------

**One run, one experiment.** The parameters are validated and the provider looked up.
If the whole configuration — provider, algorithm, parameters, filter, hull settings,
period and software version — is already stored, the run is **refused**, whatever that
experiment's status, with its id: delete it to run again. Otherwise the experiment is
inserted as ``running`` and committed, so it is visible while the run goes on.

**The strokes are read in time order** by the provider's reader (``src/apps/
thunderstorms/readers.py``), streamed with a server-side cursor in batches of 50,000.
For MeteoCat:

- the **flash** is ``(network_version, flash_id)``, folded into one key, so the two
  networks' flash numbers never collide;
- the **location error** is ``ellipse_major_axis`` as published, in metres;
- the **coordinates** are the ETRS89 point projected to the algorithm's CRS — for
  EPSG:25831, exactly the expression of the indexed ``v_meteocat_lightning_25831``;
- the filter, stored as ``lightning_filter = {"network": "newest"}`` (plus the ground
  filter, which drops nothing here: MeteoCat's strokes are all ground strokes), handles the
  month
  the two networks overlap (version 1 until 2009-09-29 23:59 UTC, version 2 from
  2009-09-01 00:06 UTC), where the same discharge located twice would make two flashes:
  a network's strokes are **dropped from the first stroke of any newer network on**.
  That instant is read from the database, not from the run window, so September 2009
  is version 2 only whichever period is asked for.

For FMI:

- the **flash** is ``flash_id`` alone: FMI numbers its flashes in one sequence since
  1998;
- the **location error** is ``ellipse_major_axis`` in metres (FMI publishes kilometres;
  the import converts them);
- the **coordinates** are the ETRS89 point projected to the algorithm's CRS — for
  EPSG:3067, exactly the expression of the indexed ``v_fmi_lightning_3067``;
- the provider has no filter of its own, ``{}``: one network. A default run stores the
  ground filter alone, ``{"cloud_to_ground": true}``;
- the times are **whole seconds**, so many strokes share one; the ``id`` that breaks
  those ties follows the import's content order, so a month imported again is read, and
  clustered, the same way.

For the Alaska network (``--provider USWFS``):

- the **flash** is ``flash_id``, the identifier of the flash's first stroke. The network
  publishes no flashes, so they are the import's grouping (see
  :doc:`../algorithms/flash_grouping_nldn`), and the key is unique across years;
- the **location error** is ``ellipse_semi_major_axis`` in metres (the release has whole
  kilometres; the import converts them);
- a semi-major axis published as 0 is **not known** (599 strokes, in runs of hours in
  2014 and 2019). It is read as the largest finite float, larger than any E_max. The
  error only chooses a flash's representative stroke and feeds E_max, so such a stroke
  represents its flash only when no stroke of the flash has a known error, and E_max
  then discards that flash;
- the **coordinates** are the published WGS 84 point projected to the algorithm's CRS —
  for EPSG:3338, exactly the expression of the indexed ``v_alaska_uswfs_lightning_3338``.
  Alaska Albers holds the strokes on both sides of the antimeridian, so a storm across
  180° is one place for the algorithm;
- the provider has no filter of its own, ``{}``: one network. A default run stores the
  ground filter alone, ``{"cloud_to_ground": true}``;
- the times have **milliseconds**, and the strokes of one millisecond are read in ``id``
  order, which follows the import's content order, as for FMI.

FMI's location errors have a heavier tail than MeteoCat's: over 2018, the default E_max
of 10 km discards 3.2 % of FMI's ground flashes (3.9 % of all its flashes, in Finland as
elsewhere), against 0.7 % on MeteoCat's 2020-07-13. The Alaska network's is heavier
again: 10.75 % of the release's ground flashes (10.05 % of all, cloud 1.42 %), 9.0 % on
its regression day. And its
error is a **semi**-axis by name, where neither MeteoCat nor FMI says whether its "major
axis" is a whole axis or a semi-axis, nor its confidence level. If theirs are whole
axes, the comparable cut for Alaska is an E_max of 5 km, which discards 24 % of the
release's flashes. Choose ``--max-location-error`` per provider with that in mind.

**Only ground strokes are read** by default (``AND l.cloud_to_ground``), as in the
article. MeteoCat's delivery is cloud-to-ground only, so this drops nothing there; FMI's
has cloud strokes from 2005, half of them or more from 2015, and the Alaska network's
throughout. The filter drops whole flashes: FMI publishes a cloud stroke as a flash of
its own and the Alaska import groups ground and cloud strokes apart (three FMI flashes of
26.4 million, in 2015 and 2016, put a cloud stroke and ground strokes under one id; their
ground strokes stay a flash). ``--include-cloud-strokes`` reads every stroke. There is
no polarity filter.

**The strokes are clustered in pieces.** They are cut, about every 200,000 strokes, at a
quiet gap longer than the algorithm's own — for Cellsearch, *T*, which closes every
cell; for the time-distance clustering, *T*, across which no flash is linked; for the
two-phase one, the longer of *T1* and *T2*, across which no cluster takes a flash and no
two centroids are linked — and
never through a flash. Each piece is clustered with the label counter carried
over, written and **committed on its own**, so a period of years needs neither the
memory nor the transaction of all of it, and the result is exactly that of one run over
everything (a test checks it).

.. _The zone:

**The zone.** The whole network's strokes are clustered, but a thunderstorm is kept only
when one of its flashes is a **zone flash**: a flash with any of its strokes within 50 km
of the network's nominal region (OCHA's Finland without Åland for FMI, IGN's Catalonia
for MeteoCat, the Census Bureau's Alaska for the Alaska network), tested with shapely in
the run's projected CRS (``src/apps/thunderstorms/zones.py``, shared with
:doc:`../experiments/lightning_episodes`). A kept storm is stored whole: all its strokes,
its hull over all its flashes, its whole time span. The storms left out keep their
labels out of the numbering, as those under N\ :sub:`min` do, and are counted in the
summary's ``cells_outside_zone``. The region is read once per run; a run whose region is
not in the database is refused (import it, or pass ``--all-storms``). The stored
``lightning_filter`` records the zone, ``"zone": {"region": "FIN", "buffer_km": 50.0}``
(the region's code), so a zone run and an ``--all-storms`` run are two experiments.
Both regression days run with ``--all-storms``: they were frozen with every storm.

**What is stored**, for each kept cell, through ``COPY`` into temporary tables and one
``INSERT … SELECT`` per table (``src/apps/thunderstorms/writers.py``):

- a ``thunderstorm`` row with its label, its number of flashes and its area from the
  algorithm (for the time-distance clusterings, the area of the concave hull below,
  computed in the projected CRS, and ``NULL`` with no hull), and its time span and number of strokes computed **in the database** from
  its linked strokes, so they are exactly theirs;
- its **concave hull**, ``ST_ConcaveHull(points, 0.3, false)`` over the points the
  algorithm clustered (for Cellsearch, each flash's representative stroke, the same
  points as the area), in the projected CRS and reprojected to EPSG:4326; ``NULL`` when
  it is not a polygon;
- a ``thunderstorm_lightning`` row for **every stroke** of every flash of the cell —
  so a merged MeteoCat flash with a stroke 30 km away is linked, but that stroke does not
  stretch the hull;
- the algorithm's own rows: for Cellsearch, ``thunderstorm_cellsearch_flash``, one per
  flash with the cell's running centre after it.

**The window is strict.** A storm across ``--from`` or ``--to`` becomes cut cells: no
stroke outside the period is clustered. (The read starts one gap before ``--from``, but
those strokes only set the flag below.) The run records it in the summary and warns
about it:

- ``cells_open_at_end`` — cells of any size whose latest flash is within the gap of
  ``--to``, so a later flash could have joined them;
- ``activity_before_start`` — whether there are accepted flashes within the gap before
  ``--from``, which could have started cells the period cuts.

Run a long period as **one** experiment rather than as consecutive ones, and the only
boundaries are its two ends.

**The run ends** by storing the summary — the algorithm's, plus ``strokes_total``, the
two flags above and, with the zone, ``cells_outside_zone`` — and marking the experiment ``complete``. On any error, or an
interrupt (Ctrl-C), the experiment's thunderstorms are deleted and it is marked
``failed``; the error is logged and the exit status is 1. An empty period is not an
error: the experiment is complete with no thunderstorms, and a warning says so.

Where to run it
---------------

The same command can be run in three ways, depending on where the database is.
:doc:`running_on_a_server` explains every part of the commands below. The run reads the
strokes from the database and writes back to it, so it belongs next to the database:
on the server for a long period.

**Locally**, with the database on this machine and ``.env`` pointing at it:

.. code-block:: bash

   cd ~/GisFIRE && source .venv/bin/activate
   python3 -m src.apps.thunderstorms.build_thunderstorms \
       --provider MeteoCat --from 2006-01-01 --to 2021-01-01 \
       --algorithm cellsearch_tuomi_larjavaara

**On the server, over SSH**, detached with ``nohup`` so you can log out while it runs:

.. code-block:: bash

   ssh user@server
   cd ~/GisFIRE
   nohup .venv/bin/python -u -m src.apps.thunderstorms.build_thunderstorms \
       --provider MeteoCat --from 2006-01-01 --to 2021-01-01 \
       --algorithm cellsearch_tuomi_larjavaara \
       > build_thunderstorms.log 2>&1 < /dev/null &
   exit

When you log in again, check on it:

.. code-block:: bash

   cd ~/GisFIRE
   tail -f build_thunderstorms.log    # Ctrl-C stops tail, not the run
   pgrep -af build_thunderstorms      # still running?
   grep -E 'ERROR|WARNING' build_thunderstorms.log

**From your machine, against the server's database**, through an SSH tunnel to its
PostgreSQL. Every stroke and every row written goes over the network, so it is slower
than running it on the server. The password is read into the environment rather than
passed as ``--db-password``, which would show in ``ps`` and in the shell history:

.. code-block:: bash

   ssh -N -L 15433:localhost:5433 user@server &     # local 15433 -> server's 5433
   read -rsp 'Database password: ' GISFIRE_DB_PASSWORD && export GISFIRE_DB_PASSWORD
   python3 -m src.apps.thunderstorms.build_thunderstorms \
       --provider MeteoCat --from 2020-07-13 --to 2020-07-14 \
       --algorithm cellsearch_tuomi_larjavaara \
       --db-host localhost --db-port 15433 \
       --db-name gisfire_db --db-user gisfire_user
   kill %1                                          # close the tunnel

Following the progress
----------------------

The run logs its configuration when it starts, a line every 100,000 flashes, the
window-boundary warnings and the summary when it ends. MeteoCat's 2020-07-13, with the
defaults but ``--min-flashes 5`` (the default until 2026-11-21), gives:

.. code-block:: text

   INFO Running experiment 1: CELLSEARCH_TUOMI_LARJAVAARA_2005 on MeteoCat ground strokes, 2020-07-13T00:00:00+00:00 to 2020-07-14T00:00:00+00:00, {'attraction_radius_km': 15.0, 'max_waiting_time_min': 15.0, 'time_distance_limit_min_km': None, 'inertia': 20, 'max_location_error_km': 10.0, 'min_flashes': 5, 'srid': 25831}
   INFO Clustered 2947 stroke(s) into 46 thunderstorm(s) in 1s: {'flashes_total': 2224, 'flashes_discarded_error': 15, 'flashes_kept': 2130, 'cells_total': 92, 'cells_kept': 46, 'strokes_total': 2947, 'cells_open_at_end': 0, 'activity_before_start': False}

That is 2,224 flashes, 15 of them discarded for an error of 10 km or more, in 92 cells,
of which 46 have at least five flashes and hold 2,130 flashes; no cell is near either end
of the day. The size classes are in the stored summary. A run over the whole archive has
not been timed yet.

The last line of a run is the **algorithm's computation time**, added up over the
pieces: the clustering alone (for Cellsearch, its ``cellsearch()`` calls), in seconds of
wall-clock time and of the process's CPU time. The ``in 1s`` of the line above is the
whole run, reading the strokes and writing the thunderstorms included. FMI's regression
day (1,481 ground strokes, 900 flashes), with the defaults, gives:

.. code-block:: text

   INFO CELLSEARCH_TUOMI_LARJAVAARA_2005 computation time: 0.0013 s wall, 0.0013 s CPU, over 1 piece(s)

The time is also returned by ``build_thunderstorms()``, as
``(summary, wall_time_s, cpu_time_s)``, and the sweep's ``--sensitivity`` analysis
logs it for each combination. It is **not stored**: the experiment's summary does not
hold it. To measure it properly, the sweep's ``--time`` analysis runs the algorithm
(``cellsearch()`` or ``time_distance()``) over the same flashes ``--iterations`` times
per combination, without
the builder and without writing to the database, and writes every run to one CSV file
and the minimum, mean, median, standard deviation and maximum per combination to another
(see :doc:`../experiments/sweep`).

In QGIS
-------

A run's thunderstorms are the ``v_thunderstorm`` (concave hull) and
``v_thunderstorm_convex_hull`` layers, with each storm's flashes, area and density; a
Cellsearch run adds ``v_thunderstorm_cellsearch_centre`` (the centre after each flash)
and ``v_thunderstorm_cellsearch_path`` (one line per cell, with its lifetime and flash
rate). Each comes in EPSG:4326, in EPSG:25831 (``_25831``), in EPSG:3067 (``_3067``)
and in EPSG:3338 (``_3338``), whatever the run's provider, and shows complete runs only.
Filter on ``experiment_id`` to look at one run; see :ref:`migrations-views`.

Look at an Alaska run in the ``_3338`` layers. A hull is built in the run's CRS and
stored in EPSG:4326 one vertex at a time, so a storm across the antimeridian (the
Aleutians, the Bering Sea) has vertices at both +179° and −179°. The ``_3338`` layers
draw it whole; the EPSG:4326 layers draw the same polygon the long way round the globe.
The cell itself, its area and its path lengths (measured on the spheroid) are right
either way.

API reference
-------------

.. automodule:: src.apps.thunderstorms.build_thunderstorms
   :members:
   :show-inheritance:

.. automodule:: src.apps.thunderstorms.readers
   :members:
   :show-inheritance:

.. automodule:: src.apps.thunderstorms.writers
   :members:
   :show-inheritance:

.. automodule:: src.apps.thunderstorms.zones
   :members:
   :show-inheritance:
