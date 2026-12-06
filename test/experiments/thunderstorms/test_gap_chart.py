#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The gap statistic's two figures, the matrix of median gaps and the episodes' maxima,
drawn off-screen."""

import itertools
import struct

import matplotlib
import numpy as np
import pandas as pd
import pytest

from matplotlib import font_manager
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.colors import to_hex
from matplotlib.patches import Rectangle
from matplotlib.text import Text

from gisfire_experiments.thunderstorms import gap_chart as chart
from gisfire_experiments.thunderstorms.gap_statistic import SPEED_SUMMARY_COLUMNS
from gisfire_experiments.thunderstorms.gap_statistic import SUMMARY_COLUMNS
from gisfire_experiments.thunderstorms.sweep import SPEED_VALUES

matplotlib.use("Agg")

#: The time-distance clustering's parameters, in a small grid listed out of order.
TD = {"max_distance_km": ["10", "2", "5"], "max_time_difference_min": ["16", "60", "4"]}

#: The grid of the Catalonia sweep (15 D × 16 T).
CATALONIA = {"max_distance_km": ["2", "4", "5", "6", "8", "10", "12", "13", "14", "15", "16",
                                 "17", "20", "25", "30"],
             "max_time_difference_min": ["2", "4", "5", "6", "8", "10", "12", "13", "14", "15",
                                         "16", "17", "18", "20", "30", "60"]}

#: Cellsearch's four parameters, C off (empty) included, with its default R 15 T 15 I 20.
CS = {"attraction_radius_km": ["10", "15"], "max_waiting_time_min": ["10", "15"],
      "inertia": ["10", "20"], "time_distance_limit_min_km": [np.nan, "5"]}

ORANGE = "#e69f00"
BLACK = "#0b0b0b"


def summary(levels=TD, median=None, best=None, n=30) -> pd.DataFrame:
    """A summary as ``gap_statistic`` writes it and ``gap_chart`` reads it (parameters as
    text, an empty level as NaN): one row per combination, the last parameter changing
    fastest. ``median`` and ``best`` map a combination (a dict of its levels) to its median
    gap and its ``episodes_best``; by default 10 + its row and 0."""
    rows = []
    for i, values in enumerate(itertools.product(*levels.values())):
        combination = dict(zip(levels, values))
        m = median(combination) if median else 10.0 + i
        rows.append({**combination, "n": n, "mean": m, "median": m, "q1": m - 5.0,
                     "q3": m + 5.0, "iqr": 10.0, "min": m - 10.0, "max": m + 10.0,
                     "episodes_best": best(combination) if best else 0.0,
                     "bootstrap_best": 0.0})
    return pd.DataFrame(rows, columns=[*levels, *SUMMARY_COLUMNS])


def td(d, t):
    """A time-distance combination test: D ``d`` and T ``t``, given as text."""
    return lambda c: c["max_distance_km"] == d and c["max_time_difference_min"] == t


def boxes(ax, color) -> list[Rectangle]:
    return [p for p in ax.patches if isinstance(p, Rectangle) and p.get_fill() is False
            and to_hex(p.get_edgecolor()) == color]


def centre(rectangle) -> tuple[float, float]:
    return (rectangle.get_x() + rectangle.get_width() / 2.0,
            rectangle.get_y() + rectangle.get_height() / 2.0)


def labels(ticks) -> list[str]:
    return [tick.get_text() for tick in ticks]


def png_size(path) -> tuple[int, int, float]:
    """Width and height in pixels, and resolution in dots per inch, from the PNG's chunks."""
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    width, height = struct.unpack(">II", data[16:24])
    at = data.index(b"pHYs")
    per_metre = struct.unpack(">I", data[at + 4:at + 8])[0]
    return width, height, per_metre * 0.0254


# --- reading and levels -----------------------------------------------------------------

def test_levels_are_sorted_by_value_the_empty_one_first():
    order = chart.level_order(pd.Series(["10", "5", np.nan, "2.5", "10", np.nan]))
    assert ["off" if pd.isna(value) else value for value in order] == ["off", "2.5", "5", "10"]


