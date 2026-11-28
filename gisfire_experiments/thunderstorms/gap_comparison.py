#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Two figures comparing the gap statistic summaries of several strata of episodes (q1, q2–q3
and q4 of the episodes study, say): how much of its largest median gap each stratum loses
with one combination for all.

::

    python3 -m gisfire_experiments.thunderstorms.gap_comparison \\
        time_distance_galanaki_MeteoCat_gap_catalunya-100-q1_gap_summary.csv \\
        time_distance_galanaki_MeteoCat_gap_catalunya-100-q2q3_gap_summary.csv \\
        time_distance_galanaki_MeteoCat_gap_catalunya-100-q4_gap_summary.csv \\
        [--names q1 q2–q3 q4] [--language ca] [--output-dir DIR]

Reads 2 to 5 summaries written by :mod:`gisfire_experiments.thunderstorms.gap_statistic`
(``<input>_gap_summary.csv``), one per stratum, of the same sweep grid; the per-episode
files are not read. Each stratum is named by the end of its file's name, after the last
``-`` (``q1``, ``q2q3``, ``q4``), or by ``--names``, one per file, in their order, which is
also the order of the strata's colours (:data:`STRATA_COLORS`: Okabe and Ito's colours for
marks on a blue background, orange, bluish green, vermillion, reddish purple and yellow; the
same in both figures, so that the bars' legend is the key to the matrix's circles).

The loss
--------

A stratum's loss at a combination is the share of its largest median gap ``G`` that it
loses there, ``100 · (G − g) / G`` in %, ``g`` its median gap at that combination: 0 at its
maximum. The worst loss of a combination is the largest of the strata's, and the common
value is the combination of the smallest worst loss: the one value for all the strata that
leaves the worst-off of them closest to its own maximum. Every cell of a tie is kept.

The matrix
----------

``<prefix>_loss_matrix_8cm_<language>.png``: each cell coloured by its worst loss, over a
scale fixed at 0 to 40 % for every file (:data:`SCALE`), on the gap matrix's blues
reversed (:data:`COLORMAP`: dark is no loss, as dark is a large gap there); a worst loss
above 40 % is coloured as 40. The cells, the axes and the colour bar are those of
:mod:`gisfire_experiments.thunderstorms.gap_chart`'s 8 cm matrix: one cell per level, all
the same size, in increasing order. The markers:

* a circle in its stratum's colour, with a white ring, on each stratum's maximum;
* a white star on the common value;
* a white diamond on the algorithm's default combination (what the sweep's ``--defaults``
  runs: D 10 km, T 16 min for the time-distance clustering), none when the grid does not
  hold it.

They are drawn in that order, and a marker sharing its cell with markers drawn after it is
larger by :data:`AROUND_PT` for each, so that all of them show (q2–q3's maximum behind the
star of the common value, say). No numbers, no legend and no title: the caption explains
the markers, and the bars' legend gives the strata's colours.

The bars
--------

``<prefix>_loss_bars_8cm_<language>.png``: a group of bars per candidate, a bar per stratum
in its colour, its height the stratum's loss there, with a thin white gap between the bars
of a group (:data:`BAR_SHARE`), so that neighbours of about the same lightness (bluish green
and vermillion) do not touch. The candidates are each stratum's
maximum, in the files' order, then the common value and the default, each combination once.
A group is labelled by its values, one parameter a line (``D 10 km``, ``T 12 min``), and,
when it is one, "(common)" or "(ref.)", the default. A "0" stands over each bar of no loss.
The y axis runs from 0 to the tallest bar; the legend, the strata's names in one row, is
above the bars.

Both figures
------------

