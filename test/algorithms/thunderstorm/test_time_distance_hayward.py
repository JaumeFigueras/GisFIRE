#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for the two-phase time-distance clustering of Hayward et al. (2023).

Coordinates are metres and times seconds, as the adapters pass them. The
limits are D1 = 10 km, T1 = 10 min, D2 = 30 km and T2 = 20 min unless a test
says otherwise; boundary cases use values that are exact in binary, so
``d = D1`` and ``Δt = T2`` really sit on the boundary. To look at the clusters
of steps 1 and 2 alone, :func:`clusters` makes D2 and T2 too small to join any
two of them.
"""

import json
import math

import numpy as np
import pytest

from gisfire_algorithms.thunderstorm.cellsearch_tuomi_larjavaara import merge_summaries
from gisfire_algorithms.thunderstorm.chunking import split_at_gaps
from gisfire_algorithms.thunderstorm.time_distance_hayward import ALGORITHM
from gisfire_algorithms.thunderstorm.time_distance_hayward import TwoPhaseParameters
from gisfire_algorithms.thunderstorm.time_distance_hayward import two_phase_time_distance

from .test_time_distance_galanaki import make_flashes
from .test_time_distance_galanaki import synthetic_day

D1 = 10_000.0
T1 = 600.0
D2 = 30_000.0
T2 = 1_200.0

#: The limits of these tests, in the parameters' units, and every storm kept.
LIMITS = {"cluster_distance_km": D1 / 1000.0, "cluster_time_difference_min": T1 / 60.0,
          "storm_distance_km": D2 / 1000.0, "storm_time_difference_min": T2 / 60.0,
          "min_flashes": 1}


def run(rows, first_label=1, **parameters):
    return two_phase_time_distance(make_flashes(rows), TwoPhaseParameters(**{**LIMITS, **parameters}),
                                   first_label=first_label)


def clusters(rows, **parameters):
    """The labels of the clusters of steps 1 and 2: step 3 joins none of them."""
    return run(rows, storm_distance_km=1e-6, storm_time_difference_min=1e-6,
               **parameters).label.tolist()


# --- step 1: the seed and the flashes within T1 and D1 of it -----------------------

def test_a_flash_at_d1_and_t1_from_the_seed_joins():
    assert clusters([(0.0, 0.0, 0.0), (T1, D1, 0.0)]) == [1, 1]


def test_a_flash_over_d1_or_over_t1_from_the_seed_does_not_join():
    assert clusters([(0.0, 0.0, 0.0), (60.0, D1 + 0.001, 0.0)]) == [1, 2]
    assert clusters([(0.0, 0.0, 0.0), (T1 + 0.001, 0.0, 0.0)]) == [1, 2]


def test_the_distance_is_euclidean_with_utm_sized_coordinates():
    x0, y0 = 430_000.0, 4_600_000.0
    # 6-8-10 km: exactly D1 away. 7.1 km in both axes: 10.04 km, beyond it.
    assert clusters([(0.0, x0, y0), (60.0, x0 + 6000.0, y0 + 8000.0)]) == [1, 1]
    assert clusters([(0.0, x0, y0), (60.0, x0 + 7100.0, y0 + 7100.0)]) == [1, 2]


def test_step_1_does_not_chain():
    """B is 8 km from the seed; C is 8 km from B but 16 km from the seed and 12 km
    from the centroid of A and B (Galanaki would join all three)."""
    rows = [(0.0, 0.0, 0.0), (60.0, 8000.0, 0.0), (120.0, 16000.0, 0.0)]
    assert clusters(rows) == [1, 1, 2]


def test_the_seed_is_the_first_flash_left_by_time_then_id():
    """Three simultaneous flashes 9 km apart: seeded by the first (by id), it takes the
    second only; seeded by the middle one, it would take all three."""
    rows = [(0.0, 15000.0, 0.0), (0.0, 24000.0, 0.0), (0.0, 33000.0, 0.0)]
    assert clusters(rows) == [1, 1, 2]


def test_a_flash_taken_is_not_taken_again():
    """B joins A's cluster; C, 16 km from A and 11.5 km from A and B's centroid, seeds
    the next one, and B, 7 km from C, stays with A."""
    rows = [(0.0, 0.0, 0.0), (300.0, 9000.0, 0.0), (400.0, 16000.0, 0.0)]
    assert clusters(rows) == [1, 1, 2]


# --- step 2: the flashes within T1 and D1 of the centroid --------------------------

def test_step_2_brings_in_a_flash_within_d1_of_the_centroid():
    """Fig. 1: C is 14 km from the seed but 10 km from the centroid of A and B
    (30 s, 4 km)."""
    rows = [(0.0, 0.0, 0.0), (60.0, 8000.0, 0.0), (120.0, 14000.0, 0.0)]
    assert clusters(rows) == [1, 1, 1]
    rows[2] = (120.0, 14000.001, 0.0)
    assert clusters(rows) == [1, 1, 2]


def test_step_2_looks_both_ways_in_time():
    """C, earlier than the centroid of A and B (300 s, 4 km), is 13 km from the seed and
    9 km from the centroid."""
    rows = [(0.0, 0.0, 0.0), (100.0, 13000.0, 0.0), (T1, 8000.0, 0.0)]
    assert clusters(rows) == [1, 1, 1]


def test_step_2_is_one_pass():
    """D is 13 km from the centroid of A and B and joins nothing, although the centroid
    of A, B and C (60 s, 7.3 km), had it been taken again, is 9.7 km from it."""
    rows = [(0.0, 0.0, 0.0), (60.0, 8000.0, 0.0), (120.0, 14000.0, 0.0), (180.0, 17000.0, 0.0)]
    assert clusters(rows) == [1, 1, 1, 2]


# --- step 3: clusters whose centroids are within T2 and D2 -------------------------

def test_centroids_at_d2_and_t2_join_and_over_do_not():
    assert run([(0.0, 0.0, 0.0), (T2, D2, 0.0)]).label.tolist() == [1, 1]
    assert run([(0.0, 0.0, 0.0), (T2 + 0.001, D2, 0.0)]).label.tolist() == [1, 2]
    assert run([(0.0, 0.0, 0.0), (T2, D2 + 0.001, 0.0)]).label.tolist() == [1, 2]


def test_step_3_chains_centroids():
    """Three clusters 15 min and 25 km apart in a line: A and C, 30 min and 50 km apart,
    are joined through B."""
    rows = [(0.0, 0.0, 0.0), (900.0, 25000.0, 0.0), (1800.0, 50000.0, 0.0)]
    result = run(rows)
    assert result.label.tolist() == [1, 1, 1]
    assert result.summary["clusters_total"] == 3


def test_step_3_takes_the_centroid_of_the_whole_cluster():
    """A, B and C (step 2) are one cluster, centred at (60 s, 7.3 km). E, a cluster of its
    own, is 28.7 km from it, but 32 km from the centroid of A and B alone."""
    rows = [(0.0, 0.0, 0.0), (60.0, 8000.0, 0.0), (120.0, 14000.0, 0.0), (700.0, 36000.0, 0.0)]
    assert clusters(rows) == [1, 1, 1, 2]
    assert run(rows).label.tolist() == [1, 1, 1, 1]


def test_labels_follow_each_storms_first_flash_from_first_label():
    rows = [
        (0.0, 0.0, 0.0),         # storm A
        (60.0, 100000.0, 0.0),   # storm B
        (900.0, 25000.0, 0.0),   # a cluster of its own, joined to A by step 3
        (5000.0, 0.0, 0.0),      # storm C, long after
    ]
    result = run(rows, first_label=5)
    assert result.label.tolist() == [5, 6, 5, 7]
    assert result.next_label == 8


def test_first_label_must_be_a_positive_integer():
    with pytest.raises(ValueError):
        run([], first_label=0)


# --- N_min and the summary ---------------------------------------------------------

def sized_storms(sizes):
    """One storm per size, each in its own quiet period (gaps of an hour)."""
    rows = []
    t = 0.0
    for size in sizes:
        for _ in range(size):
            rows.append((t, 0.0, 0.0))
            t += 1.0
        t += 3600.0
    return rows


def test_by_default_storms_of_fewer_than_10_flashes_are_not_kept():
    result = two_phase_time_distance(make_flashes(sized_storms([9, 10])), TwoPhaseParameters())
    assert result.kept_labels.tolist() == [2]


def test_n_min_keeps_only_large_storms_and_the_summary_adds_up():
    result = run(sized_storms([1, 2, 3, 5, 1]), min_flashes=3)
    assert result.kept_labels.tolist() == [3, 4]
    assert result.kept_flash_mask().sum() == 8
    assert result.summary == {"flashes_total": 12, "flashes_kept": 8, "cells_total": 5,
                              "cells_kept": 2, "clusters_total": 5}
    json.dumps(result.summary)


def test_n_min_counts_the_flashes_of_the_storm_not_of_its_clusters():
    """Three clusters of two flashes, chained by step 3: one storm of six."""
    rows = [(t + dt, x, 0.0) for t, x in ((0.0, 0.0), (900.0, 25000.0), (1800.0, 50000.0))
            for dt in (0.0, 1.0)]
    result = run(rows, min_flashes=5)
    assert result.kept_labels.tolist() == [1]
    assert result.summary["clusters_total"] == 3


def test_empty_input():
    result = run([])
    assert result.label.tolist() == []
    assert result.kept_labels.tolist() == []
    assert result.next_label == 1
    assert result.summary == {"flashes_total": 0, "flashes_kept": 0, "cells_total": 0,
                              "cells_kept": 0, "clusters_total": 0}


# --- the storms are the article's, however they are found --------------------------

def literal(rows):
    """The article's three steps, written as plainly as possible (``rows`` in time order)."""
    remaining = list(range(len(rows)))
    found = []
    while remaining:
        seed = remaining[0]
        ts, xs, ys = rows[seed]
        members = [i for i in remaining
                   if abs(rows[i][0] - ts) <= T1 and math.hypot(rows[i][1] - xs, rows[i][2] - ys) <= D1]
        remaining = [i for i in remaining if i not in members]
        tc, xc, yc = (sum(rows[i][k] for i in members) / len(members) for k in range(3))
        extra = [i for i in remaining
                 if abs(rows[i][0] - tc) <= T1 and math.hypot(rows[i][1] - xc, rows[i][2] - yc) <= D1]
        remaining = [i for i in remaining if i not in extra]
        found.append(members + extra)
    centroids = [tuple(sum(rows[i][k] for i in members) / len(members) for k in range(3))
                 for members in found]
    group = list(range(len(found)))

    def root(i):
        while group[i] != i:
            i = group[i]
        return i

    for i, (ti, xi, yi) in enumerate(centroids):
        for j, (tj, xj, yj) in enumerate(centroids[i + 1:], i + 1):
            if abs(tj - ti) <= T2 and math.hypot(xj - xi, yj - yi) <= D2:
                group[max(root(i), root(j))] = min(root(i), root(j))
    numbers = {}
    label = [0] * len(rows)
    for cluster, members in enumerate(found):
        for i in members:
            label[i] = numbers.setdefault(root(cluster), len(numbers) + 1)
    return label, len(found)


