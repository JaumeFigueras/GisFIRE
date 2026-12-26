#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The bar graph of the months' days with episodes and flashes, drawn off-screen."""

import logging
import struct

import matplotlib
import pandas as pd
import pytest

from matplotlib import font_manager
from matplotlib.colors import to_hex

from gisfire_experiments.network_lightning_study import episodes_months_chart as chart

matplotlib.use("Agg")

#: FMI's 2018, G = 5 h, episodes of 100 flashes or more (the flashes, invented).
DAYS = [0, 0, 0, 2, 6, 9, 21, 17, 16, 0, 0, 0]
PERCENTAGES = [0.0, 0.0, 0.0, 2.82, 8.45, 12.68, 29.58, 23.94, 22.54, 0.0, 0.0, 0.0]
FLASHES = [0, 0, 0, 1, 5, 14, 40, 30, 10, 0, 0, 0]
FLASH_PERCENTAGES = [0.0, 0.0, 0.0, 1.0, 5.0, 14.0, 40.0, 30.0, 10.0, 0.0, 0.0, 0.0]


def months() -> pd.DataFrame:
    """A months file as ``episodes.py`` writes it."""
    return pd.DataFrame({"month": range(1, 13), "days": DAYS, "days_pct": PERCENTAGES,
                         "flashes": FLASHES, "flashes_pct": FLASH_PERCENTAGES})


@pytest.fixture
def source(tmp_path):
    path = tmp_path / "finland-months-100.csv"
    months().to_csv(path, index=False)
    return path


def png_size(path) -> tuple[int, int, float]:
    """Width and height in pixels, and resolution in dots per inch, from the PNG's chunks."""
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    width, height = struct.unpack(">II", data[16:24])
    at = data.index(b"pHYs")
    per_metre = struct.unpack(">I", data[at + 4:at + 8])[0]
    return width, height, per_metre * 0.0254


def test_the_percentages_are_read_in_the_months_order(source):
    days, flashes = chart.read_percentages(source)
    assert (days.tolist(), flashes.tolist()) == (PERCENTAGES, FLASH_PERCENTAGES)


def test_two_bars_per_month_that_touch_with_a_gap_between_months():
    left, right = chart.months_chart(PERCENTAGES, FLASH_PERCENTAGES).axes
    assert [patch.get_height() for patch in left.patches] == PERCENTAGES
    assert [patch.get_height() for patch in right.patches] == FLASH_PERCENTAGES
    for month, days, flashes in zip(range(1, 13), left.patches, right.patches, strict=True):
        assert days.get_x() + days.get_width() == pytest.approx(month)
        assert flashes.get_x() == pytest.approx(month)
        assert days.get_width() == flashes.get_width() < 0.5
    assert left.get_xticks().tolist() == list(range(1, 13))


@pytest.mark.parametrize("days, flashes", [(PERCENTAGES, FLASH_PERCENTAGES),
                                           (FLASH_PERCENTAGES, PERCENTAGES)])
def test_both_axes_are_linear_from_0_on_the_same_scale(days, flashes):
    figure = chart.months_chart(days, flashes)
    figure.canvas.draw()
    left, right = figure.axes
    assert (left.get_xscale(), left.get_yscale(), right.get_yscale()) == ("linear",) * 3
    assert left.get_ylim() == right.get_ylim()
    assert left.get_ylim()[0] == 0 and left.get_ylim()[1] > 40.0
    assert left.get_yticks().tolist() == right.get_yticks().tolist()
    assert (left.yaxis.get_label_position(), right.yaxis.get_label_position()) == ("left", "right")


def test_the_percentage_axes_are_labelled_in_whole_numbers():
    # A largest month of 15.32 % would otherwise be labelled every 2.5, with a decimal point.
    july = [15.32 if month == 7 else 0.0 for month in range(12)]
    figure = chart.months_chart(july, july)
    figure.canvas.draw()
    for ax in figure.axes:
        assert all(float(tick).is_integer() for tick in ax.get_yticks())
        assert all(label.get_text().isdigit() for label in ax.get_yticklabels())