8 cm wide, the matrix square and the bars 6 cm high, PNGs at 600 dpi to whole pixels (1890
× 1890 and 1890 × 1417 px), on white, in the Sobol figures' style
(:mod:`gisfire_experiments.thunderstorms.sobol_chart`: Nimbus Sans, 8 pt labels, 7 pt
ticks, the same warning without the font). ``--language`` is ``en`` (default) or ``ca``
(:data:`LABELS`). The prefix is the first file's name up to its last ``-``
(``time_distance_galanaki_MeteoCat_gap_catalunya-100``); the files go beside it, or to
``--output-dir``. The log names each stratum's maximum, the common value and its worst loss,
the default (or that the grid does not hold it), each candidate's losses and the files
written.

Refused: fewer than 2 or more than 5 summaries, a number of ``--names`` other than the
files', the same name twice, a file that is not a gap summary, a summary of one combination
(a ``--defaults`` sweep), summaries of different algorithms or combinations, a stratum whose
largest median gap is not above 0 (no loss is defined), and an algorithm of more than two
parameters (Cellsearch and the two-phase time-distance clustering: not drawn yet).
"""

from __future__ import annotations

import argparse
import logging
import os
import sys

from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd

from matplotlib import font_manager
from matplotlib import rc_context
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.colors import Normalize
from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter

from gisfire_experiments.thunderstorms import gap_chart
from gisfire_experiments.thunderstorms import sobol_chart
from gisfire_experiments.thunderstorms.sweep import GRIDS
from src.apps.thunderstorms.build_thunderstorms import LOG_FORMAT

#: The figures' text, by language.
LABELS = {
    "en": {"colorbar": "Largest gap lost, worst stratum (%)", "bars": "Largest gap lost (%)",
           "common": "common", "default": "ref.", "decimal": "."},
    "ca": {"colorbar": "Gap màxim perdut, pitjor estrat (%)", "bars": "Gap màxim perdut (%)",
           "common": "comú", "default": "ref.", "decimal": ","},
}

#: The strata's colours, in the files' order: their circles are on the blue matrix, so no
#: blues; at most 5 strata.
STRATA_COLORS = sobol_chart.LINES_ON_BLUE

#: The colour scale, in % of a stratum's largest median gap, its ticks, and the gap
#: matrix's blues reversed (dark at 0).
SCALE = (0.0, 40.0)
COLORBAR_TICKS = [0, 10, 20, 30, 40]
COLORMAP = gap_chart.COLORMAP.reversed()

#: The figures' width and the bars' height, in cm (the matrix is square), and the bars'
#: margins: left, bottom (three lines of labels), right and top (the legend).
WIDTH_CM = 8
BARS_HEIGHT_CM = 6
BARS_MARGINS_CM = (1.0, 1.3, 0.14, 0.6)

#: The markers' sizes, in points: a stratum's maximum, the common value and the default (a
#: square on its corner, whose diagonal, √2 times this, is about a circle's diameter); how
#: much larger a marker is for each marker drawn after it on its cell; their rings.
MAXIMUM_PT = 6.0
COMMON_PT = 7.0
DEFAULT_PT = 4.5
AROUND_PT = 3.0
RING_PT = 0.5

#: The share of a group's width taken by its bars, and of its slot taken by a bar (the rest
#: is a white gap between the bars of a group).
GROUP_WIDTH = 0.8
BAR_SHARE = 0.9

COLORS = sobol_chart.COLORS
FONT = sobol_chart.FONT
DPI = sobol_chart.DPI

Cell = tuple[float, float]


def split_stem(path: Path) -> tuple[str, str]:
    """The prefix of a summary's file name and its stratum's name: its stem, without
    ``_gap_summary``, split at the last ``-`` (both the whole of it when it has none)."""
    base = path.stem.removesuffix("_gap_summary")
    prefix, dash, name = base.rpartition("-")
    return (prefix, name) if dash else (base, base)


def median_table(summaries: list[pd.DataFrame], names: list[str]) -> tuple[str, pd.DataFrame]:
    """The algorithm of the summaries (as
    :func:`gisfire_experiments.thunderstorms.gap_chart.read` reads them) and the median gap
    of every combination, one column per name, indexed by the two parameters' values.

    Raises
    ------
    ValueError
        As the module's docstring says.
    """
    if not 2 <= len(summaries) <= len(STRATA_COLORS):
        raise ValueError(f"gap_comparison takes 2 to {len(STRATA_COLORS)} summaries, "
                         f"not {len(summaries)}")
    if len(names) != len(summaries):
        raise ValueError(f"--names needs one name per summary: {len(summaries)} summaries, "
                         f"{len(names)} names")
    if len(set(names)) != len(names):
        raise ValueError(f"The strata need different names: {', '.join(names)}")
    algorithms = [gap_chart.check(summary, None, None)[0] for summary in summaries]
    if len(set(algorithms)) > 1:
        raise ValueError(f"The summaries are of different algorithms: {', '.join(algorithms)}")
    algorithm = algorithms[0]
    if len(GRIDS[algorithm]) != 2:
        raise ValueError(f"{algorithm} has {len(GRIDS[algorithm])} parameters: "
                         f"gap_comparison draws two parameters only")
    x, y = GRIDS[algorithm]
    medians = pd.DataFrame({
        name: pd.Series(summary["median"].to_numpy(), index=pd.MultiIndex.from_arrays(
            [summary[x].astype(float), summary[y].astype(float)]))
        for name, summary in zip(names, summaries)}).sort_index()
    if medians.isna().to_numpy().any():
        raise ValueError("The summaries do not hold the same combinations")
    for name, largest in medians.max().items():
        if largest <= 0.0:
            raise ValueError(f"{name}: its largest median gap, {largest:.2f} points, is not "
                             f"above 0: no loss is defined")
    return algorithm, medians


def loss_table(medians: pd.DataFrame) -> pd.DataFrame:
    """Each stratum's loss at every combination, in % of its largest median gap."""
    return 100.0 * (medians.max() - medians) / medians.max()