@pytest.mark.parametrize("seed", [0, 1, 2])
def test_the_storms_are_the_articles_three_steps(seed):
    rows = synthetic_day(seed)
    result = run(rows)
    label, found = literal(rows)
    assert result.label.tolist() == label
    assert result.summary["clusters_total"] == found
    assert 1 < result.summary["cells_total"] < found < len(rows)


@pytest.mark.parametrize("limits", [{}, {"cluster_time_difference_min": 30.0}],
                         ids=["T2 longer", "T1 longer"])
def test_chunked_and_unchunked_runs_are_identical(limits):
    flashes = make_flashes(synthetic_day(seed=4))
    params = TwoPhaseParameters(**{**LIMITS, "min_flashes": 5, **limits})
    whole = two_phase_time_distance(flashes, params)
    gap_s = 60.0 * max(params.cluster_time_difference_min, params.storm_time_difference_min)
    chunks = split_at_gaps(flashes.t, gap_s)
    assert len(chunks) > 1
    labels, kept = [], []
    summary = None
    next_label = 1
    for chunk in chunks:
        part = two_phase_time_distance(flashes.chunk(chunk), params, first_label=next_label)
        next_label = part.next_label
        labels.append(part.label)
        kept.append(part.kept_labels)
        summary = part.summary if summary is None else merge_summaries(summary, part.summary)
    assert np.array_equal(np.concatenate(labels), whole.label)
    assert np.array_equal(np.concatenate(kept), whole.kept_labels)
    assert summary == whole.summary
    assert next_label == whole.next_label


