#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The comparison of several gap statistic summaries (strata): the matrix of the worst loss
and the bars of each stratum's loss at each candidate, drawn off-screen."""

import itertools
import struct

import matplotlib
import numpy as np
import pandas as pd
import pytest

from matplotlib import font_manager
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.colors import to_hex

from gisfire_experiments.thunderstorms import gap_chart
from gisfire_experiments.thunderstorms import gap_comparison as comparison
from gisfire_experiments.thunderstorms.gap_statistic import SUMMARY_COLUMNS

matplotlib.use("Agg")

#: The time-distance clustering's parameters, in a small grid listed out of order.
TD = {"max_distance_km": ["10", "2", "5"], "max_time_difference_min": ["16", "60", "4"]}

#: The grid of the Catalonia sweep (15 D × 16 T).
CATALONIA = {"max_distance_km": ["2", "4", "5", "6", "8", "10", "12", "13", "14", "15", "16",
                                 "17", "20", "25", "30"],
             "max_time_difference_min": ["2", "4", "5", "6", "8", "10", "12", "13", "14", "15",
                                         "16", "17", "18", "20", "30", "60"]}

#: Cellsearch's four parameters, C off (empty) included.
CS = {"attraction_radius_km": ["10", "15"], "max_waiting_time_min": ["10", "15"],
      "inertia": ["10", "20"], "time_distance_limit_min_km": [np.nan, "5"]}

ORANGE, GREEN, VERMILLION = "#e69f00", "#009e73", "#d55e00"
WHITE, BLACK = "#ffffff", "#0b0b0b"

#: Three strata on TD, as (D, T): median gap. Elsewhere 10.
#: q1's largest is 50 at D 2 T 4, q2's 40 at D 5 T 16, q3's 80 at D 10 T 60.
STRATA = {
    "q1": {("2", "4"): 50.0, ("5", "16"): 45.0, ("10", "16"): 40.0},
    "q2": {("5", "16"): 40.0, ("2", "4"): 30.0, ("10", "16"): 36.0},
    "q3": {("10", "60"): 80.0, ("5", "16"): 72.0, ("10", "16"): 60.0, ("2", "4"): 40.0},
}


def summary(levels=TD, median=None, n=30) -> pd.DataFrame:
    """A summary as ``gap_statistic`` writes it and ``gap_chart.read`` reads it (parameters as
    text, an empty level as NaN). ``median`` maps a combination (a dict of its levels) to its
    median gap; by default 10 + its row."""
    rows = []
    for i, values in enumerate(itertools.product(*levels.values())):
        combination = dict(zip(levels, values))
        m = median(combination) if median else 10.0 + i
        rows.append({**combination, "n": n, "mean": m, "median": m, "q1": m - 5.0,
                     "q3": m + 5.0, "iqr": 10.0, "min": m - 10.0, "max": m + 10.0,
                     "episodes_best": 0.0, "bootstrap_best": 0.0})
    return pd.DataFrame(rows, columns=[*levels, *SUMMARY_COLUMNS])


def stratum(values: dict, levels=TD) -> pd.DataFrame:
    """A time-distance summary of median gaps ``values`` by (D, T), 10 elsewhere."""
    return summary(levels, median=lambda c: values.get(
        (c["max_distance_km"], c["max_time_difference_min"]), 10.0))


def strata() -> list[pd.DataFrame]:
    return [stratum(values) for values in STRATA.values()]


def loss(name, d, t) -> float:
    """``name``'s loss at D ``d``, T ``t``, in % of its largest median gap."""
    values = STRATA[name]
    largest = max(values.values())
    return 100.0 * (largest - values.get((d, t), 10.0)) / largest


def markers(ax, marker) -> list:
    return [line for line in ax.lines if line.get_marker() == marker]


def at(line) -> tuple[float, float]:
    return float(line.get_xdata()[0]), float(line.get_ydata()[0])


def png_size(path) -> tuple[int, int, float]:
    """Width and height in pixels, and resolution in dots per inch, from the PNG's chunks."""
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    width, height = struct.unpack(">II", data[16:24])
    at_ = data.index(b"pHYs")
    per_metre = struct.unpack(">I", data[at_ + 4:at_ + 8])[0]
    return width, height, per_metre * 0.0254


# --- the losses ---------------------------------------------------------------------------