def common_cells(losses: pd.DataFrame) -> list[Cell]:
    """The combinations of the smallest worst loss."""
    worst = losses.max(axis=1)
    return list(losses.index[worst == worst.min()])


def candidates(losses: pd.DataFrame, default: Optional[Cell]) -> list[tuple[Cell, list[str]]]:
    """The bars' combinations, in order: each stratum's maximum, the common value and the
    default (None when the grid does not hold it), each once, with its tags (``common``,
    ``default``)."""
    common = common_cells(losses)
    cells = [cell for name in losses for cell in losses.index[losses[name] == 0.0]]
    cells += common + ([default] if default is not None else [])
    return [(cell, [tag for tag, holds in (("common", cell in common), ("default",
                                                                       cell == default))
                    if holds])
            for cell in dict.fromkeys(cells)]


def default_cell(algorithm: str, losses: pd.DataFrame) -> Optional[Cell]:
    """The algorithm's default combination, if the grid holds it."""
    default = gap_chart.default_of(algorithm)
    cell = tuple(float(default[field]) for field in GRIDS[algorithm])
    return cell if cell in losses.index else None


def charts(summaries: list[pd.DataFrame], names: list[str],
           language: str = "en") -> tuple[Figure, Figure]:
    """The matrix and the bars of the strata's summaries, as
    :func:`gisfire_experiments.thunderstorms.gap_chart.read` reads them, named ``names``
    (see the module's docstring).

    Raises
    ------
    ValueError
        As :func:`median_table`.
    """
    algorithm, medians = median_table(summaries, names)
    losses = loss_table(medians)
    grid = GRIDS[algorithm]
    labels = LABELS[language]
    x_field, y_field = grid
    x_levels = sorted(set(losses.index.get_level_values(0)))
    y_levels = sorted(set(losses.index.get_level_values(1)))
    worst = losses.max(axis=1).unstack(level=0).reindex(index=y_levels, columns=x_levels)
    common = common_cells(losses)
    default = default_cell(algorithm, losses)

    def position(cell: Cell) -> tuple[int, int]:
        return x_levels.index(cell[0]), y_levels.index(cell[1])

    with rc_context(sobol_chart.STYLE):
        matrix, ax = gap_chart._figure(WIDTH_CM, gap_chart.MARGINS_CM[2])
        ax.set_xlim(-0.5, len(x_levels) - 0.5)
        ax.set_ylim(-0.5, len(y_levels) - 0.5)
        norm = Normalize(*SCALE)
        image = ax.imshow(np.clip(worst.to_numpy(), *SCALE), cmap=COLORMAP, norm=norm,
                          origin="lower", aspect="auto", interpolation="nearest")
        marks = [(cell, "o", STRATA_COLORS[k], MAXIMUM_PT)
                 for k, name in enumerate(names) for cell in losses.index[losses[name] == 0.0]]
        if default is not None:
            marks.append((default, "D", COLORS["surface"], DEFAULT_PT))
        marks += [(cell, "*", COLORS["surface"], COMMON_PT) for cell in common]
        for n, (cell, marker, color, size) in enumerate(marks):
            later = sum(other == cell for other, *_ in marks[n + 1:])
            ax.plot(*position(cell), marker=marker, markersize=size + AROUND_PT * later,
                    markerfacecolor=color, markeredgewidth=RING_PT, linestyle="none",
                    markeredgecolor=COLORS["surface"] if marker == "o" else COLORS["text"],
                    zorder=3 + n, clip_on=False)
        position_box = ax.get_position()
        gap, bar_width = (length / WIDTH_CM for length in gap_chart.COLORBAR_CM)
        bar_axes = matrix.add_axes((position_box.x1 + gap, position_box.y0, bar_width,
                                    position_box.height))
        bar = matrix.colorbar(image, cax=bar_axes, ticks=COLORBAR_TICKS)
        bar.set_label(labels["colorbar"])
        bar.outline.set_linewidth(0.5)
        bar_axes.tick_params(length=2.0, width=0.5)
        for field, set_label in ((x_field, ax.set_xlabel), (y_field, ax.set_ylabel)):
            symbol, unit, _ = grid[field]
            set_label(f"{symbol} ({unit})" if unit else symbol)
        for axis, levels, set_ticks in (("x", x_levels, ax.set_xticks),
                                        ("y", y_levels, ax.set_yticks)):
            names_shown = [f"{level:g}" for level in levels]
            set_ticks(range(len(levels)), names_shown)
            step = gap_chart._label_step(ax, axis)
            set_ticks(range(0, len(levels), step), names_shown[::step])

        width_in, height_in = (round(cm / 2.54 * DPI) / DPI for cm in (WIDTH_CM,
                                                                        BARS_HEIGHT_CM))
        bars = Figure(figsize=(width_in, height_in), facecolor=COLORS["surface"])
        FigureCanvasAgg(bars)
        left, bottom, right, top = BARS_MARGINS_CM
        other = bars.add_axes((left / WIDTH_CM, bottom / BARS_HEIGHT_CM,
                               1.0 - (left + right) / WIDTH_CM,
                               1.0 - (bottom + top) / BARS_HEIGHT_CM))
        groups = candidates(losses, default)
        slot = GROUP_WIDTH / len(names)
        for k, name in enumerate(names):
            offset = (k - (len(names) - 1) / 2.0) * slot
            heights = [losses.loc[cell, name] for cell, _ in groups]
            other.bar([g + offset for g in range(len(groups))], heights, slot * BAR_SHARE,
                      color=STRATA_COLORS[k], label=name, zorder=2)
            for g, height in enumerate(heights):
                if height == 0.0:
                    other.text(g + offset, 0.0, "0", ha="center", va="bottom", fontsize=7,
                               color=COLORS["tick"], zorder=3)
        tags = {"common": labels["common"], "default": labels["default"]}
        other.set_xticks(range(len(groups)), [
            "\n".join([f"{grid[field][0]} {value:g} {grid[field][1]}".rstrip()
                       for field, value in zip(grid, cell)]
                      + ([f"({', '.join(tags[tag] for tag in found)})"] if found else []))
            for cell, found in groups])
        other.set_xlim(-0.5, len(groups) - 0.5)
        other.set_ylim(bottom=0.0)
        other.yaxis.set_major_formatter(FuncFormatter(
            lambda value, _: f"{value:g}".replace(".", labels["decimal"])))
        other.set_ylabel(labels["bars"])
        other.grid(axis="y", color=COLORS["grid"], linewidth=0.5)
        other.set_axisbelow(True)
        for side in ("top", "right"):
            other.spines[side].set_visible(False)
        for spine in other.spines.values():
            spine.set_linewidth(0.5)
        other.tick_params(length=2.0, width=0.5)
        other.tick_params(axis="x", length=0.0)
        other.legend(ncols=len(names), loc="lower center", bbox_to_anchor=(0.5, 1.0),
                     frameon=False, handlelength=1.0, columnspacing=1.5, borderaxespad=0.3)
    return matrix, bars


