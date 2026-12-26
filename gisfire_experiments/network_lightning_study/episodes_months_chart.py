#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The bar graph of the days with episodes and the flashes of each month of the year.

::

    python3 -m gisfire_experiments.network_lightning_study.episodes_months_chart \\
        finland-months-100.csv [--language en] [--output FIG.png]

Draws the ``days_pct`` and ``flashes_pct`` columns of a months file written by
:mod:`gisfire_experiments.network_lightning_study.episodes`: of all the days with
an episode, and of all the flashes of the episodes, the percentage in each month,
added up over all the years of the run. Only those columns and ``month`` are read;
nothing comes from the database. The percentages, unlike the counts, compare
networks whose runs cover different numbers of years.

The figure
----------

It follows the graphical rules of the flashes' histogram
(:mod:`~gisfire_experiments.network_lightning_study.episodes_histogram`), except its
logarithmic axis: two bars per month, January to December, that touch, with a gap
between months: the days in Okabe and Ito's blue, on the left axis, and the flashes
in their orange, on the right one, with thin white edges and a legend above. Both y
axes are linear, from 0 and on the **same scale**, so the heights of the two bars
compare; each figure has a scale of its own, labelled in whole numbers, with hairline
gray gridlines. A month with no days keeps its place, empty. No title and no numbers on
the bars. The text is Nimbus Sans, 8 pt for labels and 7 pt for ticks; ``--language``
is ``ca`` (default) or ``en`` (:data:`LABELS`).

The file
--------

A PNG (lossless) of the histogram's size, 12 by 7 cm at 600 dpi (2835 × 1654 px), on
white, written to ``--output`` or beside the months file as
``<months>_<language>.png``. A file without one of the columns (the months files written
before they counted the flashes) or without the months 1 to 12 in order, or whose run kept
no episodes (empty percentages), is refused.
"""

from __future__ import annotations

import argparse
import logging
import os
import sys

from pathlib import Path

import numpy as np
import pandas as pd

from matplotlib import font_manager
from matplotlib import rc_context
from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator

from gisfire_experiments.network_lightning_study.episodes_histogram import HEIGHT_PX
from gisfire_experiments.network_lightning_study.episodes_histogram import WIDTH_PX
from gisfire_experiments.thunderstorms.sobol_chart import COLORS
from gisfire_experiments.thunderstorms.sobol_chart import DPI
from gisfire_experiments.thunderstorms.sobol_chart import FONT
from gisfire_experiments.thunderstorms.sobol_chart import STACKED
from gisfire_experiments.thunderstorms.sobol_chart import STYLE
from src.apps.thunderstorms.build_thunderstorms import LOG_FORMAT

#: The width of a bar, in months: the two of a month leave a gap to the next month's.
BAR_WIDTH = 0.4

#: The figure's text, by language.
LABELS = {
    "ca": {"x": "Mes", "days": "Dies amb episodis", "flashes": "Llamps",
           "months": ["gen.", "febr.", "març", "abr.", "maig", "juny", "jul.", "ag.", "set.",
                      "oct.", "nov.", "des."]},
    "en": {"x": "Month", "days": "Days with episodes", "flashes": "Flashes",
           "months": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct",
                      "Nov", "Dec"]},
}


def read_percentages(path: Path) -> tuple[np.ndarray, np.ndarray]:
    """The 12 months' percentages of the days with episodes and of the flashes, January first.

    Raises
    ------
    ValueError
        If a column is missing, the rows are not the months 1 to 12, or the
        percentages are empty.
    """
    table = pd.read_csv(path, usecols=["month", "days_pct", "flashes_pct"])
    if table["month"].tolist() != list(range(1, 13)):
        raise ValueError(f"{path} does not hold the months 1 to 12, in order")
    if table.isna().any(axis=None):
        raise ValueError(f"{path} has no episodes: its percentages are empty")
    return table["days_pct"].to_numpy(), table["flashes_pct"].to_numpy()


def months_chart(days: np.ndarray, flashes: np.ndarray, language: str = "ca") -> Figure:
    """The figure of the 12 months' percentages of days and flashes (see the module's
    docstring)."""
    labels = LABELS[language]
    with rc_context(STYLE):
        figure = Figure(figsize=(WIDTH_PX / DPI, HEIGHT_PX / DPI), layout="constrained",
                        facecolor=COLORS["surface"])
        left = figure.subplots()
        right = left.twinx()
        months = np.arange(1, 13)
        bars = []
        for ax, name, values, side, color in ((left, "days", days, -1, STACKED[0]),
                                              (right, "flashes", flashes, 1, STACKED[1])):
            bars.append(ax.bar(months + side * BAR_WIDTH / 2, values, width=BAR_WIDTH, color=color,
                               edgecolor=COLORS["surface"], linewidth=0.5, zorder=2))
            ax.set_ylim(0, 1.05 * max(*days, *flashes))
            ax.yaxis.set_major_locator(MaxNLocator(integer=True))
            ax.set_ylabel(f"{labels[name]} (%)")
            ax.spines["top"].set_visible(False)
            ax.tick_params(length=2.0, width=0.5)
        left.set_xticks(months, labels["months"])
        left.set_xlabel(labels["x"])
        left.grid(axis="y", color=COLORS["grid"], linewidth=0.5)
        left.set_axisbelow(True)
        figure.legend(bars, [labels["days"], labels["flashes"]], loc="outside upper center",
                      ncols=2, frameon=False)
    return figure


def parse_arguments(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Draw the bar graph of a months file's days with episodes and flashes (PNG).")
    parser.add_argument("months", type=Path, help="a months file of episodes.py")
    parser.add_argument("--output", type=Path, default=None,
                        help="the PNG file (default: beside the months, <months>_<language>.png)")
    parser.add_argument("--language", choices=sorted(LABELS), default="ca",
                        help="the language of the figure's text (default: ca)")
    parser.add_argument("--log-level", default=os.getenv("GISFIRE_LOG_LEVEL", "INFO"),
                        choices=["CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"],
                        help="verbosity (env: GISFIRE_LOG_LEVEL, default INFO)")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_arguments(argv)
    logging.basicConfig(level=args.log_level, format=LOG_FORMAT)
    logger = logging.getLogger("episodes-months-chart")
    output = args.output or args.months.with_name(f"{args.months.stem}_{args.language}.png")
    try:
        font_manager.findfont(font_manager.FontProperties(family=FONT), fallback_to_default=False)
    except ValueError:
        logger.warning("%s is not installed: the figure uses matplotlib's default font", FONT)
    try:
        figure = months_chart(*read_percentages(args.months), args.language)
        output.parent.mkdir(parents=True, exist_ok=True)
        figure.savefig(output, dpi=DPI, format="png", facecolor=COLORS["surface"])
    except (OSError, ValueError) as error:
        logger.error("%s", error)
        return 1
    logger.info("Wrote %s", output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