def test_the_summary_is_read_with_its_levels_as_written(tmp_path):
    source = tmp_path / "cellsearch_gap_summary.csv"
    summary(CS).to_csv(source, index=False)
    data = chart.read(source)
    assert set(data["time_distance_limit_min_km"].dropna()) == {"5"}
    assert data["time_distance_limit_min_km"].isna().sum() == 8
    assert data["inertia"].tolist()[:2] == ["10", "10"]


# --- the matrix -------------------------------------------------------------------------

def test_the_matrix_has_each_median_on_a_fixed_0_to_100_scale():
    data = summary()
    matrix, _ = chart.charts(data)
    ax = matrix.axes[0]
    image = ax.images[0]
    assert (image.norm.vmin, image.norm.vmax) == (0.0, 100.0)
    # Rows: T 4, 16, 60 (bottom to top); columns: D 2, 5, 10.
    values = data.set_index(["max_time_difference_min", "max_distance_km"])["median"]
    expected = [[values[(t, d)] for d in ("2", "5", "10")] for t in ("4", "16", "60")]
    assert np.asarray(image.get_array()).tolist() == expected
    assert to_hex(image.cmap(0.0)) == "#f7fbff"
    assert to_hex(image.cmap(1.0)) == "#08306b"


def test_the_matrix_and_the_maxima_use_d_and_t_by_default():
    matrix, maxima = chart.charts(summary(), width=8)
    for ax in (matrix.axes[0], maxima.axes[0]):
        assert ax.get_xlabel() == "D (km)"
        assert ax.get_ylabel() == "T (min)"
        assert labels(ax.get_xticklabels()) == ["2", "5", "10"]
        assert labels(ax.get_yticklabels()) == ["4", "16", "60"]


def test_a_median_below_0_is_drawn_as_0_and_written_as_it_is():
    data = summary(median=lambda c: -3.4 if td("2", "4")(c) else 50.0)
    matrix, _ = chart.charts(data, width=8)
    ax = matrix.axes[0]
    assert np.asarray(ax.images[0].get_array())[0, 0] == 0.0
    texts = {(t.get_position()): t.get_text() for t in ax.texts}
    assert texts[(0, 0)] == "-3"


def test_the_orange_box_marks_the_largest_median_and_each_cell_of_a_tie():
    matrix, _ = chart.charts(summary(median=lambda c: 90.0 if td("5", "16")(c) else 20.0))
    assert [centre(box) for box in boxes(matrix.axes[0], ORANGE)] == [pytest.approx((1.0, 1.0))]
    tie = summary(median=lambda c: 90.0 if c["max_time_difference_min"] == "60"
                  and c["max_distance_km"] in ("2", "10") else 20.0)
    matrix, _ = chart.charts(tie)
    assert sorted(centre(box) for box in boxes(matrix.axes[0], ORANGE)) == [
        pytest.approx((0.0, 2.0)), pytest.approx((2.0, 2.0))]


def test_the_default_has_a_thin_near_black_box():
    matrix, _ = chart.charts(summary(median=lambda c: 90.0 if td("2", "4")(c) else 20.0))
    ax = matrix.axes[0]
    (default,) = boxes(ax, BLACK)
    (maximum,) = boxes(ax, ORANGE)
    assert centre(default) == pytest.approx((2.0, 1.0))      # D 10, T 16
    assert default.get_linewidth() < maximum.get_linewidth()


def test_a_default_on_the_maximum_has_its_box_inside_the_orange_one():
    matrix, _ = chart.charts(summary(median=lambda c: 90.0 if td("10", "16")(c) else 20.0))
    ax = matrix.axes[0]
    (default,) = boxes(ax, BLACK)
    (maximum,) = boxes(ax, ORANGE)
    assert centre(default) == pytest.approx(centre(maximum))
    assert default.get_width() < maximum.get_width()
    assert default.get_height() < maximum.get_height()


def test_no_box_for_a_default_not_in_the_grid():
    levels = {"max_distance_km": ["2", "5"], "max_time_difference_min": ["16", "4"]}
    matrix, _ = chart.charts(summary(levels))
    assert boxes(matrix.axes[0], BLACK) == []
    assert len(boxes(matrix.axes[0], ORANGE)) == 1


