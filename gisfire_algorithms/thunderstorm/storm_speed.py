#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The speed of a thunderstorm, from its flashes: three methods and a speedometer.

A storm's flashes are scattered over the whole storm, kilometres apart even at
the same instant, while their times are exact. Each method measures how fast
the flashes' centre moves (the storm's drift plus the growth of new cells on
one side; none can tell the two apart):

- :func:`least_squares_speed`: the straight lines ``x(t)`` and ``y(t)`` through
  all the flashes; the speed is the length of their slopes. Position is
  regressed on time, the exact variable: the other way round (Zandovskis et
  al.'s plane ``t = a·x + b·y + c``) the scatter shrinks the slopes and
  inflates the speed.
- :func:`hayward_speed`: Hayward et al. (2023, Sect. 2.2, items 6 and 10), the
  distance between the mean position of the first 10 % of the flashes and that
  of the last 10 %, divided by 0.9 × the duration.
- :func:`lag_space_speed`: Zandovskis et al. (2026, Sect. 4.3, Eqs. 5–7), every
  pair of flashes, the distance between them against the time between them,
  and the least-squares line through the origin. They use every event the
  network records (strokes); here the points are flashes, as for the other
  methods.
- :func:`local_speeds`: the speedometer (Jaume, 2026-12-01), a centred moving
  window: for each flash, the flashes from ``WINDOW_S / 2`` before it to as
  much after it, and the least-squares speed over them.

:func:`storm_speeds` gathers the three and the speedometer's count, minimum,
mean, median and maximum. Units are the caller's: seconds and metres of a
projected CRS in, m/s out.

References
----------
Hayward, L., Whitworth, M., Pepin, N. & Dorling, S. (2023), Thunderstorm
tracking in Northwest Europe for enhanced hazard preparedness, *International
Journal of Climatology* 43(11), 4894–4916, doi:10.1002/joc.8123.

Zandovskis, U., Pigoli, D. & Malamud, B. D. (2026), Characterisation and
modelling of lightning strokes as point events in time and space, *Natural
Hazards and Earth System Sciences* 26, 4997–5033,
doi:10.5194/nhess-26-4997-2026.
"""

from __future__ import annotations

import math

from dataclasses import dataclass

import numpy as np

#: The fewest flashes a storm needs for any speed, and a window for a local
#: speed: N_min, the sweep's smallest storm (Jaume, 2026-12-01).
MIN_FLASHES = 10

#: The length of the speedometer's window, centred on each flash, in seconds.
WINDOW_S = 1800.0

#: Hayward et al.'s share of the flashes at each end, in percent (rounded up),
#: and the factor of the duration.
HAYWARD_PERCENT = 10
HAYWARD_FACTOR = 0.9

#: How many flashes :func:`lag_space_speed` takes at a time (measured fastest).
_LAG_ROWS = 64


@dataclass(frozen=True)
class StormSpeeds:
    """The speeds of one storm, in m/s; ``None`` where a method has none.

    Attributes
    ----------
    least_squares_m_s, hayward_m_s, lag_space_m_s : float or None
        The storm's speed by each method. ``None`` with fewer than
        :data:`MIN_FLASHES` flashes or all at the same instant.
    local_count : int
        How many local speeds the storm has: its flashes with a complete window
        holding at least :data:`MIN_FLASHES` flashes and some time spread.
    local_min_m_s, local_mean_m_s, local_median_m_s, local_max_m_s : float or None
        Their minimum, mean, median and maximum; ``None`` when there are none.
    """

    least_squares_m_s: float | None
    hayward_m_s: float | None
    lag_space_m_s: float | None
    local_count: int
    local_min_m_s: float | None
    local_mean_m_s: float | None
    local_median_m_s: float | None
    local_max_m_s: float | None


def least_squares_speed(t_s, x_m, y_m) -> float | None:
    """The speed of the least-squares lines of position on time, in m/s.

    Parameters
    ----------
    t_s : array_like of float
        The flashes' times, in seconds.
    x_m, y_m : array_like of float
        Their positions, in metres of a projected CRS.

    Returns
    -------
    float or None
        ``√(u² + w²)``, with ``u`` and ``w`` the slopes of ``x(t)`` and
        ``y(t)``; ``None`` when every time is the same.
    """
    t = np.asarray(t_s, dtype=np.float64)
    x = np.asarray(x_m, dtype=np.float64)
    y = np.asarray(y_m, dtype=np.float64)
    tc = t - t.mean()
    spread = float(np.dot(tc, tc))
    if spread <= 0.0:
        return None
    return math.hypot(float(np.dot(tc, x - x.mean())) / spread,
                      float(np.dot(tc, y - y.mean())) / spread)


def hayward_speed(t_s, x_m, y_m) -> float | None:
    """Hayward et al.'s speed: first 10 % of the flashes to last 10 %, in m/s.

    The flashes must be in time order. The share at each end is
    :data:`HAYWARD_PERCENT` of them, rounded up (one at 10 flashes); the
    distance between the mean positions of the two ends is divided by
    :data:`HAYWARD_FACTOR` × the duration, first flash to last.

    Returns
    -------
    float or None
        ``None`` when the duration is 0.
    """
    t = np.asarray(t_s, dtype=np.float64)
    x = np.asarray(x_m, dtype=np.float64)
    y = np.asarray(y_m, dtype=np.float64)
    duration = float(t[-1] - t[0])
    if duration <= 0.0:
        return None
    # Rounded up in integers: 0.1 × 30 is 3.0000000000000004 in floating point.
    k = -(-len(t) * HAYWARD_PERCENT // 100)
    distance = math.hypot(float(x[-k:].mean() - x[:k].mean()),
                          float(y[-k:].mean() - y[:k].mean()))
    return distance / (HAYWARD_FACTOR * duration)


def lag_space_speed(t_s, x_m, y_m) -> float | None:
    """Zandovskis et al.'s speed: the line through the origin in lag space, in m/s.

    Every pair of flashes gives a time lag ``Δt`` and a distance ``Δs``; the
    least-squares line ``Δs = v·Δt`` through the origin has ``v = ΣΔt·Δs / ΣΔt²``.
    ``ΣΔt²`` over the pairs is ``n·Σt² − (Σt)²``. ``ΣΔt·Δs`` is summed
    :data:`_LAG_ROWS` flashes at a time against those from the first of them on:
    a pair inside that square is met twice (``|Δt|·Δs`` is symmetric) and counted
    half each time. The pairs are never all in memory (the largest time-distance
    cluster, 15,317 flashes, is 117 million of them: about a second).

    Returns
    -------
    float or None
        ``None`` when every time is the same.
    """
    t = np.asarray(t_s, dtype=np.float64)
    x = np.asarray(x_m, dtype=np.float64)
    y = np.asarray(y_m, dtype=np.float64)
    t = t - t.mean()
    x = x - x.mean()
    y = y - y.mean()
    squares = len(t) * float(np.dot(t, t)) - float(t.sum()) ** 2
    if squares <= 0.0:
        return None
    products = 0.0
    for first in range(0, len(t), _LAG_ROWS):
        last = min(first + _LAG_ROWS, len(t))
        distance = x[first:last, None] - x[None, first:]
        dy = y[first:last, None] - y[None, first:]
        np.multiply(distance, distance, out=distance)
        np.multiply(dy, dy, out=dy)
        np.add(distance, dy, out=distance)
        np.sqrt(distance, out=distance)
        product = np.abs(t[first:last, None] - t[None, first:])
        np.multiply(product, distance, out=product)
        products += (float(product[:, last - first:].sum())
                     + 0.5 * float(product[:, :last - first].sum()))
    return products / squares


def local_speeds(t_s, x_m, y_m) -> np.ndarray:
    """The speedometer: a least-squares speed over a window centred on each flash.

    The flashes must be in time order. Flash ``i``'s window holds the flashes
    with ``t_i − WINDOW_S/2 <= t <= t_i + WINDOW_S/2``. It counts only when it
    is complete (``t_i − WINDOW_S/2`` not before the first flash, ``t_i +
    WINDOW_S/2`` not after the last), holds at least :data:`MIN_FLASHES` flashes
    and has some time spread; its speed is :func:`least_squares_speed` over its
    flashes. Each window's sums are differences of cumulative sums, from the
    storm's first time and mean position so that the squares keep their digits.

    Returns
    -------
    numpy.ndarray
        One speed per counted window, in m/s, in the flashes' order; empty when
        the storm is shorter than ``WINDOW_S``.
    """
    t = np.asarray(t_s, dtype=np.float64)
    x = np.asarray(x_m, dtype=np.float64)
    y = np.asarray(y_m, dtype=np.float64)
    t = t - t[0]
    x = x - x.mean()
    y = y - y.mean()
    half = WINDOW_S / 2.0
    first = np.searchsorted(t, t - half, side="left")
    last = np.searchsorted(t, t + half, side="right")  # one past the window
    count = last - first
    counted = ((t - half >= 0.0) & (t + half <= t[-1]) & (count >= MIN_FLASHES)
               & (t[last - 1] > t[first]))
    first, last, n = first[counted], last[counted], count[counted]

    def window_sums(values: np.ndarray) -> np.ndarray:
        cumulative = np.concatenate(([0.0], np.cumsum(values)))
        return cumulative[last] - cumulative[first]

    st = window_sums(t)
    spread = n * window_sums(t * t) - st * st
    u = (n * window_sums(t * x) - st * window_sums(x)) / spread
    w = (n * window_sums(t * y) - st * window_sums(y)) / spread
    return np.hypot(u, w)


def storm_speeds(t_s, x_m, y_m) -> StormSpeeds:
    """The speeds of one storm, from its flashes.

    Parameters
    ----------
    t_s : array_like of float
        The flashes' times, in seconds; sorted here (stably, so flashes at the
        same instant keep the order given: give them in id order).
    x_m, y_m : array_like of float
        Their positions, in metres of a projected CRS.

    Returns
    -------
    StormSpeeds
        Every speed ``None`` and no local speed with fewer than
        :data:`MIN_FLASHES` flashes.

    Raises
    ------
    ValueError
        If the arrays are not one-dimensional and of the same length.
    """
    t = np.asarray(t_s, dtype=np.float64)
    x = np.asarray(x_m, dtype=np.float64)
    y = np.asarray(y_m, dtype=np.float64)
    if t.ndim != 1 or t.shape != x.shape or t.shape != y.shape:
        raise ValueError("t_s, x_m and y_m must be one-dimensional and of the same length")
    if len(t) < MIN_FLASHES:
        return StormSpeeds(None, None, None, 0, None, None, None, None)
    order = np.argsort(t, kind="stable")
    t, x, y = t[order], x[order], y[order]
    local = local_speeds(t, x, y)
    if len(local):
        statistics = (float(local.min()), float(local.mean()), float(np.median(local)),
                      float(local.max()))
    else:
        statistics = (None, None, None, None)
    return StormSpeeds(least_squares_speed(t, x, y), hayward_speed(t, x, y),
                       lag_space_speed(t, x, y), len(local), *statistics)