def test_the_days_are_blue_and_the_flashes_orange_with_white_edges():
    left, right = chart.months_chart(PERCENTAGES, FLASH_PERCENTAGES).axes
    assert {to_hex(patch.get_facecolor()) for patch in left.patches} == {"#0072b2"}
    assert {to_hex(patch.get_facecolor()) for patch in right.patches} == {"#e69f00"}
    assert {to_hex(patch.get_edgecolor()) for patch in [*left.patches, *right.patches]} == {
        "#ffffff"}


@pytest.mark.parametrize("language, names", [("ca", ["Dies amb episodis", "Llamps"]),
                                             ("en", ["Days with episodes", "Flashes"])])
def test_the_legend_and_the_axes_name_the_bars(language, names):
    figure = chart.months_chart(PERCENTAGES, FLASH_PERCENTAGES, language=language)
    legend, = figure.legends
    assert [text.get_text() for text in legend.get_texts()] == names
    assert [to_hex(patch.get_facecolor()) for patch in legend.get_patches()] == [
        "#0072b2", "#e69f00"]
    assert [ax.get_ylabel() for ax in figure.axes] == [f"{name} (%)" for name in names]


def test_the_labels_in_catalan_by_default_and_in_english():
    ax = chart.months_chart(PERCENTAGES, FLASH_PERCENTAGES).axes[0]
    assert (ax.get_xlabel(), ax.get_ylabel()) == ("Mes", "Dies amb episodis (%)")
    assert [label.get_text() for label in ax.get_xticklabels()] == [
        "gen.", "febr.", "març", "abr.", "maig", "juny", "jul.", "ag.", "set.", "oct.", "nov.",
        "des."]
    assert ax.get_title() == ""
    ax = chart.months_chart(PERCENTAGES, FLASH_PERCENTAGES, language="en").axes[0]
    assert (ax.get_xlabel(), ax.get_ylabel()) == ("Month", "Days with episodes (%)")
    assert [label.get_text() for label in ax.get_xticklabels()] == [
        "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def test_the_text_is_in_nimbus_sans():
    try:
        font_manager.findfont(font_manager.FontProperties(family="Nimbus Sans"),
                              fallback_to_default=False)
    except ValueError:
        pytest.skip("Nimbus Sans is not installed")
    ax = chart.months_chart(PERCENTAGES, FLASH_PERCENTAGES).axes[0]
    assert ax.xaxis.label.get_fontname() == "Nimbus Sans"


def test_without_the_font_it_warns_and_still_draws(source, monkeypatch, caplog):
    monkeypatch.setattr(chart, "FONT", "No Such Font")
    with caplog.at_level(logging.WARNING):
        assert chart.main([str(source)]) == 0
    assert "No Such Font is not installed" in caplog.text
    assert source.with_name("finland-months-100_ca.png").exists()


def test_the_png_is_12_by_7_cm_at_600_dpi(source, tmp_path):
    output = tmp_path / "new" / "figure.png"
    assert chart.main([str(source), "--output", str(output)]) == 0
    width, height, dpi = png_size(output)
    assert (width, height) == (2835, 1654)
    assert dpi == pytest.approx(600.0, abs=0.1)


def test_the_png_goes_beside_the_months_by_default_named_by_language(source, tmp_path):
    assert chart.main([str(source)]) == 0
    assert chart.main([str(source), "--language", "en"]) == 0
    assert sorted(path.name for path in tmp_path.glob("*.png")) == [
        "finland-months-100_ca.png", "finland-months-100_en.png"]


@pytest.mark.parametrize("table, message", [
    (months().drop(columns="days_pct"), "days_pct"),
    (months().drop(columns="flashes_pct"), "flashes_pct"),
    (months().iloc[:11], "months 1 to 12"),
    (months().iloc[::-1], "months 1 to 12"),
    (months().assign(days=0, days_pct=None, flashes=0, flashes_pct=None), "no episodes"),
])
def test_a_wrong_or_empty_file_is_refused(tmp_path, caplog, table, message):
    source = tmp_path / "months.csv"
    table.to_csv(source, index=False)
    with caplog.at_level(logging.ERROR):
        assert chart.main([str(source)]) == 1
    assert message in caplog.text
    assert not list(tmp_path.glob("*.png"))
