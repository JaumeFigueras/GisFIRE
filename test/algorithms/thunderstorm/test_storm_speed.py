#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for the speeds of a thunderstorm (least squares, Hayward, lag space, local)."""

import math

import numpy as np
import pytest

from gisfire_algorithms.thunderstorm.storm_speed import MIN_FLASHES
from gisfire_algorithms.thunderstorm.storm_speed import WINDOW_S
from gisfire_algorithms.thunderstorm.storm_speed import StormSpeeds
from gisfire_algorithms.thunderstorm.storm_speed import hayward_speed
from gisfire_algorithms.thunderstorm.storm_speed import lag_space_speed
from gisfire_algorithms.thunderstorm.storm_speed import least_squares_speed
from gisfire_algorithms.thunderstorm.storm_speed import local_speeds
from gisfire_algorithms.thunderstorm.storm_speed import storm_speeds


def line(count, step_s, u_m_s, w_m_s=0.0):
    """Flashes every ``step_s`` seconds on a straight track, no scatter."""
    t = np.arange(count, dtype=np.float64) * step_s
    return t, u_m_s * t, w_m_s * t


def random_storm(seed, count=400, minutes=120, sigma_m=5000.0, u_m_s=11.0, w_m_s=-4.0):
    rng = np.random.default_rng(seed)
    t = np.sort(np.round(rng.uniform(0.0, minutes * 60.0, count)))
    x = u_m_s * t + rng.normal(0.0, sigma_m, count)
    y = w_m_s * t + rng.normal(0.0, sigma_m, count)
    return t, x, y


# --- The constants -----------------------------------------------------------

def test_the_constants_are_the_agreed_ones():
    # Jaume, 2026-12-01: 10 flashes (as N_min), a window of 30 min.
    assert MIN_FLASHES == 10
    assert WINDOW_S == 1800.0


# --- Least squares -------------------------------------------------------------

def test_least_squares_on_a_straight_track_is_its_speed():
    t, x, y = line(10, 60.0, 10.0, 5.0)
    assert least_squares_speed(t, x, y) == pytest.approx(math.sqrt(125.0), rel=1e-12)


def test_least_squares_of_equal_times_is_none():
    t = np.full(10, 3600.0)
    assert least_squares_speed(t, np.arange(10.0), np.zeros(10)) is None


def test_least_squares_does_not_depend_on_the_offsets():
    t, x, y = random_storm(1)
    reference = least_squares_speed(t, x, y)
    # Seconds since the epoch and UTM-sized coordinates (EPSG:25831).
    assert least_squares_speed(t + 1.6e9, x + 430_000.0, y + 4_600_000.0) == pytest.approx(
        reference, rel=1e-9)


# --- Hayward et al. (2023) ---------------------------------------------------------

def test_hayward_at_ten_flashes_goes_from_the_first_flash_to_the_last():
    # 10 % of 10 flashes is one: 5,400 m in 540 s, divided by 0.9 × 540 s.
    t, x, y = line(10, 60.0, 10.0)
    assert hayward_speed(t, x, y) == pytest.approx(5400.0 / (0.9 * 540.0), rel=1e-12)


def test_hayward_takes_the_first_and_last_tenth_rounded_up():
    # 30 flashes: 10 % is 3 (exactly, although 0.1 × 30 is 3.0000000000000004 in
    # floating point). Their mean times are 60 s and 1,680 s, so 16,200 m apart, over
    # 0.9 × 1,740 s.
    t, x, y = line(30, 60.0, 10.0)
    assert hayward_speed(t, x, y) == pytest.approx(16200.0 / (0.9 * 1740.0), rel=1e-12)
    # 31 flashes: 10 % is 3.1, rounded up to 4: mean times 90 s and 1,710 s.
    t, x, y = line(31, 60.0, 10.0)
    assert hayward_speed(t, x, y) == pytest.approx(16200.0 / (0.9 * 1800.0), rel=1e-12)


def test_hayward_of_a_storm_with_no_duration_is_none():
    t = np.full(10, 3600.0)
    assert hayward_speed(t, np.arange(10.0), np.zeros(10)) is None


# --- Lag space, Zandovskis et al. ----------------------------------------------------

def test_lag_space_on_a_straight_track_is_its_speed():
    t, x, y = line(12, 60.0, 6.0, 8.0)
    assert lag_space_speed(t, x, y) == pytest.approx(10.0, rel=1e-12)


def test_lag_space_is_the_least_squares_line_through_zero_over_every_pair():
    t, x, y = random_storm(2, count=150)  # three blocks of flashes: 64, 64 and 22
    s = q = 0.0
    for i in range(len(t)):
        for j in range(i + 1, len(t)):
            dt = abs(t[j] - t[i])
            ds = math.hypot(x[j] - x[i], y[j] - y[i])
            s += dt * ds
            q += dt * dt
    assert lag_space_speed(t, x, y) == pytest.approx(s / q, rel=1e-9)


def test_lag_space_of_equal_times_is_none():
    t = np.full(10, 3600.0)
    assert lag_space_speed(t, np.arange(10.0), np.zeros(10)) is None


# --- Local speeds (Jaume's centred window) --------------------------------------------

def test_local_speeds_one_per_complete_window():
    # A flash a minute for an hour (61): windows of ±15 min fit for the flashes from
    # minute 15 to minute 45, both included (31), each with 31 flashes.
    t, x, y = line(61, 60.0, 10.0)
    speeds = local_speeds(t, x, y)
    assert len(speeds) == 31
    assert speeds == pytest.approx(np.full(31, 10.0), rel=1e-9)


def test_a_window_reaching_exactly_the_first_or_last_flash_is_complete():
    # A flash every 100 s for an hour: the flashes from 900 s to 2,700 s, both
    # included, have a complete window (19 of them).
    t, x, y = line(37, 100.0, 10.0)
    assert len(local_speeds(t, x, y)) == 19


def test_a_window_includes_the_flashes_at_its_ends():
    # A flash every 180 s: ±900 s holds 5 on each side, both ends included, and the
    # flash itself: 11, enough. A flash every 200 s: 4 on each side, 9, too few.
    assert len(local_speeds(*line(41, 180.0, 10.0))) > 0
    assert len(local_speeds(*line(41, 200.0, 10.0))) == 0


def test_a_storm_shorter_than_the_window_has_no_local_speed():
    t, x, y = line(20, 60.0, 10.0)  # 19 minutes
    assert len(local_speeds(t, x, y)) == 0


def test_local_speeds_equal_a_plain_fit_over_each_window():
    t, x, y = random_storm(3)
    t = t + 1.6e9  # seconds since the epoch
    half = WINDOW_S / 2.0
    expected = []
    for i in range(len(t)):
        if t[i] - half < t[0] or t[i] + half > t[-1]:
            continue
        window = (t >= t[i] - half) & (t <= t[i] + half)
        if np.count_nonzero(window) < MIN_FLASHES:
            continue
        tw = t[window] - t[window].mean()
        u = np.sum(tw * (x[window] - x[window].mean())) / np.sum(tw * tw)
        w = np.sum(tw * (y[window] - y[window].mean())) / np.sum(tw * tw)
        expected.append(math.hypot(u, w))
    speeds = local_speeds(t, x, y)
    assert len(expected) > 100
    assert speeds == pytest.approx(np.array(expected), rel=1e-9)


def test_a_window_of_equal_times_has_no_speed():
    # Ten flashes in the same second, alone in the middle of a long storm: their
    # windows hold no other flash and no time spread, so no speed.
    t = np.concatenate([[0.0], np.full(10, 3600.0), [7200.0]])
    x = np.arange(12.0) * 1000.0
    assert len(local_speeds(t, x, np.zeros(12))) == 0


# --- The storm's speeds ------------------------------------------------------------------

def test_storm_speeds_of_a_still_storm_with_no_scatter_are_zero():
    t = np.arange(61, dtype=np.float64) * 60.0
    speeds = storm_speeds(t, np.full(61, 430_000.0), np.full(61, 4_600_000.0))
    assert speeds.least_squares_m_s == 0.0
    assert speeds.hayward_m_s == 0.0
    assert speeds.lag_space_m_s == 0.0
    assert speeds.local_count == 31
    assert (speeds.local_min_m_s, speeds.local_mean_m_s, speeds.local_median_m_s,
            speeds.local_max_m_s) == (0.0, 0.0, 0.0, 0.0)


def test_storm_speeds_gathers_the_four_methods():
    t, x, y = random_storm(4)
    speeds = storm_speeds(t, x, y)
    local = local_speeds(t, x, y)
    assert speeds == StormSpeeds(
        least_squares_m_s=least_squares_speed(t, x, y),
        hayward_m_s=hayward_speed(t, x, y),
        lag_space_m_s=lag_space_speed(t, x, y),
        local_count=len(local),
        local_min_m_s=float(local.min()),
        local_mean_m_s=float(local.mean()),
        local_median_m_s=float(np.median(local)),
        local_max_m_s=float(local.max()))
    assert all(isinstance(value, float) for value in
               (speeds.least_squares_m_s, speeds.hayward_m_s, speeds.lag_space_m_s,
                speeds.local_min_m_s, speeds.local_mean_m_s, speeds.local_median_m_s,
                speeds.local_max_m_s))


def test_storm_speeds_with_too_few_flashes_has_none():
    t, x, y = line(MIN_FLASHES - 1, 60.0, 10.0)
    assert storm_speeds(t, x, y) == StormSpeeds(None, None, None, 0, None, None, None, None)


def test_storm_speeds_with_enough_flashes_but_no_local_window():
    t, x, y = line(MIN_FLASHES, 60.0, 10.0)
    speeds = storm_speeds(t, x, y)
    assert speeds.least_squares_m_s == pytest.approx(10.0)
    assert speeds.local_count == 0
    assert speeds.local_min_m_s is None and speeds.local_max_m_s is None


def test_storm_speeds_sorts_by_time_keeping_the_given_order_on_ties():
    # Flashes A (x 0 m) and B (x 3,000 m) share the first second; eight more follow,
    # one a minute, up to x 8,000 m at 480 s. With 10 flashes Hayward's first tenth
    # is the first flash alone: A when A is given before B, B otherwise. Both are
    # given after the others, so the order by time comes from the function.
    later_t = [60.0 * k for k in range(1, 9)]
    later_x = [1000.0 * k for k in range(1, 9)]
    a_first = storm_speeds(np.array(later_t + [0.0, 0.0]), np.array(later_x + [0.0, 3000.0]),
                           np.zeros(10))
    b_first = storm_speeds(np.array(later_t + [0.0, 0.0]), np.array(later_x + [3000.0, 0.0]),
                           np.zeros(10))
    assert a_first.hayward_m_s == pytest.approx(8000.0 / (0.9 * 480.0), rel=1e-12)
    assert b_first.hayward_m_s == pytest.approx(5000.0 / (0.9 * 480.0), rel=1e-12)
    # Least squares and lag space do not depend on the order.
    assert b_first.least_squares_m_s == pytest.approx(a_first.least_squares_m_s, rel=1e-12)
    assert b_first.lag_space_m_s == pytest.approx(a_first.lag_space_m_s, rel=1e-12)


def test_storm_speeds_refuses_arrays_of_different_lengths():
    with pytest.raises(ValueError):
        storm_speeds(np.arange(10.0), np.arange(10.0), np.arange(9.0))
