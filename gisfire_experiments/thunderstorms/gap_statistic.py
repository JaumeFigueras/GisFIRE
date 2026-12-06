#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Gap statistic of the sweep's share of isolated flashes, per episode, over its grid.

::

    python3 -m gisfire_experiments.thunderstorms.gap_statistic \\
        time_distance_galanaki_FMI_gap_finland-100-q1.csv [--speeds] [--output-dir DIR]

Reads a gap file written by the sweep's ``--sensitivity --gap``
(:mod:`gisfire_experiments.thunderstorms.sweep`), of any algorithm and
provider, with or without ``--periods``, of a grid or of ``--defaults``, and
writes, for each combination of the parameters, how far the real data's share
of isolated flashes falls below its share in the shuffled copies. Nothing is
read from the database, so a file copied from another machine will do.

The gap
-------

The gap statistic (Tibshirani, R., Walther, G. & Hastie, T. (2001), Estimating
the number of clusters in a data set via the gap statistic, *Journal of the
Royal Statistical Society: Series B* 63(2), 411–423) compares a clustering
criterion ``W`` on the data with its values on reference data that hold no
clusters. Here ``W`` is ``isolated_pct``, the share of the zone flashes
clustered that end in no thunderstorm, and the reference data are the sweep's
shuffled copies of each period: the same flashes in the same places, as many
each minute, but with their times permuted, so that no storm is left (see the
sweep's *Shuffled runs*). For an episode and a combination, with ``W`` the real
run's ``isolated_pct`` and ``W*`` the ``isolated_pct`` of each of the ``B``
shuffled runs::

    gap = mean(W*) − W

in percentage points: how many points of the episode's flashes fewer than
chance the real data leave isolated. Two departures from the article:

* the difference is taken in percentage points, not between logarithms:
  ``W`` is already a share of the episode's flashes, from 0 to 100, so the
  differences compare across episodes and combinations, and ``W`` reaches 0
  (every flash in a thunderstorm), where a logarithm has no value;
* the reference is the shuffle of the times, not points drawn uniformly over
  the data's box: it keeps where the lightning falls and when it is most
  frequent, and breaks only the link between the two, the idea of the
  permutation tests of Knox, E. G. (1964), The detection of space-time
  interactions, *Journal of the Royal Statistical Society: Series C* 13(1),
  25–30, and Mantel, N. (1967), The detection of disease clustering and a
  generalized regression approach, *Cancer Research* 27(2), 209–220.

A combination that groups everything, or nothing, leaves the real and the
shuffled data alike (``W`` and ``W*`` both near 0, or both near 100), and its
gap is near 0: the gap is largest where the parameters find storms that chance
does not make. The shuffles' standard deviation (over ``B``, as in the
article) tells how far a gap stands out from their own spread.

Each episode's maximum
----------------------

In each episode, the combination of the largest gap is its **maximum**. When
``k`` combinations share it, each one takes ``1/k`` of the episode, so the
maxima add up to the episodes. An episode whose largest gap is not above 0 (its
real data leave as many flashes isolated as chance, or more, whatever the
combination) has no maximum; it still counts in the medians and the bootstrap,
as every episode weighs the same.

The bootstrap
-------------

How firm the combination of the largest median gap is: :data:`RESAMPLES`
samples of the episodes, as many as there are, drawn with replacement, and in
each sample the combination of the largest median gap over its episodes
(``1/k`` each when ``k`` share it, none when it is not above 0). The share of
the samples each combination takes is its ``bootstrap_best``. The episodes are
drawn, in increasing order of their number, with the sweep's Park & Miller
generator (:func:`~gisfire_experiments.thunderstorms.sweep.next_seed`) from
its seed (:data:`~gisfire_experiments.thunderstorms.sweep.SEED`), one value
``Z`` drawing the episode ``(Z − 1)·n // (2³¹ − 2)`` of the ``n``, so a file
gives the same shares on every computer, with any version of numpy.