def test_numbers_at_8_cm_all_near_black_and_none_at_5_cm():
    data = summary(median=lambda c: 100.0 if td("10", "60")(c) else 1.6)
    matrix, _ = chart.charts(data, width=8)
    texts = {t.get_position(): t for t in matrix.axes[0].texts}
    assert len(texts) == 9
    assert texts[(2, 2)].get_text() == "100"
    assert texts[(0, 0)].get_text() == "2"
    assert {to_hex(t.get_color()) for t in texts.values()} == {BLACK}
    matrix, _ = chart.charts(data, width=5)
    assert len(matrix.axes[0].texts) == 0


def test_the_colour_bar_is_labelled_and_ticked_by_width_and_language():
    matrix, _ = chart.charts(summary(), width=5)
    bar = matrix.axes[1]
    assert bar.get_ylabel() == "Median gap (points)"
    assert bar.get_yticks().tolist() == [0.0, 50.0, 100.0]
    matrix, _ = chart.charts(summary(), width=8, language="ca")
    bar = matrix.axes[1]
    assert bar.get_ylabel() == "Gap medià (punts)"
    assert bar.get_yticks().tolist() == [0.0, 25.0, 50.0, 75.0, 100.0]


def test_at_8_cm_every_level_is_labelled_and_at_5_cm_every_kth_level_apart():
    data = summary(CATALONIA)
    for width in (5, 8):
        steps = []
        for figure in chart.charts(data, width=width):
            ax = figure.axes[0]
            canvas = FigureCanvasAgg(figure)
            canvas.draw()               # places the labels
            renderer = canvas.get_renderer()
            for ticks, levels, side in ((ax.get_xticklabels(), CATALONIA["max_distance_km"], 0),
                                        (ax.get_yticklabels(),
                                         CATALONIA["max_time_difference_min"], 1)):
                shown = labels(ticks)
                if width == 8:
                    assert shown == levels
                else:
                    step = levels.index(shown[1])
                    assert step > 1 and shown == levels[::step]
                    steps.append(step)
                extents = [tick.get_window_extent(renderer) for tick in ticks]
                for a, b in zip(extents, extents[1:]):
                    assert (a.x1 < b.x0) if side == 0 else (a.y1 < b.y0)
        if width == 5:
            # The maxima's wider cells may label more levels across, never fewer.
            (matrix_x, matrix_y, maxima_x, maxima_y) = steps
            assert maxima_x <= matrix_x and maxima_y == matrix_y


# --- the maxima -------------------------------------------------------------------------

def test_one_bubble_per_cell_with_a_maximum_its_area_proportional_to_the_count():
    counts = {("2", "4"): 4.0, ("10", "16"): 1.0, ("5", "60"): 2.5}
    data = summary(best=lambda c: counts.get((c["max_distance_km"],
                                             c["max_time_difference_min"]), 0.0))
    _, maxima = chart.charts(data)
    ax = maxima.axes[0]
    bubbles = ax.collections[0]
    found = {tuple(offset): size for offset, size in zip(bubbles.get_offsets().tolist(),
                                                          bubbles.get_sizes())}
    assert set(found) == {(0.0, 0.0), (2.0, 1.0), (1.0, 2.0)}
    assert found[(2.0, 1.0)] / found[(0.0, 0.0)] == pytest.approx(1.0 / 4.0)
    assert found[(1.0, 2.0)] / found[(0.0, 0.0)] == pytest.approx(2.5 / 4.0)
    width_pt, height_pt = chart.cell_size_pt(ax)
    assert found[(0.0, 0.0)] == pytest.approx((chart.BUBBLE_CELLS * min(width_pt,
                                                                        height_pt)) ** 2)
    assert to_hex(bubbles.get_facecolor()[0]) == ORANGE
    assert to_hex(bubbles.get_edgecolor()[0]) == "#ffffff"


def test_the_largest_bubble_keeps_room_for_its_number_in_small_cells():
    data = summary(CATALONIA, best=lambda c: 2.0 if c["max_distance_km"] == "10" else 0.0)
    _, maxima = chart.charts(data, width=5)
    ax = maxima.axes[0]
    assert chart.BUBBLE_CELLS * min(chart.cell_size_pt(ax)) < chart.NUMBER_BUBBLE_PT
    assert max(ax.collections[0].get_sizes()) == pytest.approx(chart.NUMBER_BUBBLE_PT ** 2)


def test_the_count_is_written_only_in_the_largest_bubbles():
    counts = {("2", "4"): 2.5, ("10", "16"): 1.0, ("5", "60"): 2.5}
    data = summary(best=lambda c: counts.get((c["max_distance_km"],
                                             c["max_time_difference_min"]), 0.0))
    _, maxima = chart.charts(data)
    texts = sorted((t.get_position(), t.get_text()) for t in maxima.axes[0].texts)
    assert texts == [((0.0, 0.0), "2.5"), ((1.0, 2.0), "2.5")]
    assert all(to_hex(t.get_color()) == BLACK for t in maxima.axes[0].texts)
    _, maxima = chart.charts(data, language="ca")
    assert {t.get_text() for t in maxima.axes[0].texts} == {"2,5"}


def test_the_maxima_have_no_colour_bar_and_their_cells_take_its_strip():
    for width in (5, 8):
        matrix, maxima = chart.charts(summary(), width=width)
        assert len(matrix.axes) == 2 and len(maxima.axes) == 1
        cells, bubbles = matrix.axes[0].get_position(), maxima.axes[0].get_position()
        assert (bubbles.x0, bubbles.y0, bubbles.y1) == pytest.approx(
            (cells.x0, cells.y0, cells.y1))
        assert bubbles.x1 == pytest.approx(1.0 - chart.MAXIMA_RIGHT_CM / width)
        assert bubbles.x1 > matrix.axes[1].get_position().x1
        assert matrix.axes[0].get_xlim() == maxima.axes[0].get_xlim()
        assert matrix.axes[0].get_ylim() == maxima.axes[0].get_ylim()


# --- Cellsearch's four parameters ---------------------------------------------------------

def cs_median(c) -> float:
    """The largest median at R 10, T 15, I 20, C off; elsewhere less."""
    if (c["attraction_radius_km"], c["max_waiting_time_min"], c["inertia"]) == ("10", "15", "20") \
            and pd.isna(c["time_distance_limit_min_km"]):
        return 80.0
    return 10.0 + 10.0 * (c["inertia"] == "20") + 5.0 * pd.isna(c["time_distance_limit_min_km"]) \
        + 2.0 * (c["attraction_radius_km"] == "15")


def test_cellsearch_draws_the_slice_through_the_largest_median_and_adds_the_counts():
    data = summary(CS, median=cs_median, best=lambda c: 1.0 if c["max_waiting_time_min"] == "10"
                   else 0.0)
    matrix, maxima = chart.charts(data, x="R", y="T", width=8)
    ax = matrix.axes[0]
    assert (ax.get_xlabel(), ax.get_ylabel()) == ("R (km)", "T (min)")
    # The slice I 20, C off: R 10/15 × T 10/15.
    assert np.asarray(ax.images[0].get_array()).tolist() == [[25.0, 27.0], [80.0, 27.0]]
    assert [centre(box) for box in boxes(ax, ORANGE)] == [pytest.approx((0.0, 1.0))]
    assert [centre(box) for box in boxes(ax, BLACK)] == [pytest.approx((1.0, 1.0))]
    bubbles = maxima.axes[0].collections[0]
    assert sorted(map(tuple, bubbles.get_offsets().tolist())) == [(0.0, 0.0), (1.0, 0.0)]
    assert {t.get_text() for t in maxima.axes[0].texts} == {"4"}      # summed over I and C


def test_cellsearch_any_two_parameters_c_off_first_and_no_box_off_the_slice():
    data = summary(CS, median=cs_median)
    matrix, _ = chart.charts(data, x="I", y="C", width=8)
    ax = matrix.axes[0]
    assert (ax.get_xlabel(), ax.get_ylabel()) == ("I", "C (min·km)")
    assert labels(ax.get_yticklabels()) == ["off", "5"]
    # The slice R 10, T 15 does not hold the default (R 15, T 15).
    assert boxes(ax, BLACK) == []


# --- the script ---------------------------------------------------------------------------

def write(tmp_path, data, name="time_distance_galanaki_MeteoCat_gap_catalunya-100-q1"
                                "_gap_summary.csv"):
    source = tmp_path / name
    data.to_csv(source, index=False)
    return source


def test_the_pngs_are_5_or_8_cm_square_at_600_dpi_named_by_width_and_language(tmp_path):
    source = write(tmp_path, summary())
    stem = source.stem
    assert chart.main([str(source)]) == 0
    assert chart.main([str(source), "--width", "8", "--language", "ca"]) == 0
    for width, language, pixels in ((5, "en", 1181), (8, "ca", 1890)):
        for kind in ("matrix", "maxima"):
            width_px, height_px, dpi = png_size(tmp_path / f"{stem}_{kind}_{width}cm_{language}.png")
            assert (width_px, height_px) == (pixels, pixels)
            assert dpi == pytest.approx(600.0, abs=0.1)


def test_the_pngs_go_to_the_output_dir(tmp_path):
    source = write(tmp_path, summary())
    assert chart.main([str(source), "--output-dir", str(tmp_path / "figures")]) == 0
    assert sorted(path.name for path in (tmp_path / "figures").iterdir()) == [
        f"{source.stem}_matrix_5cm_en.png", f"{source.stem}_maxima_5cm_en.png"]


def test_nothing_is_cut_at_either_width(tmp_path):
    data = summary(CATALONIA, median=lambda c: 63.0)
    # Cellsearch's C across, its last level of three digits (the sweep's 160) at the edge.
    wide = summary({**CS, "time_distance_limit_min_km": [np.nan, "10", "20", "40", "80", "160"]},
                   median=cs_median)
    for width in (5, 8):
        for figure in (*chart.charts(data, width=width, language="ca"),
                       *chart.charts(wide, x="C", y="I", width=width, language="ca")):
            canvas = FigureCanvasAgg(figure)
            canvas.draw()               # places the labels
            renderer = canvas.get_renderer()
            box = figure.bbox
            for text in figure.findobj(Text):
                if text.get_visible() and text.get_text():
                    extent = text.get_window_extent(renderer)
                    assert box.x0 <= extent.x0 and extent.x1 <= box.x1, text.get_text()
                    assert box.y0 <= extent.y0 and extent.y1 <= box.y1, text.get_text()


def test_the_log_names_the_largest_median_the_default_and_the_episodes_without_a_maximum(
        tmp_path, caplog):
    data = summary(median=lambda c: 90.0 if td("5", "16")(c) else 20.0,
                   best=lambda c: 29.0 if td("5", "16")(c) else 0.0)
    source = write(tmp_path, data)
    caplog.set_level("INFO")
    assert chart.main([str(source)]) == 0
    assert "Largest median gap 90.00 points: D 5 km, T 16 min" in caplog.text
    assert "Default D 10 km, T 16 min: median gap 20.00 points" in caplog.text
    assert "Episodes without a maximum: 1 of 30" in caplog.text
    assert "_matrix_5cm_en.png" in caplog.text


def test_a_default_not_in_the_grid_is_logged(tmp_path, caplog):
    source = write(tmp_path, summary({"max_distance_km": ["2", "5"],
                                      "max_time_difference_min": ["16", "4"]}))
    caplog.set_level("INFO")
    assert chart.main([str(source)]) == 0
    assert "Default D 10 km, T 16 min: not in the grid" in caplog.text


@pytest.mark.parametrize("arguments, data, message", [
    ([], summary().drop(columns="episodes_best"), "not a gap summary"),
    ([], summary({"a_parameter": ["1", "2"], "another": ["1", "2"]}), "not a gap summary"),
    (["--x", "Q"], summary(), "Q is not a parameter"),
    (["--x", "T", "--y", "T"], summary(), "two different parameters"),
    ([], summary({"max_distance_km": ["10"], "max_time_difference_min": ["16"]}),
     "one combination"),
])
def test_the_refusals_are_reported(tmp_path, caplog, arguments, data, message):
    source = write(tmp_path, data)
    assert chart.main([str(source), *arguments]) == 1
    assert message in caplog.text
    assert not list(tmp_path.glob("*.png"))


def test_the_text_is_in_nimbus_sans():
    try:
        font_manager.findfont(font_manager.FontProperties(family=chart.FONT),
                              fallback_to_default=False)
    except ValueError:
        pytest.skip("Nimbus Sans is not installed")
    matrix, maxima = chart.charts(summary(), width=8)
    assert matrix.axes[0].xaxis.label.get_fontname() == "Nimbus Sans"
    assert maxima.axes[0].yaxis.label.get_fontname() == "Nimbus Sans"


# --- the speeds (a summary of gap_statistic --speeds) --------------------------------------

SPEED_NAME = "time_distance_galanaki_MeteoCat_gap_catalunya-100-q1_speed_gap_summary.csv"


def speed_summary(median=None, levels=TD) -> pd.DataFrame:
    """A summary as ``gap_statistic --speeds`` writes it: the seven speeds one after the other,
    each as :func:`summary`, its medians ``median(speed, combination)`` (by default 10 + its
    row)."""
    parts = []
    for speed in SPEED_VALUES:
        part = summary(levels, median=(lambda c, s=speed: median(s, c)) if median else None)
        parts.append(part.assign(speed=speed, above=2, below=1))
    return pd.concat(parts, ignore_index=True)[["speed", *levels, *SPEED_SUMMARY_COLUMNS]]


def test_a_speed_figure_has_its_scale_label_and_ticks_in_km_h():
    matrix, _ = chart.charts(summary(), width=5, speed_scale=40.0)
    image, bar = matrix.axes[0].images[0], matrix.axes[1]
    assert (image.norm.vmin, image.norm.vmax) == (0.0, 40.0)
    assert bar.get_ylabel() == "Median speed gap (km/h)"
    assert bar.get_yticks().tolist() == [0.0, 20.0, 40.0]
    matrix, _ = chart.charts(summary(), width=8, language="ca", speed_scale=40.0)
    assert matrix.axes[1].get_ylabel() == "Gap medià de velocitat (km/h)"
    assert matrix.axes[1].get_yticks().tolist() == [0.0, 10.0, 20.0, 30.0, 40.0]
    # Round ticks inside a scale that ends between them.
    assert chart.charts(summary(), width=5, speed_scale=37.3)[0].axes[1].get_yticks().tolist() == [
        0.0, 20.0]
    assert chart.charts(summary(), width=8, speed_scale=37.3)[0].axes[1].get_yticks().tolist() == [
        0.0, 10.0, 20.0, 30.0]


@pytest.mark.parametrize("top, intervals, ticks", [
    (40.0, 2, [0, 20, 40]), (40.0, 4, [0, 10, 20, 30, 40]), (37.3, 2, [0, 20]),
    (215.59, 4, [0, 50, 100, 150, 200]), (215.59, 2, [0, 100, 200]),
    (11.2, 4, [0, 2.5, 5, 7.5, 10]), (66.27, 2, [0, 25, 50]), (66.27, 4, [0, 20, 40, 60])])
def test_the_speed_ticks_are_the_finest_round_step_leaving_at_most_the_intervals(top, intervals,
                                                                               ticks):
    """Steps of 1, 2, 2.5 or 5 × 10^k, from 0, inside the scale (Catalonia's tops: 215.59,
    11.20 and 66.27 km/h)."""
    assert chart.speed_ticks(top, intervals) == pytest.approx(ticks)


def test_nothing_of_a_speed_figure_is_cut_at_either_width():
    """Its colour bar's label is the longest text ("Gap medià de velocitat (km/h)"), and its
    ticks may reach three digits."""
    for width in (5, 8):
        for language in ("en", "ca"):
            for figure in chart.charts(summary(CATALONIA, median=lambda c: 215.59), width=width,
                                       language=language, speed_scale=215.59):
                canvas = FigureCanvasAgg(figure)
                canvas.draw()
                renderer = canvas.get_renderer()
                box = figure.bbox
                for text in figure.findobj(Text):
                    if text.get_visible() and text.get_text():
                        extent = text.get_window_extent(renderer)
                        assert box.x0 <= extent.x0 and extent.x1 <= box.x1, text.get_text()
                        assert box.y0 <= extent.y0 and extent.y1 <= box.y1, text.get_text()


