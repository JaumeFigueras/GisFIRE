#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Two figures of a gap statistic summary: the median gap of every combination, and where each
episode's maximum falls.

::

    python3 -m gisfire_experiments.thunderstorms.gap_chart \\
        time_distance_galanaki_FMI_gap_finland-100-q1_gap_summary.csv \\
        [--width 5|8] [--x D] [--y T] [--language ca] [--output-dir DIR] [--speeds]

Draws the summary written by :mod:`gisfire_experiments.thunderstorms.gap_statistic`
(``<input>_gap_summary.csv``), of any algorithm: the summary is enough, the per-episode file
is not read. Two parameters go on the axes, ``--x`` and ``--y`` (their symbols in the sweep's
grids; by default the first two, D and T for the time-distance clustering), one cell per
level, all cells the same size whatever the spacing of the values, in increasing order (an
empty level, Cellsearch's C off, first, labelled "off").

The matrix
----------

``<summary>_matrix_<width>cm_<language>.png``: each cell coloured by its ``median`` gap, on
blues from light to dark (ColorBrewer's 9 steps,
:data:`gisfire_experiments.thunderstorms.sobol_chart.BLUES`, interpolated) over a scale
fixed at 0 to 100 points for every file, so the figures of different files compare; a
median below 0 is coloured as 0. The colour bar, on the right, is as tall as the cells.
Two boxes mark two cells:

* a thick orange box (Okabe and Ito's orange, the first of their colours that is not a
  blue), the combination of the largest median gap (each cell of a tie);
* a thin near-black box, the algorithm's default combination (what the sweep's
  ``--defaults`` runs: D 10 km, T 16 min for the time-distance clustering), unmarked when
  the grid does not hold it; on the cell of the largest median, inside the orange box.

At 8 cm each cell also shows its median in whole points (as it is: below 0 too), in
near-black on every cell. At 5 cm there is no room for them.

The maxima
----------

``<summary>_maxima_<width>cm_<language>.png``: an orange bubble (Okabe and Ito's first
colour for dots) in each cell that is the maximum of some episode, its area proportional to
``episodes_best``, the number of episodes (``1/k`` of one for a tie of ``k``), the largest
bubble :data:`BUBBLE_CELLS` cells across, or :data:`NUMBER_BUBBLE_PT` points when that is
more (at 5 cm), so its number fits; only the largest carries its number, in near-black
(white on orange is too faint), which is the key to the others, so the sizes do not compare
between files. An episode without a maximum draws nothing (the log counts them). There is
no colour bar: the cells start where the matrix's do and are as tall, but take the colour
bar's strip too, up to a narrow right margin (:data:`MAXIMA_RIGHT_CM`), so they are wider
and the axis across may label more levels.

Neither figure has a title (left to the caption) nor shows the bootstrap.

More than two parameters
------------------------

With four (Cellsearch's, the two-phase time-distance clustering's), the matrix is the slice through the combination of the largest
median gap, at its values of the other two (the log names them); the default is marked
only when the slice holds it. The maxima add ``episodes_best`` over the other two.

Both figures
------------

``--width`` is 5 (default) or 8 cm, the figures square, a PNG at 600 dpi to whole pixels
(1181 or 1890 px), on white, with fixed margins (:data:`MARGINS_CM`, the maxima's right one
:data:`MAXIMA_RIGHT_CM`), in the Sobol figures'
style (:mod:`gisfire_experiments.thunderstorms.sobol_chart`: Nimbus Sans, 8 pt labels, 7 pt
ticks, the same warning without the font). Each axis labels every level when their labels
fit, else every second, third, ... level, the smallest step that keeps them apart.
``--language`` is ``en`` (default) or ``ca`` (:data:`LABELS`). The files go beside the
summary, or to ``--output-dir``. The log names the combination of the largest median gap,
the default's median gap (or that the grid does not hold it), the episodes without a
maximum and the files written.

A summary of one combination (a ``--defaults`` sweep) has no matrix and is refused, as is
a file that is not a gap summary, a symbol that is not one of its parameters, and the same
parameter on both axes.

Speeds
------