The maxima and the bootstrap's shares are counted per combination, so they add
up over any parameters: a matrix of two of Cellsearch's four parameters sums
them over the other two.

The file read
-------------

The parameters are the file's columns between ``experiment_id`` and the
statistics, so an algorithm added to the sweep needs nothing here. The sweep's
speed columns, after the statistics, are not used without ``--speeds``: a file
with them gives the same files as one without. A level
written as an empty cell (Cellsearch's C off) is a level of its own. The file is
refused unless every combination of every episode has one real row and ``B``
shuffled ones (the same ``B`` for all), every episode holds the same
combinations, and every row has an ``isolated_pct`` (empty when no zone flash
was clustered).

The files
---------

Beside the input file, or in ``--output-dir``, named after it:

* ``<input>_gap.csv``: one row per episode and combination: ``episode`` (empty
  for a file of one period), ``flashes`` (the episode's zone flashes), the
  parameters (as written in the input), ``isolated_pct`` (the real run's),
  ``shuffled_mean`` and ``shuffled_sd`` (of the ``B`` shuffled runs'
  ``isolated_pct``, the standard deviation over ``B``), ``gap`` and ``best``
  (1 at the episode's maximum, ``1/k`` when ``k`` share it, 0 elsewhere and
  in an episode without one);
* ``<input>_gap_summary.csv``: one row per combination: the parameters, ``n``
  (the episodes), the gap's ``mean``, ``median``, first and third quartiles
  (``q1``, ``q3``: pandas' default, Hyndman & Fan's type 7, as the Sobol
  summary), interquartile range (``iqr``, ``q3 − q1``), ``min`` and ``max``
  over the episodes, ``episodes_best`` (the episodes whose maximum it is, the
  sum of its ``best``) and ``bootstrap_best`` (its share of the bootstrap's
  samples, from 0 to 1).

The log names the combination of the largest median gap, the two combinations
of the largest bootstrap shares and the episodes without a maximum. The summary's
two figures, the median gaps and where the episodes' maxima fall, are drawn by
:mod:`gisfire_experiments.thunderstorms.gap_chart`.

Speeds
------

With ``--speeds`` (Jaume, 2026-12-05) the same file gives instead the gap of
the storms' speeds: how far each speed the sweep measures stands from what the
same measure gives on the shuffles, where the storms do not move. Each of the
seven speeds of the sweep's ``SPEED_VALUES`` (least squares, Hayward's, the lag
space and the four local ones) is analysed on its own, from its column
``speed_<value>_median_km_h``, the median over a run's storms. For an episode
and a combination, with ``V`` the real run's value and ``V*`` those of its
shuffled runs::

    gap = |V − median(V*)|

in km/h. Three departures from the gap of the isolated flashes:

* the shuffles are summed up by their **median**, not their mean: a shuffled
  run whose storms are mostly noise may give a very high speed;
* the gap is the **absolute value**: the real speed may be above the
  shuffles' (the storms move faster than noise drifts) or below them (noise
  spread over a storm gives higher speeds), and the gap measures how far it is
  in either direction; the signed difference is kept in the file, and the log
  counts the episodes on each side;
* a speed may be **missing**: a storm has one only with at least 10 flashes
  (the local speeds also with 30 minutes free of its ends), so a run whose
  storms are all smaller has none. ``median(V*)`` is taken over the shuffles
  that have one; the episode has no gap there when the real run or all of its
  shuffles have none, and it is left out of that combination's median, so ``n``
  may change from cell to cell. An episode with no gap anywhere has no
  maximum, and a combination without a gap does not compete in it; in each
  bootstrap sample a combination's median is over the sample's episodes that
  have a gap.

Each episode's maximum, the bootstrap and the checks of the file are as above.
A file without the speed columns (written by a sweep older than 2026-12-01) is
refused. The files, beside the input or in ``--output-dir``:

* ``<input>_speed_gap.csv``: one row per speed, episode and combination:
  ``speed``, ``episode``, ``flashes``, the parameters, ``real_km_h`` (``V``),
  ``shuffles`` (how many shuffled runs have the speed), ``shuffled_median_km_h``,
  ``shuffled_q1_km_h`` and ``shuffled_q3_km_h`` (of those runs' values, type
  7), ``signed_gap_km_h`` (``V − median(V*)``), ``gap_km_h`` and ``best``;
* ``<input>_speed_gap_summary.csv``: one row per speed and combination:
  ``speed``, the parameters, ``n`` (the episodes with a gap), ``above`` and
  ``below`` (those whose real speed is above or below the shuffles' median),
  then the gap's ``mean`` … ``bootstrap_best`` as in ``_gap_summary.csv``.

The log gives, per speed, the combination of the largest median gap, the
episodes without a maximum and how many episodes and combinations have the
real speed above and below the shuffles'.
:mod:`gisfire_experiments.thunderstorms.gap_chart` draws the summary, two
figures per speed, only when asked with its ``--speeds`` (Jaume, 2026-12-06: not
used in the study, never drawn by default).
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import warnings

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from gisfire_experiments.thunderstorms.sweep import (GAP_COLUMNS, GENERATOR_MODULUS, SEED,
                                                     SPEED_COLUMNS, SPEED_VALUES,
                                                     STATISTIC_COLUMNS, next_seed)
from src.apps.thunderstorms.build_thunderstorms import LOG_FORMAT

#: The columns of a gap file that are neither parameters nor statistics.
LEADING_COLUMNS = ("episode", "start", "end", *GAP_COLUMNS)

#: How many samples of the episodes the bootstrap draws.
RESAMPLES = 1000

#: The columns of the two files after the parameters (the first file's ``episode`` and
#: ``flashes`` come before them).
VALUE_COLUMNS = ["isolated_pct", "shuffled_mean", "shuffled_sd", "gap", "best"]
SUMMARY_COLUMNS = ["n", "mean", "median", "q1", "q3", "iqr", "min", "max", "episodes_best",
                   "bootstrap_best"]

#: ``--speeds``: the gap file's column of each speed, its median over a run's storms.
SPEED_MEDIAN_COLUMNS = {speed: f"speed_{speed}_median_km_h" for speed in SPEED_VALUES}

#: ``--speeds``: the columns of its two files after the parameters (``speed`` before them, and
#: the first file's ``episode`` and ``flashes``).
SPEED_VALUE_COLUMNS = ["real_km_h", "shuffles", "shuffled_median_km_h", "shuffled_q1_km_h",
                       "shuffled_q3_km_h", "signed_gap_km_h", "gap_km_h", "best"]
SPEED_SUMMARY_COLUMNS = ["n", "above", "below", *SUMMARY_COLUMNS[1:]]


def parameter_columns(columns: list[str]) -> list[str]:
    """The parameters swept: a gap file's columns between ``experiment_id`` and the
    statistics (and the speeds, which are not used)."""
    return [name for name in columns if name not in LEADING_COLUMNS
            and name not in STATISTIC_COLUMNS and name not in SPEED_COLUMNS]


def describe(levels: pd.Series) -> str:
    """A combination as ``name value, ...``, an empty level as ``empty``."""
    return ", ".join(f"{name} {'empty' if pd.isna(value) else value}"
                     for name, value in levels.items())


def maxima(gaps: np.ndarray) -> np.ndarray:
    """The maximum of each row of ``gaps`` (or of a single row): ``1/k`` at the ``k``
    places of its largest value, 0 elsewhere, and 0 everywhere in a row whose largest
    value is not above 0. An empty gap (NaN, a speed's) is never a maximum."""
    gaps = np.where(np.isnan(gaps), -np.inf, gaps)
    top = gaps.max(axis=-1, keepdims=True)
    tied = (gaps == top) & (top > 0)
    return tied / np.maximum(tied.sum(axis=-1, keepdims=True), 1)


def bootstrap_best(gaps: np.ndarray, resamples: int = RESAMPLES, seed: int = SEED) -> np.ndarray:
    """Each column's share of ``resamples`` samples of the rows of ``gaps`` (episodes ×
    combinations; as many rows as there are, with replacement) in which its median is
    the largest (see :func:`maxima`).

    The rows are drawn with the sweep's generator, from ``seed``: a value ``Z`` draws
    the row ``(Z − 1)·n // (2³¹ − 2)``. With empty gaps (NaN, a speed's), each median is
    over the rows of the sample that have one, and a column with none does not compete.
    """
    n = len(gaps)
    median = np.nanmedian if np.isnan(gaps).any() else np.median
    shares = np.zeros(gaps.shape[1])
    for _ in range(resamples):
        rows = []
        for _ in range(n):
            seed = next_seed(seed)
            rows.append((seed - 1) * n // (GENERATOR_MODULUS - 1))
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)   # a column with no gap: NaN
            shares += maxima(median(gaps[rows], axis=0))
    return shares / resamples


def _episode(episode: Any) -> str:
    return "the period" if episode == "" else f"episode {episode}"


def _combinations(table: pd.DataFrame,
                  parameters: list[str]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The table with each row's ``combination`` (a number), and each combination's levels.

    Raises
    ------
    ValueError
        If the file has no shuffled rows, a combination of an episode does not have one real
        row and as many shuffled rows as the others, or the episodes do not hold the same
        combinations.
    """
    table = table.assign(combination=table.groupby(parameters, dropna=False,
                                                   sort=False).ngroup())
    levels = table.drop_duplicates("combination").set_index("combination")[parameters]
    counts = (table.groupby(["episode", "combination", "run"], sort=False).size()
              .unstack("run", fill_value=0).reindex(columns=["real", "shuffled"], fill_value=0))
    shuffles = counts.shuffled.mode().iloc[0]
    if shuffles < 1:
        raise ValueError("The file has no shuffled rows: it is not a sweep's gap file (--gap)")
    wrong = counts[(counts.real != 1) | (counts.shuffled != shuffles)]
    if len(wrong):
        (episode, combination), row = next(wrong.iterrows())
        raise ValueError(f"{_episode(episode)}, {describe(levels.loc[combination])}: "
                         f"{row.real} real and {row.shuffled} shuffled rows; every combination "
                         f"must have 1 real row and {shuffles} shuffled rows, as the others")
    episodes = counts.index.get_level_values("episode").unique()
    present = counts.groupby(level="combination").size()
    absent = present[present != len(episodes)]
    if len(absent):
        raise ValueError(f"{describe(levels.loc[absent.index[0]])} is in {absent.iloc[0]} of the "
                         f"{len(episodes)} episodes: every episode must hold the same "
                         f"combinations")
    return table, levels


def analyse(table: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, list[Any]]:
    """The gap of every episode and combination, its summary per combination, and the
    episodes without a maximum.

    Raises
    ------
    ValueError
        If the file is not a gap file, a combination of an episode does not have one real
        row and as many shuffled rows as the others, the episodes do not hold the same
        combinations, or an ``isolated_pct`` is empty.
    """
    missing = [name for name in ("run", "flashes", "isolated_pct") if name not in table.columns]
    parameters = parameter_columns(list(table.columns))
    if missing or not parameters:
        raise ValueError(f"The file has no {', '.join(missing) or 'parameter'} column: it is not "
                         f"a sweep's gap file (--gap)")
    if "episode" not in table.columns:
        table = table.assign(episode="")
    empty = table.loc[table.isolated_pct.isna(), "episode"]
    if len(empty):
        raise ValueError(f"{_episode(empty.iloc[0])} has an empty isolated_pct (no zone flash "
                         f"clustered): it has no gap")

    table, levels = _combinations(table, parameters)

    real = table[table.run == "real"].set_index(["episode", "combination"])
    shuffled = (table[table.run == "shuffled"]
                .groupby(["episode", "combination"], sort=False)["isolated_pct"])
    values = real[["flashes", *parameters, "isolated_pct"]].assign(
        shuffled_mean=shuffled.mean(), shuffled_sd=shuffled.std(ddof=0))
    values["gap"] = values.shuffled_mean - values.isolated_pct
    gaps = values["gap"].unstack("combination")      # episodes (increasing) × combinations
    best = maxima(gaps.to_numpy())
    values["best"] = best[gaps.index.get_indexer(values.index.get_level_values("episode")),
                          gaps.columns.get_indexer(values.index.get_level_values("combination"))]

    q1, q3 = gaps.quantile(0.25), gaps.quantile(0.75)
    summary = levels.assign(
        n=gaps.count(), mean=gaps.mean(), median=gaps.median(), q1=q1, q3=q3, iqr=q3 - q1,
        min=gaps.min(), max=gaps.max(),
        episodes_best=values["best"].groupby(level="combination").sum(),
        bootstrap_best=pd.Series(bootstrap_best(gaps.to_numpy()), index=gaps.columns))
    no_maximum = list(gaps.index[best.sum(axis=1) == 0])
    return (values.reset_index()[["episode", "flashes", *parameters, *VALUE_COLUMNS]],
            summary.reset_index(drop=True)[[*parameters, *SUMMARY_COLUMNS]], no_maximum)


def speed_analyse(table: pd.DataFrame
                  ) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, list[Any]]]:
    """The speed gap of every speed, episode and combination, its summary per speed and
    combination, and each speed's episodes without a maximum (see `Speeds`_).

    Raises
    ------
    ValueError
        If the file is not a gap file, has no speed columns, a combination of an episode does
        not have one real row and as many shuffled rows as the others, or the episodes do
        not hold the same combinations.
    """
    missing = [name for name in ("run", "flashes") if name not in table.columns]
    parameters = parameter_columns(list(table.columns))
    if missing or not parameters:
        raise ValueError(f"The file has no {', '.join(missing) or 'parameter'} column: it is not "
                         f"a sweep's gap file (--gap)")
    if not set(SPEED_MEDIAN_COLUMNS.values()) <= set(table.columns):
        raise ValueError("The file has no speed columns: it was written before them (by a "
                         "sweep older than 2026-12-01), so it has no speed gap")
    if "episode" not in table.columns:
        table = table.assign(episode="")
    table, levels = _combinations(table, parameters)

    real = table[table.run == "real"].set_index(["episode", "combination"])
    shuffled = table[table.run == "shuffled"].groupby(["episode", "combination"], sort=False)
    frames, summaries, no_maximum = [], [], {}
    for speed, column in SPEED_MEDIAN_COLUMNS.items():
        speeds = shuffled[column]
        values = real[["flashes", *parameters]].assign(
            real_km_h=real[column], shuffles=speeds.count(), shuffled_median_km_h=speeds.median(),
            shuffled_q1_km_h=speeds.quantile(0.25), shuffled_q3_km_h=speeds.quantile(0.75))
        values["signed_gap_km_h"] = values.real_km_h - values.shuffled_median_km_h
        values["gap_km_h"] = values.signed_gap_km_h.abs()
        gaps = values["gap_km_h"].unstack("combination")    # episodes (increasing) × combinations
        best = maxima(gaps.to_numpy())
        index = values.index
        values["best"] = best[gaps.index.get_indexer(index.get_level_values("episode")),
                              gaps.columns.get_indexer(index.get_level_values("combination"))]

        q1, q3 = gaps.quantile(0.25), gaps.quantile(0.75)
        side = values.signed_gap_km_h.groupby(level="combination")
        summary = levels.assign(
            speed=speed, n=gaps.count(), above=side.agg(lambda signed: (signed > 0).sum()),
            below=side.agg(lambda signed: (signed < 0).sum()), mean=gaps.mean(),
            median=gaps.median(), q1=q1, q3=q3, iqr=q3 - q1, min=gaps.min(), max=gaps.max(),
            episodes_best=values["best"].groupby(level="combination").sum(),
            bootstrap_best=pd.Series(bootstrap_best(gaps.to_numpy()), index=gaps.columns))
        frames.append(values.reset_index().assign(speed=speed)[
            ["speed", "episode", "flashes", *parameters, *SPEED_VALUE_COLUMNS]])
        summaries.append(summary.reset_index(drop=True)[
            ["speed", *parameters, *SPEED_SUMMARY_COLUMNS]])
        no_maximum[speed] = list(gaps.index[best.sum(axis=1) == 0])
    return (pd.concat(frames, ignore_index=True), pd.concat(summaries, ignore_index=True),
            no_maximum)


def parse_arguments(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Gap statistic of the share of isolated flashes of a sweep's gap file, per "
                    "episode.")
    parser.add_argument("file", type=Path, help="a CSV file written by the sweep's --gap")
    parser.add_argument("--speeds", action="store_true",
                        help="the gap of the storms' speeds instead (written to "
                             "<file>_speed_gap.csv and <file>_speed_gap_summary.csv)")
    parser.add_argument("--output-dir", type=Path, default=None,
                        help="where the two files go (default: beside the input file)")
    parser.add_argument("--log-level", default=os.getenv("GISFIRE_LOG_LEVEL", "INFO"),
                        choices=["CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"],
                        help="verbosity (env: GISFIRE_LOG_LEVEL, default INFO)")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_arguments(argv)
    logging.basicConfig(level=args.log_level, format=LOG_FORMAT)
    logger = logging.getLogger("gap-statistic")
    directory = args.output_dir or args.file.parent
    kind = "speed_gap" if args.speeds else "gap"
    paths = (directory / f"{args.file.stem}_{kind}.csv",
             directory / f"{args.file.stem}_{kind}_summary.csv")
    try:
        # Only the columns used; the parameters as text, so they are written as read.
        columns = list(pd.read_csv(args.file, nrows=0).columns)
        parameters = parameter_columns(columns)
        used = {"episode", "run", "flashes", *parameters,
                *(SPEED_MEDIAN_COLUMNS.values() if args.speeds else ["isolated_pct"])}
        values, summary, no_maximum = (speed_analyse if args.speeds else analyse)(
            pd.read_csv(args.file, usecols=[name for name in columns if name in used],
                        dtype=dict.fromkeys(parameters, str)))
        directory.mkdir(parents=True, exist_ok=True)
        values.to_csv(paths[0], index=False, float_format="%.6f")
        summary.to_csv(paths[1], index=False, float_format="%.6f")
    except (OSError, ValueError) as error:
        logger.error("%s", error)
        return 1
    if args.speeds:
        for speed in SPEED_VALUES:
            part = summary[summary.speed == speed]
            if part["median"].isna().all():
                logger.info("%s: no gap (no speed in the real runs or in their shuffles)", speed)
                continue
            top = part.loc[part["median"].idxmax()]
            logger.info("%s: largest median gap %.2f km/h: %s", speed, top["median"],
                        describe(top[parameters]))
            logger.info("%s: episodes without a maximum (no gap above 0): %s", speed,
                        ", ".join(map(str, no_maximum[speed])) or "none")
            logger.info("%s: the real speed above the shuffles' median in %d episode "
                        "combination(s), below in %d", speed, part.above.sum(), part.below.sum())
        logger.info("Wrote %s and %s", *paths)
        return 0
    top = summary.loc[summary["median"].idxmax()]
    logger.info("%d episode(s), %d combination(s); largest median gap %.2f points: %s",
                top["n"], len(summary), top["median"], describe(top[parameters]))
    logger.info("Largest bootstrap shares: %s",
                "; ".join(f"{describe(row[parameters])} {100.0 * row.bootstrap_best:.1f} %"
                          for _, row in summary.nlargest(2, "bootstrap_best").iterrows()))
    logger.info("Episodes without a maximum (no gap above 0): %s",
                ", ".join(map(str, no_maximum)) or "none")
    logger.info("Wrote %s and %s", *paths)
    return 0


if __name__ == "__main__":
    sys.exit(main())
