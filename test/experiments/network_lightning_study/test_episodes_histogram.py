#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The histogram of the episodes' flashes, drawn off-screen."""

import logging
import struct

import matplotlib
import numpy as np
import pandas as pd
import pytest

from matplotlib import font_manager
from matplotlib.colors import to_hex
from matplotlib.ticker import LogFormatterSciNotation

from gisfire_experiments.network_lightning_study import episodes_histogram as histogram

matplotlib.use("Agg")


def episodes(flashes) -> pd.DataFrame:
    """An episodes file as ``episodes.py`` writes it, with these flash counts."""
    n = len(flashes)
    return pd.DataFrame({"episode": range(1, n + 1),
                         "start": ["2020-07-13T10:00:00.000+00:00"] * n,
                         "end": ["2020-07-13T12:00:00.000+00:00"] * n,
                         "duration_s": [7200.0] * n, "flashes": flashes,
                         "strokes": [2 * f for f in flashes]})


def png_size(path) -> tuple[int, int, float]:
    """Width and height in pixels, and resolution in dots per inch, from the PNG's chunks."""
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    width, height = struct.unpack(">II", data[16:24])
    at = data.index(b"pHYs")
    per_metre = struct.unpack(">I", data[at + 4:at + 8])[0]
    return width, height, per_metre * 0.0254


def test_sturges_is_the_ceiling_of_log2_n_plus_1():
    assert [histogram.sturges(n) for n in (1, 2, 3, 4, 5, 1024, 1025)] == [1, 2, 3, 3, 4, 11, 12]
    # Catalonia's two files.
    assert histogram.sturges(682) == 11
    assert histogram.sturges(1658) == 12


def test_the_bins_are_equally_wide_in_log_from_the_fewest_to_the_most_flashes():
    edges = histogram.bin_edges(np.array([1, 10, 100, 1000]))
    assert edges == pytest.approx([1.0, 10.0, 100.0, 1000.0])
    edges = histogram.bin_edges(np.arange(100, 783))
    assert len(edges) == 12
    assert np.diff(np.log10(edges)) == pytest.approx([np.log10(782 / 100) / 11] * 11)


def test_the_ends_are_the_fewest_and_the_most_flashes_exactly():
    # 10 ** log10(14661) is 14660.99…: the largest episode would fall out of the last bin.
    edges = histogram.bin_edges(np.array([100, 500, 2000, 14661]))
    assert edges[0] == 100
    assert edges[-1] == 14661


def test_every_episode_is_in_a_bar_the_last_one_closed():
    figure = histogram.histogram(np.array([1, 10, 100, 1000]))
    ax = figure.axes[0]
    # [1, 10), [10, 100), [100, 1000]: numpy's rule.
    assert [patch.get_height() for patch in ax.patches] == [1, 1, 2]
    figure = histogram.histogram(np.array([100, 500, 2000, 14661]))
    assert sum(patch.get_height() for patch in figure.axes[0].patches) == 4


def test_a_logarithmic_x_axis_labelled_with_powers_of_ten():
    ax = histogram.histogram(np.array([1, 10, 100, 1000])).axes[0]
    assert ax.get_xscale() == "log"
    assert type(ax.xaxis.get_major_formatter()) is LogFormatterSciNotation


def test_the_episodes_axis_counts_in_whole_episodes():
    ax = histogram.histogram(np.array([1, 10, 100, 1000])).axes[0]
    assert all(float(tick).is_integer() for tick in ax.get_yticks())


def test_the_bars_are_okabe_and_ito_s_blue_with_white_edges():
    ax = histogram.histogram(np.array([1, 10, 100, 1000])).axes[0]
    assert {to_hex(patch.get_facecolor()) for patch in ax.patches} == {"#0072b2"}
    assert {to_hex(patch.get_edgecolor()) for patch in ax.patches} == {"#ffffff"}


def test_the_labels_in_english_and_in_catalan():
    ax = histogram.histogram(np.array([1, 10, 100, 1000])).axes[0]
    assert (ax.get_xlabel(), ax.get_ylabel()) == ("Flashes per episode", "Episodes")
    assert ax.get_title() == ""
    ax = histogram.histogram(np.array([1, 10, 100, 1000]), language="ca").axes[0]
    assert (ax.get_xlabel(), ax.get_ylabel()) == ("Llamps per episodi", "Episodis")


def test_the_text_is_in_nimbus_sans():
    try:
        font_manager.findfont(font_manager.FontProperties(family="Nimbus Sans"),
                              fallback_to_default=False)
    except ValueError:
        pytest.skip("Nimbus Sans is not installed")
    ax = histogram.histogram(np.array([1, 10, 100, 1000])).axes[0]
    assert ax.xaxis.label.get_fontname() == "Nimbus Sans"


def test_without_the_font_it_warns_and_still_draws(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(histogram, "FONT", "No Such Font")
    source = tmp_path / "episodes.csv"
    episodes([1, 10, 100, 1000]).to_csv(source, index=False)
    with caplog.at_level(logging.WARNING):
        assert histogram.main([str(source)]) == 0
    assert "No Such Font is not installed" in caplog.text
    assert (tmp_path / "episodes_histogram_en.png").exists()


def test_the_png_is_12_by_7_cm_at_600_dpi(tmp_path):
    source = tmp_path / "catalunya-100.csv"
    episodes([100, 250, 800, 14661]).to_csv(source, index=False)
    output = tmp_path / "figure.png"
    assert histogram.main([str(source), "--output", str(output)]) == 0
    width, height, dpi = png_size(output)
    assert (width, height) == (2835, 1654)
    assert dpi == pytest.approx(600.0, abs=0.1)


def test_the_png_goes_beside_the_episodes_by_default_named_by_language(tmp_path):
    source = tmp_path / "catalunya-100.csv"
    episodes([100, 250, 800, 14661]).to_csv(source, index=False)
    assert histogram.main([str(source), "--language", "ca"]) == 0
    assert histogram.main([str(source)]) == 0
    assert (tmp_path / "catalunya-100_histogram_ca.png").exists()
    assert (tmp_path / "catalunya-100_histogram_en.png").exists()


@pytest.mark.parametrize("flashes, message", [([], "no episodes"),
                                              ([150, 150, 150], "same number of flashes")])
def test_a_file_with_nothing_to_bin_is_refused(tmp_path, caplog, flashes, message):
    source = tmp_path / "episodes.csv"
    episodes(flashes).to_csv(source, index=False)
    with caplog.at_level(logging.ERROR):
        assert histogram.main([str(source)]) == 1
    assert message in caplog.text
    assert not (tmp_path / "episodes_histogram_en.png").exists()


def test_a_file_without_flashes_is_refused(tmp_path, caplog):
    source = tmp_path / "episodes.csv"
    episodes([1, 10]).drop(columns="flashes").to_csv(source, index=False)
    with caplog.at_level(logging.ERROR):
        assert histogram.main([str(source)]) == 1
    assert "flashes" in caplog.text