A speed summary (``<input>_speed_gap_summary.csv``, from ``gap_statistic --speeds``; Jaume,
2026-12-05) is drawn **only with** ``--speeds``: without it the summary is refused and
nothing is written, since the speed figures are not used in the study (Jaume, 2026-12-06),
and ``--speeds`` refuses a summary of the isolated flashes. It gives the same two figures
for each of its seven speeds,
``<summary>_<speed>_matrix_<width>cm_<language>.png`` and ``…_maxima_…``, drawn as above
(the orange box on that speed's own largest median gap, the default's box, the numbers at
8 cm in whole km/h, the bubbles, the slice of four parameters) but for the scale: it runs
from 0 to the summary's largest median gap, over its seven speeds and all their
combinations, the same in the seven figures of a file, so the speeds of one file compare
but different files do not. The colour bar is labelled "Median speed gap (km/h)" ("Gap
medià de velocitat (km/h)") and ticked from 0 at the finest step of 1, 2, 2.5 or 5 × 10ⁿ
that leaves at most 2 intervals at 5 cm and 4 at 8 cm (:func:`speed_ticks`). A cell
without a gap (no episode with a speed there) is left white and without a number; a speed
without a gap anywhere draws no figure (logged). The log gives, per speed, the largest
median gap and the default's, not the episodes without a maximum (``n`` changes from cell
to cell: ``gap_statistic --speeds`` logs them). Every figure is drawn before any is
written, so a refused summary writes none.
"""

from __future__ import annotations

import argparse
import logging
import math
import os
import sys

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from matplotlib import font_manager
from matplotlib import rc_context
from matplotlib.axes import Axes
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.colors import Normalize
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle

from gisfire_experiments.thunderstorms import sobol_chart
from gisfire_experiments.thunderstorms.gap_statistic import SPEED_SUMMARY_COLUMNS
from gisfire_experiments.thunderstorms.gap_statistic import SUMMARY_COLUMNS
from gisfire_experiments.thunderstorms.sweep import GRIDS
from gisfire_experiments.thunderstorms.sweep import parameter_grid
from src.apps.thunderstorms.build_thunderstorms import LOG_FORMAT

#: The figures' text, by language.
LABELS = {
    "en": {"colorbar": "Median gap (points)", "speed_colorbar": "Median speed gap (km/h)",
           "decimal": "."},
    "ca": {"colorbar": "Gap medià (punts)", "speed_colorbar": "Gap medià de velocitat (km/h)",
           "decimal": ","},
}

#: The matrix's colours: the 9 blues of every gradient, light to dark, interpolated.
COLORMAP = LinearSegmentedColormap.from_list("gap", sobol_chart.BLUES)

#: The colour scale, in points, for every file.
SCALE = (0.0, 100.0)

#: The Sobol figures' colours, plus the two boxes (the largest on blue cells: no blues) and
#: the bubbles.
COLORS = {**sobol_chart.COLORS, "maximum": sobol_chart.LINES_ON_BLUE[0], "default": "#0b0b0b",
          "bubble": sobol_chart.LINES[0]}

#: The widths, in cm (the figures are square), and the one that writes the medians.
WIDTHS_CM = (5, 8)
NUMBERS_WIDTH_CM = 8

#: The margins around the cells, in cm: left, bottom, right (the colour bar's strip) and top.
MARGINS_CM = (0.92, 0.97, 1.42, 0.14)

#: The maxima's right margin, in cm (no colour bar): room for half a tick label of three
#: digits, Cellsearch's C 160.
MAXIMA_RIGHT_CM = 0.25

#: The colour bar: its gap from the cells and its width, in cm, and its ticks by width.
COLORBAR_CM = (0.15, 0.2)
COLORBAR_TICKS = {5: [0, 50, 100], 8: [0, 25, 50, 75, 100]}

#: A speed figure's colour bar: at most this many intervals between round ticks, by width.
SPEED_TICK_INTERVALS = {5: 2, 8: 4}

#: The round steps of a speed figure's colour bar, times a power of 10.
SPEED_TICK_STEPS = (1, 2, 2.5, 5)

#: The lines of the two boxes, in points.
MAXIMUM_LINE_PT = 1.0
DEFAULT_LINE_PT = 0.5

#: The largest bubble's diameter, in cells (of the cells' shorter side), but never less than
#: what its number needs, in points; and the bubbles' white ring.
BUBBLE_CELLS = 1.3
NUMBER_BUBBLE_PT = 9.0
RING_PT = 0.5

#: The least room between two tick labels, in points.
LABEL_GAP_PT = 2.5

FONT = sobol_chart.FONT
DPI = sobol_chart.DPI


def read(path: Path) -> pd.DataFrame:
    """A ``_gap_summary.csv`` (or ``_speed_gap_summary.csv``), its parameters as text (as
    written), an empty level as NaN."""
    columns = list(pd.read_csv(path, nrows=0).columns)
    return pd.read_csv(path, dtype={name: str for name in columns
                                    if name not in SUMMARY_COLUMNS
                                    and name not in SPEED_SUMMARY_COLUMNS})


def level_order(values: pd.Series) -> list[Any]:
    """The levels of a parameter, in increasing order of value, an empty one (NaN) first."""
    return sorted(values.drop_duplicates().tolist(),
                  key=lambda level: (not pd.isna(level), 0.0 if pd.isna(level) else float(level)))


def same(level: Any, value: Any) -> bool:
    """Whether a level (text or NaN) is a value (a number, text, None or NaN)."""
    if pd.isna(level) or pd.isna(value):
        return pd.isna(level) and pd.isna(value)
    return float(level) == float(value)


def describe(grid: dict, combination: Any, fields: list[str] | None = None) -> str:
    """A combination as ``D 10 km, T 16 min`` or ``..., I 20, C off``."""
    parts = []
    for field in fields or list(grid):
        symbol, unit, _ = grid[field]
        value = combination[field]
        if pd.isna(value):
            parts.append(f"{symbol} off")
        else:
            text = value if isinstance(value, str) else f"{value:g}"
            parts.append(f"{symbol} {text}" + (f" {unit}" if unit else ""))
    return ", ".join(parts)


def check(summary: pd.DataFrame, x: str | None, y: str | None) -> tuple[str, str, str]:
    """The algorithm of a summary and the fields on its axes.

    Raises
    ------
    ValueError
        If it is not a gap summary, a symbol is not one of its parameters, both are the same
        or it has one combination.
    """
    missing = [name for name in SUMMARY_COLUMNS if name not in summary.columns]
    parameters = [name for name in summary.columns if name not in SUMMARY_COLUMNS]
    algorithm = next((name for name, grid in GRIDS.items() if set(grid) == set(parameters)),
                     None)
    if missing or algorithm is None:
        raise ValueError(f"The file is not a gap summary of gap_statistic: "
                         + (f"it has no {', '.join(missing)} column" if missing else
                            f"its parameters ({', '.join(parameters)}) are no algorithm's"))
    fields = {symbol: field for field, (symbol, _, _) in GRIDS[algorithm].items()}
    for symbol in (x, y):
        if symbol is not None and symbol not in fields:
            raise ValueError(f"{symbol} is not a parameter of {algorithm}: "
                             f"{', '.join(fields)}")
    x_field = fields[x] if x else list(fields.values())[0]
    y_field = fields[y] if y else next(field for field in fields.values() if field != x_field)
    if x_field == y_field:
        raise ValueError("--x and --y must be two different parameters")
    if len(summary) < 2:
        raise ValueError("The summary has one combination (a --defaults sweep): it has no matrix")
    return algorithm, x_field, y_field


def default_of(algorithm: str) -> dict[str, Any]:
    """The algorithm's default combination: what the sweep's ``--defaults`` runs (any srid
    will do: it is not a parameter of the grid)."""
    default = parameter_grid(25831, algorithm, defaults=True)[0]
    return {field: getattr(default, field) for field in GRIDS[algorithm]}


def matching(summary: pd.DataFrame, combination: dict[str, Any]) -> pd.Series:
    """The rows of the summary at a combination's values."""
    rows = pd.Series(True, index=summary.index)
    for field, value in combination.items():
        rows &= summary[field].map(lambda level: same(level, value))
    return rows