def test_each_stratum_loses_a_share_of_its_largest_median_gap():
    algorithm, medians = comparison.median_table(strata(), list(STRATA))
    assert algorithm == "time_distance_galanaki"
    losses = comparison.loss_table(medians)
    assert list(losses.columns) == ["q1", "q2", "q3"]
    assert len(losses) == 9
    for name in STRATA:
        for d, t in itertools.product(TD["max_distance_km"], TD["max_time_difference_min"]):
            assert losses.loc[(float(d), float(t)), name] == pytest.approx(loss(name, d, t))
    assert losses.loc[(2.0, 4.0), "q1"] == 0.0


def test_the_common_value_has_the_smallest_worst_loss_and_ties_are_all_kept():
    _, medians = comparison.median_table(strata(), list(STRATA))
    losses = comparison.loss_table(medians)
    # Worst losses: D 5 T 16 -> 10 % (q1), D 10 T 16 -> 25 % (q3), ...
    assert comparison.common_cells(losses) == [(5.0, 16.0)]
    tie = [stratum({("2", "4"): 50.0, ("5", "16"): 50.0}), stratum({("2", "4"): 20.0,
                                                                     ("5", "16"): 20.0})]
    _, medians = comparison.median_table(tie, ["a", "b"])
    assert comparison.common_cells(comparison.loss_table(medians)) == [(2.0, 4.0), (5.0, 16.0)]


def test_the_candidates_are_the_maxima_then_the_common_value_then_the_default_each_once():
    _, medians = comparison.median_table(strata(), list(STRATA))
    losses = comparison.loss_table(medians)
    assert comparison.candidates(losses, (10.0, 16.0)) == [
        ((2.0, 4.0), []), ((5.0, 16.0), ["common"]), ((10.0, 60.0), []),
        ((10.0, 16.0), ["default"])]
    # The default on the common value: one candidate with both tags.
    assert comparison.candidates(losses, (5.0, 16.0)) == [
        ((2.0, 4.0), []), ((5.0, 16.0), ["common", "default"]), ((10.0, 60.0), [])]
    # No default in the grid.
    assert comparison.candidates(losses, None) == [
        ((2.0, 4.0), []), ((5.0, 16.0), ["common"]), ((10.0, 60.0), [])]


# --- the matrix ---------------------------------------------------------------------------

def test_the_matrix_has_the_worst_loss_on_a_fixed_0_to_40_scale_dark_at_0():
    matrix, _ = comparison.charts(strata(), list(STRATA))
    ax = matrix.axes[0]
    image = ax.images[0]
    assert (image.norm.vmin, image.norm.vmax) == (0.0, 40.0)
    # Rows: T 4, 16, 60 (bottom to top); columns: D 2, 5, 10. Above 40 % drawn as 40.
    expected = [[min(40.0, max(loss(name, d, t) for name in STRATA)) for d in ("2", "5", "10")]
                for t in ("4", "16", "60")]
    assert np.asarray(image.get_array()) == pytest.approx(np.array(expected))
    assert to_hex(image.cmap(0.0)) == "#08306b"
    assert to_hex(image.cmap(1.0)) == "#f7fbff"
    assert (ax.get_xlabel(), ax.get_ylabel()) == ("D (km)", "T (min)")
    assert [t.get_text() for t in ax.get_xticklabels()] == ["2", "5", "10"]
    assert [t.get_text() for t in ax.get_yticklabels()] == ["4", "16", "60"]
    assert len(ax.texts) == 0 and ax.get_legend() is None


def test_the_matrix_has_the_gap_matrix_s_geometry_and_colour_bar():
    matrix, _ = comparison.charts(strata(), list(STRATA))
    reference, _ = gap_chart.charts(strata()[0], width=8)
    for ours, theirs in zip(matrix.axes, reference.axes):
        assert ours.get_position().bounds == pytest.approx(theirs.get_position().bounds)
    bar = matrix.axes[1]
    assert bar.get_yticks().tolist() == [0.0, 10.0, 20.0, 30.0, 40.0]
    assert bar.get_ylabel() == "Largest gap lost, worst stratum (%)"
    matrix, _ = comparison.charts(strata(), list(STRATA), language="ca")
    assert matrix.axes[1].get_ylabel() == "Gap màxim perdut, pitjor estrat (%)"


