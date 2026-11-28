#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Two-phase time-distance clustering: grouping of lightning flashes into thunderstorms.

L. Hayward, M. Whitworth, N. Pepin and S. Dorling, *Thunderstorm tracking in
Northwest Europe for enhanced hazard preparedness*, International Journal of
Climatology **43** (2023) 4894–4916, doi:10.1002/joc.8123, section 2.2.

The article clusters in three steps:

1. the first flash left is the seed of a new cluster: it and every flash within
   T1 **and** D1 of it form the cluster, and leave the flashes still to cluster;
2. the cluster's centroid (mean position and time) is computed, and every flash
   left within T1 and D1 of it joins the cluster. Steps 1 and 2 repeat until no
   flash is left;
3. the clusters whose centroids are within T2 and D2 of one another are one
   thunderstorm.

Steps 1 and 2 are taken once each: flashes are compared with the seed, then
with one centroid, never with one another, so they do not chain. Step 3 chains:
two clusters are in the same thunderstorm when a chain of centroids, each
within T2 and D2 of the next, links them (Galanaki's rule, applied to the
centroids). Step 3 takes the centroid of the whole cluster, the flashes of both
steps. Every limit is inclusive, distances are Euclidean in the projected CRS,
and the centroid is the mean of x, y and t in it. The flashes are taken in time
order, so the labels follow each thunderstorm's first flash.

The article uses D1 = 14.5 km, T1 = 38 min, D2 = 37 km and T2 = 42 min.
Thunderstorms with fewer than N_min flashes (by default 10, where the
article's analysis starts) are not *kept*; they are counted in the summary
only.
"""

from __future__ import annotations

import time
from dataclasses import asdict
from dataclasses import dataclass
from typing import Any

import numpy as np

from .cellsearch_tuomi_larjavaara import _integer
from .cellsearch_tuomi_larjavaara import _positive_float
from .flashes import Flashes
from .time_distance_galanaki import TimeDistanceParameters
from .time_distance_galanaki import TimeDistanceResult
from .time_distance_galanaki import time_distance

#: The value of ``thunderstorm_experiment.algorithm`` for this algorithm.
ALGORITHM = "TIME_DISTANCE_HAYWARD_2023"


@dataclass(frozen=True)
class TwoPhaseParameters:
    """The parameters of a two-phase time-distance run.

    Attributes
    ----------
    cluster_distance_km : float
        D1, the largest distance from a cluster's seed or centroid to a flash
        that joins it, in km. Default 14.5.
    cluster_time_difference_min : float
        T1, the largest time difference from a cluster's seed or centroid to a
        flash that joins it, in minutes. Default 38.
    storm_distance_km : float
        D2, the largest distance between two linked centroids, in km.
        Default 37.
    storm_time_difference_min : float
        T2, the largest time difference between two linked centroids, in
        minutes. Default 42.
    min_flashes : int
        N_min: thunderstorms with fewer flashes are not kept. Default 10.
    srid : int
        The EPSG code of the projected CRS (in metres) the coordinates are in.
        Default 25831. The core only records it; the adapters project.

    Raises
    ------
    ValueError
        If a value has the wrong type or is out of range.
    """

    cluster_distance_km: float = 14.5
    cluster_time_difference_min: float = 38.0
    storm_distance_km: float = 37.0
    storm_time_difference_min: float = 42.0
    min_flashes: int = 10
    srid: int = 25831

    def __post_init__(self) -> None:
        normalised = {
            name: _positive_float(name, getattr(self, name))
            for name in ("cluster_distance_km", "cluster_time_difference_min",
                         "storm_distance_km", "storm_time_difference_min")
        }
        normalised["min_flashes"] = _integer("min_flashes", self.min_flashes, 1)
        normalised["srid"] = _integer("srid", self.srid, 1)
        for name, value in normalised.items():
            object.__setattr__(self, name, value)

    def to_dict(self) -> dict[str, Any]:
        """Every parameter, defaults included."""
        return asdict(self)


def two_phase_time_distance(flashes: Flashes, params: TwoPhaseParameters, *,
                            first_label: int = 1) -> TimeDistanceResult:
    """Group time-ordered flashes into thunderstorms (Hayward et al. 2023).

    Parameters
    ----------
    flashes : Flashes
        The flashes, in time order, with coordinates in metres of a projected
        CRS.
    params : TwoPhaseParameters
        The parameters of the run.
    first_label : int, optional
        The label of the first thunderstorm (default 1). Pass the previous
        chunk's ``next_label`` to keep labels unique across chunks.

    Returns
    -------
    TimeDistanceResult
        As :func:`~.time_distance_galanaki.time_distance`'s, a label per
        thunderstorm; the summary also counts the clusters of steps 1 and 2
        (``clusters_total``).

    Raises
    ------
    ValueError
        If ``first_label`` is not an integer of at least 1.
    """
    wall_start = time.perf_counter()
    cpu_start = time.process_time()
    first_label = _integer("first_label", first_label, 1)
    distance_m = params.cluster_distance_km * 1000.0
    difference_s = params.cluster_time_difference_min * 60.0
    t, x, y = flashes.t, flashes.x, flashes.y

    # Steps 1 and 2. The seed is the first flash left, so every flash before it
    # is taken: the flashes left within T1 of it are in [seed, last[seed]).
    last = np.searchsorted(t, t + difference_s, side="right")
    cluster = np.full(len(t), -1, dtype=np.int64)
    centroids = []
    for seed in range(len(t)):
        if cluster[seed] >= 0:
            continue
        k = len(centroids)
        a, b = seed, last[seed]
        members = a + np.flatnonzero(
            (cluster[a:b] < 0) & (np.hypot(x[a:b] - x[seed], y[a:b] - y[seed]) <= distance_m))
        cluster[members] = k
        tc, xc, yc = t[members].mean(), x[members].mean(), y[members].mean()
        a = np.searchsorted(t, tc - difference_s, side="left")
        b = np.searchsorted(t, tc + difference_s, side="right")
        joining = a + np.flatnonzero(
            (cluster[a:b] < 0) & (np.hypot(x[a:b] - xc, y[a:b] - yc) <= distance_m))
        cluster[joining] = k
        members = np.concatenate((members, joining))
        centroids.append((t[members].mean(), x[members].mean(), y[members].mean()))

    # Step 3: Galanaki's rule on the centroids, taken in time order.
    ct, cx, cy = np.array(centroids, dtype=np.float64).reshape(-1, 3).T
    by_time = np.lexsort((np.arange(len(ct)), ct))
    linked = time_distance(
        Flashes(representative_id=by_time, t=ct[by_time], x=cx[by_time], y=cy[by_time],
                error=np.zeros(len(ct))),
        TimeDistanceParameters(max_distance_km=params.storm_distance_km,
                               max_time_difference_min=params.storm_time_difference_min,
                               srid=params.srid))
    storm = np.empty(len(ct), dtype=np.int64)
    storm[by_time] = linked.label - 1
    # Number the storms by their first cluster, whose seed is their first flash.
    _, first_cluster = np.unique(storm, return_index=True)
    number = np.empty(len(first_cluster), dtype=np.int64)
    number[np.argsort(first_cluster)] = np.arange(len(first_cluster))
    label = first_label + number[storm][cluster]
    next_label = first_label + len(first_cluster)

    sizes = np.bincount(label - first_label, minlength=next_label - first_label)
    kept = sizes >= params.min_flashes
    kept_labels = first_label + np.flatnonzero(kept)
    label.setflags(write=False)
    kept_labels.setflags(write=False)
    summary = {
        "flashes_total": len(t),
        "flashes_kept": int(sizes[kept].sum()),
        "cells_total": len(sizes),
        "cells_kept": len(kept_labels),
        "clusters_total": len(centroids),
    }
    return TimeDistanceResult(
        label=label,
        kept_labels=kept_labels,
        summary=summary,
        next_label=next_label,
        wall_time_s=time.perf_counter() - wall_start,
        cpu_time_s=time.process_time() - cpu_start,
    )