def test_result_arrays_are_read_only():
    result = run([(0.0, 0.0, 0.0)])
    with pytest.raises(ValueError):
        result.label[0] = 5
    with pytest.raises(ValueError):
        result.kept_labels[0] = 5


@pytest.mark.parametrize("rows", [[], synthetic_day(seed=3)], ids=["empty", "day"])
def test_the_computation_time_is_returned_out_of_the_summary(rows):
    result = run(rows)
    for seconds in (result.wall_time_s, result.cpu_time_s):
        assert isinstance(seconds, float)
        assert math.isfinite(seconds) and seconds >= 0.0
    assert not {"wall_time_s", "cpu_time_s"} & result.summary.keys()


# --- parameters --------------------------------------------------------------------

def test_defaults_are_the_articles_and_to_dict_is_complete():
    params = TwoPhaseParameters()
    assert params.to_dict() == {
        "cluster_distance_km": 14.5,
        "cluster_time_difference_min": 38.0,
        "storm_distance_km": 37.0,
        "storm_time_difference_min": 42.0,
        "min_flashes": 10,
        "srid": 25831,
    }
    assert json.loads(json.dumps(params.to_dict())) == params.to_dict()
    assert ALGORITHM == "TIME_DISTANCE_HAYWARD_2023"


def test_the_limits_are_given_in_km_and_minutes():
    """Two flashes 12 km and 15 min apart."""
    rows = [(0.0, 0.0, 0.0), (900.0, 12000.0, 0.0)]
    assert clusters(rows) == [1, 2]
    assert clusters(rows, cluster_distance_km=12.0, cluster_time_difference_min=15.0) == [1, 1]
    assert run(rows, storm_time_difference_min=14.0).label.tolist() == [1, 2]
    assert run(rows, storm_distance_km=11.0).label.tolist() == [1, 2]


