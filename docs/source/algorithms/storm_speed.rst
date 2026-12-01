The speed of a thunderstorm
===========================

.. contents::
   :local:
   :depth: 1

A thunderstorm's flashes are scattered over the whole storm: two flashes at the same
instant can be kilometres apart, while their times are exact. A speed is read from how
the **flashes' centre** moves, which is the storm's drift plus the growth of new cells
on one side; no method here can tell the two apart.

:func:`~gisfire_algorithms.thunderstorm.storm_speed.storm_speeds` gives every storm
seven numbers, in m/s (the package's units): three speeds of the whole storm, and four
statistics of a speedometer along it. The sweep (:doc:`../experiments/sweep`) stores
them per storm in km/h (``thunderstorm_speed``, see :doc:`../data_model/thunderstorm`)
and summarises them per experiment. They were agreed with Jaume on 2026-12-01.

The flashes
-----------

A storm's flashes are the strokes that represent them (the points the algorithm
clustered), in the experiment's projected CRS, in time order (then by representative
stroke). **All** of them, not only its zone flashes: with the zone's flashes only, a
storm crossing the zone's edge would show a motion it does not have. Like the time, the
speeds are an exception to rule 2 of :doc:`thunderstorm_rules`.

A storm needs at least **10 flashes** (``MIN_FLASHES``, N\ :sub:`min` of the sweep) for
any speed; with flashes all at one instant it has none.

Least squares
-------------

Put the flashes on a graph, time across and distance east up: if the storm moves east,
they climb from left to right in a messy band. The straight line closest to them, by
least squares, has the speed east as its slope; the same for north, and the speed is
the length of the two:

.. math::

   u = \frac{\sum (t_i - \bar t)(x_i - \bar x)}{\sum (t_i - \bar t)^2}, \quad
   w = \frac{\sum (t_i - \bar t)(y_i - \bar y)}{\sum (t_i - \bar t)^2}, \quad
   v = \sqrt{u^2 + w^2}

Position is regressed on time, and not the other way round, because the scatter is in
the position (the storm's size) and least squares assumes it is in the response. With
time as the response, as in Zandovskis et al.'s plane ``t = a·x + b·y + c`` (their Sect.
4.3, Eqs. 3–4, ``v = 1/√(a² + b²)``), the scatter shrinks the slopes and inflates the
speed, and more flashes do not cure it: about ``v + σ²/(v·var(t))`` for flashes
scattered σ along the track. That is regression dilution (Frost, C. & Thompson, S. G.
(2000), Correcting for regression dilution bias: comparison of methods for a single
predictor variable, *J. R. Stat. Soc. A* 163(2), 173–189). No lightning article read
uses the fit this way round; the plane is not computed.

Hayward
-------

Hayward et al. (2023, Sect. 2.2, items 6 and 10): the distance between the mean
position of the first 10 % of the flashes and that of the last 10 %, divided by 0.9 ×
the duration (first flash to last). Like timing a runner from start to finish without
watching the race; the 0.9 because the two means sit in the middle of the first and the
last tenth, not at the very ends, so they are about 90 % of the storm's life apart.

As published: 10 % rounded up (at 10 flashes, one: the first flash to the last; the
article leaves out storms under 10 flashes, whose speeds it found unreliable), counted
in integers (``0.1 × 30`` is ``3.0000000000000004`` in floating point). The 0.9 is right
for a steady flash rate only: for a storm whose rate grows, it is too low.

Lag space
---------

Zandovskis et al. (2026, Sect. 4.3, Eqs. 5–7): every pair of flashes gives the time
between them, Δt, and the distance between them, Δs. On a graph of Δs against Δt, the
pairs further apart in time are further apart in space when the storm moves; the
least-squares line through the origin, ``Δs = v·Δt``, has

.. math::

   v = \frac{\sum_{i<j} \Delta t_{ij}\,\Delta s_{ij}}{\sum_{i<j} \Delta t_{ij}^2}