def test_a_circle_on_each_maximum_a_star_on_the_common_value_a_diamond_on_the_default():
    matrix, _ = comparison.charts(strata(), list(STRATA))
    ax = matrix.axes[0]
    circles = {to_hex(line.get_markerfacecolor()): line for line in markers(ax, "o")}
    assert set(circles) == {ORANGE, GREEN, VERMILLION}       # no blues on the blue matrix
    assert at(circles[ORANGE]) == (0.0, 0.0)          # q1: D 2, T 4
    assert at(circles[GREEN]) == (1.0, 1.0)           # q2: D 5, T 16
    assert at(circles[VERMILLION]) == (2.0, 2.0)      # q3: D 10, T 60
    assert all(to_hex(line.get_markeredgecolor()) == WHITE for line in circles.values())
    (star,) = markers(ax, "*")
    assert at(star) == (1.0, 1.0)
    (diamond,) = markers(ax, "D")
    assert at(diamond) == (2.0, 1.0)                  # the default: D 10, T 16
    for line in (star, diamond):
        assert to_hex(line.get_markerfacecolor()) == WHITE
        assert to_hex(line.get_markeredgecolor()) == BLACK
    # q2's circle shares its cell with the star: larger, behind it.
    assert circles[GREEN].get_markersize() == comparison.MAXIMUM_PT + comparison.AROUND_PT
    assert circles[ORANGE].get_markersize() == comparison.MAXIMUM_PT
    assert circles[GREEN].get_zorder() < star.get_zorder()
    assert star.get_markersize() == comparison.COMMON_PT


def test_markers_on_one_cell_are_concentric_the_first_drawn_the_largest():
    # q1 and q2 share their maximum (D 2, T 4), which is also the common value and the
    # default's cell is elsewhere.
    data = [stratum({("2", "4"): 50.0}), stratum({("2", "4"): 40.0})]
    matrix, _ = comparison.charts(data, ["q1", "q2"])
    ax = matrix.axes[0]
    first, second = markers(ax, "o")
    (star,) = markers(ax, "*")
    assert at(first) == at(second) == at(star) == (0.0, 0.0)
    assert first.get_markersize() == comparison.MAXIMUM_PT + 2 * comparison.AROUND_PT
    assert second.get_markersize() == comparison.MAXIMUM_PT + comparison.AROUND_PT
    assert first.get_zorder() < second.get_zorder() < star.get_zorder()


def test_no_diamond_for_a_default_not_in_the_grid():
    levels = {"max_distance_km": ["2", "5"], "max_time_difference_min": ["16", "4"]}
    data = [stratum({("2", "4"): 50.0}, levels), stratum({("5", "16"): 40.0}, levels)]
    matrix, bars = comparison.charts(data, ["q1", "q2"])
    assert markers(matrix.axes[0], "D") == []
    labels = [t.get_text() for t in bars.axes[0].get_xticklabels()]
    assert not any("ref." in label for label in labels)


# --- the bars -----------------------------------------------------------------------------

def test_a_bar_per_stratum_and_candidate_its_height_the_loss():
    _, bars = comparison.charts(strata(), list(STRATA))
    ax = bars.axes[0]
    candidates = [("2", "4"), ("5", "16"), ("10", "60"), ("10", "16")]
    slot = comparison.GROUP_WIDTH / 3
    for k, (name, color) in enumerate(zip(STRATA, (ORANGE, GREEN, VERMILLION))):
        container = ax.containers[k]
        assert container.get_label() == name
        assert [patch.get_height() for patch in container] == pytest.approx(
            [loss(name, d, t) for d, t in candidates])
        assert {to_hex(patch.get_facecolor()) for patch in container} == {color}
        centres = [patch.get_x() + patch.get_width() / 2.0 for patch in container]
        assert centres == pytest.approx([g + (k - 1) * slot for g in range(4)])
        assert container[0].get_width() == pytest.approx(slot * comparison.BAR_SHARE)
    # A gap between the bars of a group: they do not touch.
    for left, right in zip(ax.containers[0], ax.containers[1]):
        assert left.get_x() + left.get_width() < right.get_x()
    assert ax.get_ylim()[0] == 0.0
    assert ax.get_ylabel() == "Largest gap lost (%)"


def test_the_groups_are_labelled_by_their_values_and_tags():
    _, bars = comparison.charts(strata(), list(STRATA))
    assert [t.get_text() for t in bars.axes[0].get_xticklabels()] == [
        "D 2 km\nT 4 min", "D 5 km\nT 16 min\n(common)", "D 10 km\nT 60 min",
        "D 10 km\nT 16 min\n(ref.)"]
    _, bars = comparison.charts(strata(), list(STRATA), language="ca")
    assert [t.get_text() for t in bars.axes[0].get_xticklabels()][1] == \
        "D 5 km\nT 16 min\n(comú)"
    assert bars.axes[0].get_ylabel() == "Gap màxim perdut (%)"


def test_a_zero_is_written_over_each_empty_bar():
    _, bars = comparison.charts(strata(), list(STRATA))
    ax = bars.axes[0]
    zeros = sorted((round(t.get_position()[0], 6), t.get_position()[1]) for t in ax.texts)
    width = comparison.GROUP_WIDTH / 3
    # q1 at its maximum (group 0), q2 at its (group 1), q3 at its (group 2).
    assert [t.get_text() for t in ax.texts] == ["0", "0", "0"]
    assert zeros == [(round(g + (k - 1) * width, 6), 0.0) for g, k in ((0, 0), (1, 1), (2, 2))]


def test_the_legend_is_one_row_of_the_names_above_the_bars():
    _, bars = comparison.charts(strata(), ["q1", "q2–q3", "q4"])
    legend = bars.axes[0].get_legend()
    assert [t.get_text() for t in legend.get_texts()] == ["q1", "q2–q3", "q4"]
    canvas = FigureCanvasAgg(bars)
    canvas.draw()
    renderer = canvas.get_renderer()
    rows = {round(t.get_window_extent(renderer).y0, 3) for t in legend.get_texts()}
    assert len(rows) == 1
    assert legend.get_window_extent(renderer).y0 >= \
        bars.axes[0].get_window_extent(renderer).y1


def test_the_y_axis_has_a_decimal_comma_in_catalan():
    # No default in the grid: the tallest bar is 2 %, ticked in halves.
    levels = {"max_distance_km": ["2", "5"], "max_time_difference_min": ["16", "4"]}
    data = [stratum({("2", "4"): 50.0, ("5", "16"): 49.0}, levels),
            stratum({("5", "16"): 50.0, ("2", "4"): 49.0}, levels)]
    _, bars = comparison.charts(data, ["a", "b"], language="ca")
    ax = bars.axes[0]
    canvas = FigureCanvasAgg(bars)
    canvas.draw()
    shown = [t.get_text() for t in ax.get_yticklabels() if t.get_text()]
    assert any("," in text for text in shown) and not any("." in text for text in shown)


# --- refusals -----------------------------------------------------------------------------

@pytest.mark.parametrize("data, names, message", [
    ([stratum({})], ["q1"], "2 to 5 summaries"),
    ([stratum({})] * 6, ["a", "b", "c", "d", "e", "f"], "2 to 5 summaries"),
    ([stratum({})] * 2, ["a"], "one name per summary"),
    ([stratum({})] * 2, ["a", "a"], "different names"),
    ([summary(CS)] * 2, ["a", "b"], "two parameters only"),
    ([stratum({}), summary(CS)], ["a", "b"], "different algorithms"),
    ([stratum({}), stratum({}, {"max_distance_km": ["2", "5"],
                               "max_time_difference_min": ["16", "4"]})], ["a", "b"],
     "same combinations"),
    ([stratum({}), summary({"max_distance_km": ["10"], "max_time_difference_min": ["16"]})],
     ["a", "b"], "one combination"),
    ([stratum({}), summary(median=lambda c: 0.0)], ["a", "b"], "not above 0"),
])
def test_the_refusals(data, names, message):
    with pytest.raises(ValueError, match=message):
        comparison.charts(data, names)


# --- the script ---------------------------------------------------------------------------

def write(tmp_path, frames, stems=("q1", "q2q3", "q4")) -> list[str]:
    paths = []
    for frame, stem in zip(frames, stems):
        path = tmp_path / f"time_distance_galanaki_MeteoCat_gap_catalunya-100-{stem}_gap_summary.csv"
        frame.to_csv(path, index=False)
        paths.append(str(path))
    return paths


PREFIX = "time_distance_galanaki_MeteoCat_gap_catalunya-100"


def test_the_pngs_are_8_cm_wide_at_600_dpi_named_after_the_first_file(tmp_path):
    paths = write(tmp_path, strata())
    assert comparison.main(paths) == 0
    assert comparison.main([*paths, "--language", "ca"]) == 0
    for language in ("en", "ca"):
        for kind, size in (("matrix", (1890, 1890)), ("bars", (1890, 1417))):
            width, height, dpi = png_size(tmp_path / f"{PREFIX}_loss_{kind}_8cm_{language}.png")
            assert (width, height) == size
            assert dpi == pytest.approx(600.0, abs=0.1)


def test_the_names_come_from_the_files_or_from_names(tmp_path, monkeypatch):
    paths = write(tmp_path, strata())
    seen = []
    original = comparison.charts
    monkeypatch.setattr(comparison, "charts", lambda data, names, language="en": (
        seen.append(names) or original(data, names, language)))
    assert comparison.main(paths) == 0
    assert comparison.main([*paths, "--names", "q1", "q2–q3", "q4"]) == 0
    assert seen == [["q1", "q2q3", "q4"], ["q1", "q2–q3", "q4"]]
    assert comparison.split_stem(tmp_path / "plain_gap_summary.csv") == ("plain", "plain")


def test_the_pngs_go_to_the_output_dir(tmp_path):
    paths = write(tmp_path, strata())
    assert comparison.main([*paths, "--output-dir", str(tmp_path / "figures")]) == 0
    assert sorted(path.name for path in (tmp_path / "figures").iterdir()) == [
        f"{PREFIX}_loss_bars_8cm_en.png", f"{PREFIX}_loss_matrix_8cm_en.png"]


def test_nothing_is_cut(tmp_path):
    peaks = [("13", "13"), ("10", "12"), ("8", "10")]
    data = [stratum({peak: 60.0, ("10", "16"): 50.0, ("10", "12"): 57.0}, CATALONIA)
            for peak in peaks]
    for language in ("en", "ca"):
        for figure in comparison.charts(data, ["q1", "q2–q3", "q4"], language):
            canvas = FigureCanvasAgg(figure)
            canvas.draw()               # places the labels
            # What is drawn (ticks past the axis' limits are not), legend and colour bar
            # included, in inches.
            drawn = figure.get_tightbbox(canvas.get_renderer())
            box = figure.bbox_inches
            assert box.x0 <= drawn.x0 and drawn.x1 <= box.x1
            assert box.y0 <= drawn.y0 and drawn.y1 <= box.y1


def test_the_log_names_the_maxima_the_common_value_and_the_bars(tmp_path, caplog):
    paths = write(tmp_path, strata())
    caplog.set_level("INFO")
    assert comparison.main([*paths, "--names", "q1", "q2", "q3"]) == 0
    assert "Largest median gap of q1: 50.00 points at D 2 km, T 4 min" in caplog.text
    assert "Common value D 5 km, T 16 min: worst loss 10.00 % (q1)" in caplog.text
    assert "D 10 km, T 16 min: q1 20.0 %, q2 10.0 %, q3 25.0 %" in caplog.text
    assert f"{PREFIX}_loss_matrix_8cm_en.png" in caplog.text


def test_a_default_not_in_the_grid_is_logged(tmp_path, caplog):
    levels = {"max_distance_km": ["2", "5"], "max_time_difference_min": ["16", "4"]}
    paths = write(tmp_path, [stratum({("2", "4"): 50.0}, levels),
                             stratum({("5", "16"): 40.0}, levels)])
    caplog.set_level("INFO")
    assert comparison.main(paths) == 0
    assert "Default D 10 km, T 16 min: not in the grid" in caplog.text


def test_a_refusal_is_reported_and_nothing_written(tmp_path, caplog):
    paths = write(tmp_path, strata())
    assert comparison.main([*paths, "--names", "a", "b"]) == 1
    assert "one name per summary" in caplog.text
    assert not list(tmp_path.glob("*.png"))


def test_the_text_is_in_nimbus_sans():
    try:
        font_manager.findfont(font_manager.FontProperties(family=comparison.FONT),
                              fallback_to_default=False)
    except ValueError:
        pytest.skip("Nimbus Sans is not installed")
    matrix, bars = comparison.charts(strata(), list(STRATA))
    assert matrix.axes[0].xaxis.label.get_fontname() == "Nimbus Sans"
    assert bars.axes[0].yaxis.label.get_fontname() == "Nimbus Sans"