def test_numbers_are_normalised_so_equal_configurations_compare_equal():
    a = TwoPhaseParameters(cluster_distance_km=10, cluster_time_difference_min=38,
                           storm_distance_km=37, storm_time_difference_min=42,
                           min_flashes=np.int64(10))
    b = TwoPhaseParameters(cluster_distance_km=10.0, cluster_time_difference_min=38.0,
                           storm_distance_km=37.0, storm_time_difference_min=42.0, min_flashes=10)
    assert a == b
    assert a.to_dict() == b.to_dict()
    assert all(isinstance(a.to_dict()[name], float) for name in (
        "cluster_distance_km", "cluster_time_difference_min", "storm_distance_km",
        "storm_time_difference_min"))
    assert isinstance(a.to_dict()["min_flashes"], int)


@pytest.mark.parametrize("parameters", [
    {"cluster_distance_km": 0},
    {"cluster_distance_km": -1.0},
    {"cluster_distance_km": float("nan")},
    {"cluster_distance_km": "10"},
    {"cluster_distance_km": True},
    {"cluster_time_difference_min": 0.0},
    {"cluster_time_difference_min": float("inf")},
    {"storm_distance_km": 0.0},
    {"storm_distance_km": "37"},
    {"storm_time_difference_min": -42.0},
    {"storm_time_difference_min": float("nan")},
    {"min_flashes": 0},
    {"min_flashes": 1.5},
    {"min_flashes": True},
    {"srid": 0},
    {"srid": "25831"},
])
def test_invalid_parameters(parameters):
    with pytest.raises(ValueError):
        TwoPhaseParameters(**parameters)