def parse_arguments(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Compare the gap statistic summaries of several strata: the matrix of "
                    "the worst loss and the bars of each stratum's loss (two PNGs).")
    parser.add_argument("summaries", type=Path, nargs="+",
                        help="2 to 5 _gap_summary.csv files of gap_statistic, one per stratum")
    parser.add_argument("--names", nargs="+", default=None,
                        help="the strata's names, one per file (default: the end of each "
                             "file's name, after its last -)")
    parser.add_argument("--language", choices=sorted(LABELS), default="en",
                        help="the language of the figures' text (default: en)")
    parser.add_argument("--output-dir", type=Path, default=None,
                        help="where the two PNGs go (default: beside the first summary)")
    parser.add_argument("--log-level", default=os.getenv("GISFIRE_LOG_LEVEL", "INFO"),
                        choices=["CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"],
                        help="verbosity (env: GISFIRE_LOG_LEVEL, default INFO)")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_arguments(argv)
    logging.basicConfig(level=args.log_level, format=LOG_FORMAT)
    logger = logging.getLogger("gap-comparison")
    names = args.names or [split_stem(path)[1] for path in args.summaries]
    prefix = split_stem(args.summaries[0])[0]
    directory = args.output_dir or args.summaries[0].parent
    paths = [directory / f"{prefix}_loss_{kind}_{WIDTH_CM}cm_{args.language}.png"
             for kind in ("matrix", "bars")]
    try:
        font_manager.findfont(font_manager.FontProperties(family=FONT), fallback_to_default=False)
    except ValueError:
        logger.warning("%s is not installed: the figures use matplotlib's default font", FONT)
    try:
        data = [gap_chart.read(path) for path in args.summaries]
        figures = charts(data, names, args.language)
        directory.mkdir(parents=True, exist_ok=True)
        for figure, path in zip(figures, paths):
            figure.savefig(path, dpi=DPI, format="png", facecolor=COLORS["surface"])
    except (OSError, ValueError) as error:
        logger.error("%s", error)
        return 1
    algorithm, medians = median_table(data, names)
    grid = GRIDS[algorithm]
    losses = loss_table(medians)

    def describe(cell: Cell) -> str:
        return gap_chart.describe(grid, dict(zip(grid, cell)))

    for name in names:
        for cell in losses.index[losses[name] == 0.0]:
            logger.info("Largest median gap of %s: %.2f points at %s", name,
                        medians[name].max(), describe(cell))
    for cell in common_cells(losses):
        logger.info("Common value %s: worst loss %.2f %% (%s)", describe(cell),
                    losses.loc[cell].max(), losses.loc[cell].idxmax())
    default = gap_chart.default_of(algorithm)
    if default_cell(algorithm, losses) is None:
        logger.info("Default %s: not in the grid", gap_chart.describe(grid, default))
    for cell, _ in candidates(losses, default_cell(algorithm, losses)):
        logger.info("%s: %s", describe(cell), ", ".join(
            f"{name} {losses.loc[cell, name]:.1f} %" for name in names))
    logger.info("Wrote %s and %s", *paths)
    return 0


if __name__ == "__main__":
    sys.exit(main())