def test_a_cell_without_a_speed_gap_is_left_blank():
    data = summary(median=lambda c: np.nan if td("2", "4")(c) else (30.0 if td("5", "16")(c)
                                                                    else 12.4))
    matrix, _ = chart.charts(data, width=8, speed_scale=30.0)
    ax = matrix.axes[0]
    assert np.isnan(np.asarray(ax.images[0].get_array(), dtype=float)[0, 0])
    texts = {t.get_position(): t.get_text() for t in ax.texts}
    assert (0, 0) not in texts
    assert texts[(1, 1)] == "30" and texts[(2, 2)] == "12"
    assert [centre(box) for box in boxes(ax, ORANGE)] == [pytest.approx((1.0, 1.0))]


def test_a_speed_summary_draws_both_figures_of_each_speed_on_one_scale(tmp_path, caplog,
                                                                        monkeypatch):
    """The largest median of the file, 40 km/h (Hayward at D 5, T 16), is every figure's top."""
    data = speed_summary(lambda s, c: 40.0 if s == "hayward" and td("5", "16")(c) else 10.0)
    source = write(tmp_path, data, SPEED_NAME)
    scales = []
    charts = chart.charts
    monkeypatch.setattr(chart, "charts", lambda *a, **k: (scales.append(k["speed_scale"]),
                                                          charts(*a, **k))[1])
    caplog.set_level("INFO")
    assert chart.main([str(source), "--width", "8", "--speeds"]) == 0
    assert scales == [40.0] * 7
    stem = source.stem
    assert sorted(path.name for path in tmp_path.glob("*.png")) == sorted(
        f"{stem}_{speed}_{kind}_8cm_en.png" for speed in SPEED_VALUES
        for kind in ("matrix", "maxima"))
    width_px, height_px, _ = png_size(tmp_path / f"{stem}_lag_space_matrix_8cm_en.png")
    assert (width_px, height_px) == (1890, 1890)
    assert "Speed gaps: one scale from 0 to 40.00 km/h for the 7 speeds" in caplog.text
    assert "hayward: largest median gap 40.00 km/h: D 5 km, T 16 min" in caplog.text
    assert "hayward: default D 10 km, T 16 min: median gap 10.00 km/h" in caplog.text
    assert "Episodes without a maximum" not in caplog.text


def test_a_speed_without_any_gap_draws_nothing(tmp_path, caplog):
    data = speed_summary(lambda s, c: np.nan if s == "local_min" else 10.0)
    source = write(tmp_path, data, SPEED_NAME)
    caplog.set_level("INFO")
    assert chart.main([str(source), "--speeds"]) == 0
    assert len(list(tmp_path.glob("*.png"))) == 6 * 2
    assert not list(tmp_path.glob("*_local_min_*.png"))
    assert "local_min: no gap in any combination, no figure" in caplog.text


def test_a_speed_summary_of_one_combination_is_refused(tmp_path, caplog):
    source = write(tmp_path, speed_summary(levels={"max_distance_km": ["10"],
                                                   "max_time_difference_min": ["16"]}),
                   SPEED_NAME)
    assert chart.main([str(source), "--speeds"]) == 1
    assert "one combination" in caplog.text
    assert not list(tmp_path.glob("*.png"))


def test_a_speed_summary_is_drawn_only_with_speeds(tmp_path, caplog):
    """Jaume, 2026-12-06: the speed figures are not used in his study, so never by default."""
    source = write(tmp_path, speed_summary(), SPEED_NAME)
    assert chart.main([str(source), "--width", "8"]) == 1
    assert "is a speed summary: its figures are drawn only with --speeds" in caplog.text
    assert not list(tmp_path.glob("*.png"))


def test_speeds_refuses_a_summary_of_the_isolated_flashes(tmp_path, caplog):
    source = write(tmp_path, summary())
    assert chart.main([str(source), "--speeds"]) == 1
    assert "has no speed column" in caplog.text
    assert not list(tmp_path.glob("*.png"))
