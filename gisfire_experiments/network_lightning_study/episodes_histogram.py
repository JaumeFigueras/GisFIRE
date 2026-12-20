#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The histogram of the episodes' flashes, on a logarithmic axis.

::

    python3 -m gisfire_experiments.network_lightning_study.episodes_histogram \\
        catalunya-100.csv [--language ca] [--output FIG.png]

Draws the ``flashes`` column of an episodes file written by
:mod:`gisfire_experiments.network_lightning_study.episodes` (one row per
episode, its zone flashes) as a histogram of the number of episodes against
their flashes. Only that column is read; nothing comes from the database.

The bins
--------

Their number is Sturges's, ``k = ⌈log₂ n⌉ + 1`` for ``n`` episodes
(:func:`sturges`, the same as numpy's and R's): 11 for 1,000 episodes, 12 for
2,000. The episodes' flashes are very skewed (990 episodes of FMI's run from 1
to 78,035 flashes, median 22.5), so over a linear axis the first of their 11
bins would hold 96.7 % of them and the others would hardly show. The ``k``
bins are therefore **equally wide in log₁₀ of the flashes**, from the file's
fewest flashes to its most (:func:`bin_edges`), on a logarithmic x axis. Each
bin holds its lower edge, and the last one its upper edge too (numpy's rule),
so every episode is counted once.

The figure
----------

One bar per bin, in Okabe and Ito's blue
(:data:`~gisfire_experiments.thunderstorms.sobol_chart.OKABE_ITO`, the colour of
one category whose bars touch), with thin white edges between them; the y axis
counts episodes, in whole numbers, with hairline gray gridlines; the x axis is
labelled in powers of ten (10⁰, 10¹, …). No title, and neither ``n`` nor ``k``
on the figure: they belong in its caption. The text is Nimbus Sans, 8 pt for
labels and 7 pt for ticks, as in the other figures
(:data:`~gisfire_experiments.thunderstorms.sobol_chart.STYLE`); ``--language``
is ``en`` (default) or ``ca`` (:data:`LABELS`).

The file
--------

A PNG (lossless), :data:`WIDTH_CM` by :data:`HEIGHT_CM` cm at 600 dpi
(2835 × 1654 px), on white, written to ``--output`` or beside the episodes file
as ``<episodes>_histogram_<language>.png``. A file with no episodes, or whose
episodes all have the same number of flashes (no width to bin), is refused.
"""

from __future__ import annotations

import argparse
import logging
import math
import os
import sys

from pathlib import Path

import numpy as np
import pandas as pd

from matplotlib import font_manager
from matplotlib import rc_context
from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator

from gisfire_experiments.thunderstorms.sobol_chart import COLORS
from gisfire_experiments.thunderstorms.sobol_chart import DPI
from gisfire_experiments.thunderstorms.sobol_chart import FONT
from gisfire_experiments.thunderstorms.sobol_chart import OKABE_ITO
from gisfire_experiments.thunderstorms.sobol_chart import STYLE
from src.apps.thunderstorms.build_thunderstorms import LOG_FORMAT

#: The figure's text, by language.
LABELS = {
    "en": {"x": "Flashes per episode", "y": "Episodes"},
    "ca": {"x": "Llamps per episodi", "y": "Episodis"},
}

#: The figure's size, taken to whole pixels at :data:`DPI` (2835 × 1654).
WIDTH_CM = 12.0
HEIGHT_CM = 7.0
WIDTH_PX = round(WIDTH_CM / 2.54 * DPI)
HEIGHT_PX = round(HEIGHT_CM / 2.54 * DPI)


def sturges(n: int) -> int:
    """Sturges's number of bins for ``n`` values: ``⌈log₂ n⌉ + 1``."""
    return math.ceil(math.log2(n)) + 1


def bin_edges(flashes: np.ndarray) -> np.ndarray:
    """The :func:`sturges` bins' edges, equally spaced in log₁₀ from the fewest flashes to
    the most.

    Raises
    ------
    ValueError
        If there are no episodes, or they all have the same number of flashes.
    """
    if not len(flashes):
        raise ValueError("The file has no episodes")
    low, high = flashes.min(), flashes.max()
    if low == high:
        raise ValueError(f"Every episode has the same number of flashes ({low})")
    edges = np.logspace(math.log10(low), math.log10(high), sturges(len(flashes)) + 1)
    # 10 ** log10(x) can miss x by a rounding, and leave the largest episode out of the last bin.
    edges[0], edges[-1] = low, high
    return edges


def histogram(flashes: np.ndarray, language: str = "en") -> Figure:
    """The figure of the episodes' flashes (see the module's docstring)."""
    labels = LABELS[language]
    with rc_context(STYLE):
        figure = Figure(figsize=(WIDTH_PX / DPI, HEIGHT_PX / DPI), layout="constrained",
                        facecolor=COLORS["surface"])
        ax = figure.subplots()
        ax.hist(flashes, bins=bin_edges(flashes), color=OKABE_ITO["blue"],
                edgecolor=COLORS["surface"], linewidth=0.5, zorder=2)
        ax.set_xscale("log")
        ax.yaxis.set_major_locator(MaxNLocator(integer=True))
        ax.set_xlabel(labels["x"])
        ax.set_ylabel(labels["y"])
        ax.grid(axis="y", color=COLORS["grid"], linewidth=0.5)
        ax.set_axisbelow(True)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        ax.tick_params(length=2.0, width=0.5)
    return figure


def parse_arguments(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Draw the histogram of an episodes file's flashes (PNG).")
    parser.add_argument("episodes", type=Path, help="an episodes file of episodes.py")
    parser.add_argument("--output", type=Path, default=None,
                        help="the PNG file (default: beside the episodes, "
                             "<episodes>_histogram_<language>.png)")
    parser.add_argument("--language", choices=sorted(LABELS), default="en",
                        help="the language of the figure's text (default: en)")
    parser.add_argument("--log-level", default=os.getenv("GISFIRE_LOG_LEVEL", "INFO"),
                        choices=["CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"],
                        help="verbosity (env: GISFIRE_LOG_LEVEL, default INFO)")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_arguments(argv)
    logging.basicConfig(level=args.log_level, format=LOG_FORMAT)
    logger = logging.getLogger("episodes-histogram")
    output = args.output or args.episodes.with_name(
        f"{args.episodes.stem}_histogram_{args.language}.png")
    try:
        font_manager.findfont(font_manager.FontProperties(family=FONT), fallback_to_default=False)
    except ValueError:
        logger.warning("%s is not installed: the figure uses matplotlib's default font", FONT)
    try:
        flashes = pd.read_csv(args.episodes, usecols=["flashes"])["flashes"].to_numpy()
        figure = histogram(flashes, args.language)
        output.parent.mkdir(parents=True, exist_ok=True)
        figure.savefig(output, dpi=DPI, format="png", facecolor=COLORS["surface"])
    except (OSError, ValueError) as error:
        logger.error("%s", error)
        return 1
    logger.info("Wrote %s: %d episodes in %d bins", output, len(flashes), sturges(len(flashes)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