def cell_size_pt(ax: Axes) -> tuple[float, float]:
    """The width and height of a cell (one unit of the data), in points."""
    position = ax.get_position()
    width_in, height_in = ax.figure.get_size_inches()
    (x0, x1), (y0, y1) = ax.get_xlim(), ax.get_ylim()
    return (position.width * width_in * 72.0 / (x1 - x0),
            position.height * height_in * 72.0 / (y1 - y0))


def _box(ax: Axes, x: int, y: int, inset_pt: float, color: str, linewidth: float) -> None:
    """A box on a cell, its line's centre ``inset_pt`` inside the cell's edges."""
    width_pt, height_pt = cell_size_pt(ax)
    dx, dy = inset_pt / width_pt, inset_pt / height_pt
    ax.add_patch(Rectangle((x - 0.5 + dx, y - 0.5 + dy), 1.0 - 2.0 * dx, 1.0 - 2.0 * dy,
                           fill=False, edgecolor=color, linewidth=linewidth, zorder=3))


def _figure(width: int, right_cm: float) -> tuple[Figure, Axes]:
    """A square figure of ``width`` cm, to whole pixels, and its axes in the margins, the
    right one ``right_cm``."""
    size = round(width / 2.54 * DPI) / DPI
    figure = Figure(figsize=(size, size), facecolor=COLORS["surface"])
    FigureCanvasAgg(figure)
    left, bottom, _, top = (margin / width for margin in MARGINS_CM)
    right = right_cm / width
    ax = figure.add_axes((left, bottom, 1.0 - left - right, 1.0 - bottom - top))
    for spine in ax.spines.values():
        spine.set_linewidth(0.5)
    ax.tick_params(length=2.0, width=0.5)
    return figure, ax


def _label_step(ax: Axes, axis: str) -> int:
    """Every how many levels an axis can label without its labels touching."""
    renderer = ax.figure.canvas.get_renderer()
    ticks = ax.get_xticklabels() if axis == "x" else ax.get_yticklabels()
    extents = [tick.get_window_extent(renderer) for tick in ticks]
    largest = max(extent.width if axis == "x" else extent.height for extent in extents)
    cell = cell_size_pt(ax)[0 if axis == "x" else 1]
    scale = ax.figure.dpi / 72.0
    return max(1, math.ceil((largest + LABEL_GAP_PT * scale) / (cell * scale)))


def speed_ticks(top: float, intervals: int) -> list[float]:
    """The ticks from 0 to ``top`` at the finest step of ``SPEED_TICK_STEPS`` × 10^k that
    leaves at most ``intervals`` intervals between them."""
    exponent = math.floor(math.log10(top / intervals))   # its 1 × 10^k is at most top / intervals
    while True:
        for mantissa in SPEED_TICK_STEPS:
            step = mantissa * 10.0 ** exponent
            if top // step <= intervals:
                return [k * step for k in range(int(top // step) + 1)]
        exponent += 1


def charts(summary: pd.DataFrame, x: str | None = None, y: str | None = None, width: int = 5,
           language: str = "en", speed_scale: float | None = None) -> tuple[Figure, Figure]:
    """The matrix and the maxima of a ``_gap_summary.csv`` as :func:`read` reads it (see the
    module's docstring), or of one speed of a ``_speed_gap_summary.csv`` (its rows of that
    speed, without the ``speed``, ``above`` and ``below`` columns) on a scale from 0 to
    ``speed_scale`` km/h.

    Raises
    ------
    ValueError
        As :func:`check`.
    """
    algorithm, x_field, y_field = check(summary, x, y)
    grid = GRIDS[algorithm]
    labels = LABELS[language]
    others = [field for field in grid if field not in (x_field, y_field)]
    top = summary.loc[summary["median"].idxmax()]
    cut = summary[matching(summary, {field: top[field] for field in others})]
    x_levels, y_levels = level_order(summary[x_field]), level_order(summary[y_field])

    def cell(row: Any) -> tuple[int, int]:
        return (next(i for i, level in enumerate(x_levels) if same(level, row[x_field])),
                next(j for j, level in enumerate(y_levels) if same(level, row[y_field])))

    medians = np.full((len(y_levels), len(x_levels)), np.nan)
    for _, row in cut.iterrows():
        i, j = cell(row)
        medians[j, i] = row["median"]
    counts = np.zeros(medians.shape)
    for _, row in summary.iterrows():
        i, j = cell(row)
        counts[j, i] += row["episodes_best"]
    largest = {cell(row) for _, row in cut[cut["median"] == top["median"]].iterrows()}
    default = cut[matching(cut, default_of(algorithm))]

    with rc_context(sobol_chart.STYLE):
        matrix, ax = _figure(width, MARGINS_CM[2])
        maxima, other = _figure(width, MAXIMA_RIGHT_CM)
        for axes in (ax, other):
            axes.set_xlim(-0.5, len(x_levels) - 0.5)
            axes.set_ylim(-0.5, len(y_levels) - 0.5)
        scale = SCALE if speed_scale is None else (0.0, speed_scale)
        norm = Normalize(*scale)
        image = ax.imshow(np.clip(medians, *scale), cmap=COLORMAP, norm=norm, origin="lower",
                          aspect="auto", interpolation="nearest")
        if width == NUMBERS_WIDTH_CM:
            for (j, i), median in np.ndenumerate(medians):
                if not np.isnan(median):
                    ax.text(i, j, f"{math.floor(median + 0.5)}", ha="center", va="center",
                            fontsize=7, color=COLORS["text"])
        for i, j in largest:
            _box(ax, i, j, MAXIMUM_LINE_PT / 2.0, COLORS["maximum"], MAXIMUM_LINE_PT)
        for _, row in default.iterrows():
            i, j = cell(row)
            inset = MAXIMUM_LINE_PT if (i, j) in largest else 0.0
            _box(ax, i, j, inset + DEFAULT_LINE_PT / 2.0, COLORS["default"], DEFAULT_LINE_PT)
        position = ax.get_position()
        gap, bar_width = (length / width for length in COLORBAR_CM)
        bar_axes = matrix.add_axes((position.x1 + gap, position.y0, bar_width, position.height))
        if speed_scale is None:
            ticks = COLORBAR_TICKS[width]
        else:
            ticks = speed_ticks(speed_scale, SPEED_TICK_INTERVALS[width])
        bar = matrix.colorbar(image, cax=bar_axes, ticks=ticks)
        bar.set_label(labels["colorbar" if speed_scale is None else "speed_colorbar"])
        bar.outline.set_linewidth(0.5)
        bar_axes.tick_params(length=2.0, width=0.5)

        if counts.max() > 0:
            j, i = np.nonzero(counts > 0)
            diameter = max(BUBBLE_CELLS * min(cell_size_pt(other)), NUMBER_BUBBLE_PT)
            other.scatter(i, j, s=(diameter * np.sqrt(counts[j, i] / counts.max())) ** 2,
                          color=COLORS["bubble"], edgecolors=COLORS["surface"],
                          linewidths=RING_PT, zorder=3)
            for j, i in zip(*np.nonzero(counts == counts.max())):
                other.text(i, j, f"{round(counts[j, i], 1):g}".replace(".", labels["decimal"]),
                           ha="center", va="center", fontsize=7, color=COLORS["text"],
                           zorder=4)
        other.grid(color=COLORS["grid"], linewidth=0.5)
        other.set_axisbelow(True)

        for axes in (ax, other):
            for field, set_label in ((x_field, axes.set_xlabel), (y_field, axes.set_ylabel)):
                symbol, unit, _ = grid[field]
                set_label(f"{symbol} ({unit})" if unit else symbol)
        for axis, levels, set_ticks in (("x", x_levels, "set_xticks"),
                                        ("y", y_levels, "set_yticks")):
            names = ["off" if pd.isna(level) else level for level in levels]
            for axes in (ax, other):
                getattr(axes, set_ticks)(range(len(levels)), names)
                step = _label_step(axes, axis)
                getattr(axes, set_ticks)(range(0, len(levels), step), names[::step])
    return matrix, maxima


def parse_arguments(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Draw a gap statistic summary: the matrix of median gaps and the episodes' "
                    "maxima (two PNGs, or two per speed of a speed summary).")
    parser.add_argument("summary", type=Path,
                        help="a _gap_summary.csv (or _speed_gap_summary.csv) file of "
                             "gap_statistic")
    parser.add_argument("--width", type=int, choices=WIDTHS_CM, default=WIDTHS_CM[0],
                        help="the figures' width (and height), in cm (default: 5)")
    parser.add_argument("--x", default=None,
                        help="the parameter across, by its symbol (default: the first)")
    parser.add_argument("--y", default=None,
                        help="the parameter up, by its symbol (default: the second)")
    parser.add_argument("--language", choices=sorted(LABELS), default="en",
                        help="the language of the figures' text (default: en)")
    parser.add_argument("--output-dir", type=Path, default=None,
                        help="where the two PNGs go (default: beside the summary)")
    parser.add_argument("--speeds", action="store_true",
                        help="draw a _speed_gap_summary.csv, refused without it (the speed "
                             "figures are never drawn by default)")
    parser.add_argument("--log-level", default=os.getenv("GISFIRE_LOG_LEVEL", "INFO"),
                        choices=["CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"],
                        help="verbosity (env: GISFIRE_LOG_LEVEL, default INFO)")
    return parser.parse_args(argv)


def speed_main(data: pd.DataFrame, args: argparse.Namespace, directory: Path,
               logger: logging.Logger) -> int:
    """:func:`main` for a ``_speed_gap_summary.csv``: the two figures of each speed, on one
    scale from 0 to the summary's largest median gap, all drawn before any is written.

    Raises
    ------
    ValueError
        As :func:`check`, for any speed.
    """
    scale = float(data["median"].max())
    logger.info("Speed gaps: one scale from 0 to %.2f km/h for the %d speeds", scale,
                data["speed"].nunique())
    drawn = []
    for speed, part in data.groupby("speed", sort=False):
        part = part.drop(columns=["speed", "above", "below"]).reset_index(drop=True)
        if part["median"].isna().all():
            logger.info("%s: no gap in any combination, no figure", speed)
            continue
        paths = [directory / f"{args.summary.stem}_{speed}_{kind}_{args.width}cm_"
                              f"{args.language}.png" for kind in ("matrix", "maxima")]
        drawn.append((speed, part, paths, charts(part, args.x, args.y, args.width,
                                                 args.language, speed_scale=scale)))
    directory.mkdir(parents=True, exist_ok=True)
    for speed, part, paths, figures in drawn:
        for figure, path in zip(figures, paths):
            figure.savefig(path, dpi=DPI, format="png", facecolor=COLORS["surface"])
        algorithm, x_field, y_field = check(part, args.x, args.y)
        grid = GRIDS[algorithm]
        top = part.loc[part["median"].idxmax()]
        logger.info("%s: largest median gap %.2f km/h: %s", speed, top["median"],
                    describe(grid, top))
        others = [field for field in grid if field not in (x_field, y_field)]
        if others:
            logger.info("%s: the matrix is the slice %s", speed, describe(grid, top, others))
        default = default_of(algorithm)
        rows = part[matching(part, default)]
        logger.info("%s: default %s: %s", speed, describe(grid, default),
                    "not in the grid" if not len(rows) else "no gap"
                    if pd.isna(rows["median"].iloc[0])
                    else f"median gap {rows['median'].iloc[0]:.2f} km/h")
        logger.info("Wrote %s and %s", *paths)
    return 0


def main(argv: list[str] | None = None) -> int:
    args = parse_arguments(argv)
    logging.basicConfig(level=args.log_level, format=LOG_FORMAT)
    logger = logging.getLogger("gap-chart")
    directory = args.output_dir or args.summary.parent
    paths = [directory / f"{args.summary.stem}_{kind}_{args.width}cm_{args.language}.png"
             for kind in ("matrix", "maxima")]
    try:
        font_manager.findfont(font_manager.FontProperties(family=FONT), fallback_to_default=False)
    except ValueError:
        logger.warning("%s is not installed: the figures use matplotlib's default font", FONT)
    try:
        data = read(args.summary)
        if "speed" in data.columns and not args.speeds:
            raise ValueError(f"{args.summary} is a speed summary: its figures are drawn only "
                             f"with --speeds")
        if args.speeds and "speed" not in data.columns:
            raise ValueError(f"{args.summary} has no speed column: --speeds draws a summary of "
                             f"gap_statistic --speeds")
        if args.speeds:
            return speed_main(data, args, directory, logger)
        figures = charts(data, args.x, args.y, args.width, args.language)
        directory.mkdir(parents=True, exist_ok=True)
        for figure, path in zip(figures, paths):
            figure.savefig(path, dpi=DPI, format="png", facecolor=COLORS["surface"])
    except (OSError, ValueError) as error:
        logger.error("%s", error)
        return 1
    algorithm, x_field, y_field = check(data, args.x, args.y)
    grid = GRIDS[algorithm]
    top = data.loc[data["median"].idxmax()]
    logger.info("Largest median gap %.2f points: %s", top["median"], describe(grid, top))
    others = [field for field in grid if field not in (x_field, y_field)]
    if others:
        logger.info("The matrix is the slice %s", describe(grid, top, others))
    default = default_of(algorithm)
    rows = data[matching(data, default)]
    logger.info("Default %s: %s", describe(grid, default),
                f"median gap {rows['median'].iloc[0]:.2f} points" if len(rows)
                else "not in the grid")
    episodes = int(data["n"].iloc[0])
    logger.info("Episodes without a maximum: %d of %d",
                round(episodes - data["episodes_best"].sum()), episodes)
    logger.info("Wrote %s and %s", *paths)
    return 0


if __name__ == "__main__":
    sys.exit(main())