Two flashes at the same instant are already apart (the storm is big), so the pairs do
not start at the origin and forcing the line through it adds speed: a still storm shows
a few km/h. The article credits the method to Finke, U. (1999), Space–time correlations
of lightning distributions, *Monthly Weather Review* 127(8), 1850–1861.

One difference: the article takes every event of its network (ATDnet strokes); here the
points are flashes, as for the other methods and the rules. A referee of the article
objected that the intervals between the strokes of one flash say nothing of the storm's
motion.

The pairs are N(N − 1)/2: summed 64 flashes at a time against those after them, never
all in memory, and ΣΔt² from ``n·Σt² − (Σt)²``. The largest time-distance cluster met
(15,317 flashes, 117 million pairs) takes about a second.

The speedometer
---------------

The least-squares speed gives the trip's average; the speedometer gives a reading along
it. Jaume's proposal, a centred moving average, in time: for each flash, the flashes
from 15 min before it to 15 min after it, both ends included (``WINDOW_S``, 30 min),
and the least-squares speed over them.

- No window is cut at the storm's ends: a flash gets one only if its window lies
  between the storm's first and last flash, so a storm shorter than 30 min has no
  reading.
- A window needs at least 10 flashes, and some time spread.
- The storm keeps the count, the minimum, the mean, the median and the maximum of its
  readings (one per flash with a window, so the busy moments weigh more).

The window is a length of time, not a number of flashes, because a speed is precise when
the storm moves far within the window compared with its flashes' scatter. Two centres of
consecutive 11-flash windows share 10 flashes, so their difference is the step between
two single flashes 11 apart: the scatter over a few minutes, faster the busier the storm.
A window of 30 min always covers 30 min of motion. The sums of each window come from
cumulative sums over the storm, so a storm is one pass.

What to expect
--------------

Synthetic storms of 2 h, flashes scattered 5 km around a centre moving steadily, 200
storms per row; per storm its minimum / mean / median / maximum reading, the median over
the storms (km/h):

.. list-table::
   :header-rows: 1

   * - Storm
     - Speedometer, 30 min
   * - 40 km/h, 2 flashes/min
     - 31 / 40 / 40 / 50
   * - still, 2 flashes/min
     - 1 / 6 / 5 / 13
   * - 40 km/h, 10 flashes/min
     - 36 / 40 / 40 / 45
   * - 40 km/h, 0.5 flashes/min
     - 25 / 41 / 41 / 58
   * - 20, then 60 km/h after an hour, 2 flashes/min
     - 14 / 40 / 40 / 67

The mean and the median are right; the minimum and the maximum still carry the scatter
(a still storm reaches 13 km/h), and show a change of speed smoothed over the window.
Over the same kind of storms (240 flashes in 2 h), the whole storm's speed, medians:

.. list-table::
   :header-rows: 1

   * - Method
     - 40 km/h
     - still
     - 40 km/h, rate growing
     - 20 km/h, 30 flashes in 30 min
   * - Least squares
     - 40.0
     - 0.6
     - 40.0
     - 21.4
   * - Hayward
     - 40.2
     - 0.9
     - 36.0
     - 23.9
   * - Lag space
     - 40.9
     - 8.9
     - 41.4
     - 40.9
   * - Plane, time on position (not computed)
     - 41.8
     - 117.1
     - 42.7
     - 72.7

References
----------

Hayward, L., Whitworth, M., Pepin, N. & Dorling, S. (2023), Thunderstorm tracking in
Northwest Europe for enhanced hazard preparedness, *International Journal of
Climatology* 43(11), 4894–4916, doi:10.1002/joc.8123.

Zandovskis, U., Pigoli, D. & Malamud, B. D. (2026), Characterisation and modelling of
lightning strokes as point events in time and space, *Natural Hazards and Earth System
Sciences* 26, 4997–5033, doi:10.5194/nhess-26-4997-2026 (read in its 2024 preprint,
egusphere-2024-2733).

API reference
-------------

.. automodule:: gisfire_algorithms.thunderstorm.storm_speed
   :members:
   :show-inheritance:
