#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Grouping of lightning into thunderstorms.

- :mod:`.flashes`: strokes and flashes, the input of the flash-based algorithms.
- :mod:`.flash_grouping`: strokes grouped into flashes (NLDN rule), for networks
  that publish strokes only.
- :mod:`.cell_statistics`: area (Tuomi & Larjavaara 2005, appendix), lifetime,
  flash rate and density of a group of flashes.
- :mod:`.chunking`: split a time-ordered sequence at quiet gaps.
- :mod:`.cellsearch_tuomi_larjavaara`: Cellsearch (Tuomi & Larjavaara 2005).
- :mod:`.time_distance_galanaki`: time-distance clustering (Galanaki et al. 2018).
- :mod:`.time_distance_hayward`: two-phase time-distance clustering (Hayward et al. 2023).
- :mod:`.storm_speed`: a storm's speed from its flashes (least squares, Hayward et
  al. 2023, Zandovskis et al.'s lag space, and a centred-window speedometer).
"""

from .cell_statistics import cell_area_km2
from .cell_statistics import density_per_100km2
from .cell_statistics import flash_rate_per_min
from .cell_statistics import lifetime_min
from .cellsearch_tuomi_larjavaara import ALGORITHM as CELLSEARCH_ALGORITHM
from .cellsearch_tuomi_larjavaara import CellsearchCancelled
from .cellsearch_tuomi_larjavaara import CellsearchParameters
from .cellsearch_tuomi_larjavaara import CellsearchResult
from .cellsearch_tuomi_larjavaara import cellsearch
from .cellsearch_tuomi_larjavaara import merge_summaries
from .chunking import split_at_gaps
from .flash_grouping import FlashGroupingParameters
from .flash_grouping import group_strokes
from .flashes import Flashes
from .flashes import Strokes
from .flashes import discard_by_error
from .flashes import strokes_to_flashes
from .storm_speed import StormSpeeds
from .storm_speed import storm_speeds
from .time_distance_galanaki import ALGORITHM as TIME_DISTANCE_ALGORITHM
from .time_distance_galanaki import TimeDistanceParameters
from .time_distance_galanaki import TimeDistanceResult
from .time_distance_galanaki import time_distance
from .time_distance_hayward import ALGORITHM as TIME_DISTANCE_HAYWARD_ALGORITHM
from .time_distance_hayward import TwoPhaseParameters
from .time_distance_hayward import two_phase_time_distance

__all__ = [
    "CELLSEARCH_ALGORITHM",
    "CellsearchCancelled",
    "CellsearchParameters",
    "CellsearchResult",
    "FlashGroupingParameters",
    "Flashes",
    "StormSpeeds",
    "Strokes",
    "TIME_DISTANCE_ALGORITHM",
    "TIME_DISTANCE_HAYWARD_ALGORITHM",
    "TimeDistanceParameters",
    "TimeDistanceResult",
    "TwoPhaseParameters",
    "cell_area_km2",
    "cellsearch",
    "density_per_100km2",
    "discard_by_error",
    "flash_rate_per_min",
    "group_strokes",
    "lifetime_min",
    "merge_summaries",
    "split_at_gaps",
    "storm_speeds",
    "strokes_to_flashes",
    "time_distance",
    "two_phase_time_distance",
]
