#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for the Alembic migrations.

The test suite builds its schema with ``Base.metadata.create_all()``, so the
migrations are never exercised by the model tests. Nothing would then catch the
usual mistake: changing a model and forgetting to generate the migration that
goes with it. These tests run the migrations against a real (ephemeral)
PostgreSQL and compare the result with the models.
"""

import datetime
import importlib.util
import math

import pytest

from alembic.autogenerate import compare_metadata
from alembic.command import downgrade
from alembic.command import upgrade
from alembic.config import Config
from alembic.migration import MigrationContext
from geoalchemy2 import alembic_helpers
from sqlalchemy import create_engine
from sqlalchemy import inspect
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

import src.providers  # noqa: F401  (registers the provider tables on Base.metadata)

from src.data_model import Base
from src.settings import ROOT_DIR


#: The QGIS views the migrations create, each with the geometry column it
#: exposes and the type and SRID that column must have. Keeping the expectation
#: here rather than reading it back from the migration is the point: a view whose
#: geometry stops being detectable is a broken QGIS layer, and the test has to
#: fail on it instead of following the change.
VIEWS = {
    "v_gwis_wildfire": ("perimeter", "MULTIPOLYGON", 4326),
    "v_gfa_wildfire": ("perimeter", "MULTIPOLYGON", 4326),
    "v_gfa_ignition": ("geometry", "POINT", 4326),
    "v_icnf_wildfire_4326": ("perimeter", "MULTIPOLYGON", 4326),
    "v_icnf_wildfire_3763": ("perimeter", "MULTIPOLYGON", 3763),
    "v_egif_ignition": ("geometry", "POINT", 4326),
    # A POINT on a wildfire view, alone among them: EGIF publishes no perimeter,
    # so the fire is mapped at the point it started. See revision 9a3d61c07e84.
    "v_egif_wildfire": ("geometry", "POINT", 4326),
    "v_darpa_wildfire_4326": ("perimeter", "MULTIPOLYGON", 4326),
    "v_darpa_wildfire_25831": ("perimeter", "MULTIPOLYGON", 25831),
    "v_rediam_wildfire_4326": ("perimeter", "MULTIPOLYGON", 4326),
    "v_rediam_wildfire_25830": ("perimeter", "MULTIPOLYGON", 25830),
    "v_rediam_ignition": ("geometry", "POINT", 4326),
    "v_greece_ffa_ignition": ("geometry", "POINT", 4326),
    # The second POINT on a wildfire view, after v_egif_wildfire and for the same
    # reason: the Greek Fire Service publishes no perimeter either. See revision
    # 7d2e51b8c39f — and note that this view shows only the fifth of the dataset
    # that has a point at all, no year before 2020 publishing one.
    "v_greece_ffa_wildfire": ("geometry", "POINT", 4326),
    "v_nbac_wildfire_4326": ("perimeter", "MULTIPOLYGON", 4326),
    "v_nbac_wildfire_3978": ("perimeter", "MULTIPOLYGON", 3978),
    "v_nfdb_ignition": ("geometry", "POINT", 4326),
    # The third POINT on a wildfire view, after v_egif_wildfire and
    # v_greece_ffa_wildfire: the Canadian agencies publish a location, not a shape.
    # Unlike the Greek one this LEFT JOINs its ignition, so a report with no usable
    # coordinate is a feature that does not draw rather than a row that vanishes.
    "v_nfdb_wildfire": ("geometry", "POINT", 4326),
    # The only perimeter provider with a single wildfire view. ICNF, DARPA, REDIAM
    # and NBAC each get a pair because each publishes on a national grid kept beside
    # the EPSG:4326 reprojection; CONAFOR publishes in EPSG:4326 already, so there is
    # no second CRS to expose. See revision 6c2e94ab13d8.
    "v_conafor_wildfire": ("perimeter", "MULTIPOLYGON", 4326),
    "v_inab_ignition": ("geometry", "POINT", 4326),
    # The fourth POINT on a wildfire view, after v_egif_wildfire,
    # v_greece_ffa_wildfire and v_nfdb_wildfire: INAB publishes no perimeter — nor
    # any burnt area at all — so the fire is mapped where it was reported. See
    # revision c5e91a2b8d43.
    "v_inab_wildfire": ("geometry", "POINT", 4326),
    # Chile's CONAF — seven views, and the first provider needing more than two per
    # spatial table. ICNF, DARPA, REDIAM and NBAC each publish on one national grid
    # and get a 4326 view plus one grid view; Chile publishes the mainland on
    # EPSG:32719 and Easter Island on EPSG:32712, and a view has one geometry column
    # with one SRID, so each spatial table needs three. See revision 9d4a06e3f2b8.
    #
    # The two grid views of a pair are disjoint, not alternative renderings: the
    # 32719 one carries the 95,625 mainland rows and the 32712 one the 243 Rapa Nui
    # rows. Only the 4326 view of each pair shows the whole dataset.
    "v_conaf_ignition_4326": ("geometry", "POINT", 4326),
    "v_conaf_ignition_32719": ("geometry", "POINT", 32719),
    "v_conaf_ignition_32712": ("geometry", "POINT", 32712),
    # The fifth POINT on a wildfire view, after v_egif_wildfire,
    # v_greece_ffa_wildfire, v_nfdb_wildfire and v_inab_wildfire: CONAF's seasonal
    # archive publishes a location, not a shape. Unlike the Canadian one it INNER
    # JOINs its ignition, because conaf_wildfire.ignition_id is NOT NULL.
    "v_conaf_wildfire": ("geometry", "POINT", 4326),
    "v_conaf_magnitud_wildfire_4326": ("perimeter", "MULTIPOLYGON", 4326),
    "v_conaf_magnitud_wildfire_32719": ("perimeter", "MULTIPOLYGON", 32719),
    "v_conaf_magnitud_wildfire_32712": ("perimeter", "MULTIPOLYGON", 32712),
    # One perimeter view and not two, alone among the perimeter providers: CSIRO
    # publishes on EPSG:4283, geographic degrees 1.8 m from EPSG:4326, so there is
    # no second geometry to expose. See revision ac2b51efcb0f.
    "v_csiro_wildfire": ("perimeter", "MULTIPOLYGON", 4326),
    # The same view with ``WHERE fire_type = 'bushfire'``. Half of the Australian
    # archive is prescribed burning, so the layer a map of wildfire needs is not the
    # layer of everything. See revision 5d8a2f4c6b19.
    "v_csiro_bushfire": ("perimeter", "MULTIPOLYGON", 4326),
    # New Zealand's WOD: a pair per spatial table, EPSG:4326 and the NZTM2000 grid it
    # publishes on. The wildfire pair holds every record, the point ones with a NULL
    # perimeter; the ignition pair carries the terrain and weather as well. See
    # revision 2f5e28048454.
    "v_wod_wildfire": ("perimeter", "MULTIPOLYGON", 4326),
    "v_wod_wildfire_2193": ("perimeter", "MULTIPOLYGON", 2193),
    "v_wod_ignition": ("geometry", "POINT", 4326),
    "v_wod_ignition_2193": ("geometry", "POINT", 2193),
    # MeteoCat's lightning strokes, the first views that are not about fires: three,
    # one per CRS — the EPSG:4326 reprojection, the ETRS89 point as published and
    # ETRS89 / UTM 31N. The 25831 one is the only view whose geometry is computed
    # rather than selected, cast back to keep its typmod and backed by an expression
    # index. See revision 9c4f1a7e3b62.
    "v_meteocat_lightning_4326": ("geometry", "POINT", 4326),
    "v_meteocat_lightning_4258": ("geometry", "POINT", 4258),
    "v_meteocat_lightning_25831": ("geometry", "POINT", 25831),
    # FMI's lightning strokes, the same three as MeteoCat's: EPSG:4326, the ETRS89
    # point as published, and ETRS89 / TM35FIN, computed, cast back and backed by
    # an expression index. See revision 95b95aac852f.
    "v_fmi_lightning_4326": ("geometry", "POINT", 4326),
    "v_fmi_lightning_4258": ("geometry", "POINT", 4258),
    "v_fmi_lightning_3067": ("geometry", "POINT", 3067),
    # The Alaska network's strokes (USWFS): two views, not three — the release is in
    # WGS 84, so the 4326 point is the one published. The 3338 one (NAD83 / Alaska
    # Albers) is computed, cast back and backed by a *partial* expression index on
    # ``lightning``, where the point lives. See revision fdc1d32daef2.
    "v_alaska_uswfs_lightning_4326": ("geometry", "POINT", 4326),
    "v_alaska_uswfs_lightning_3338": ("geometry", "POINT", 3338),
    # Thunderstorms, inferred from the strokes: seven layers, each in EPSG:4326 and
    # in UTM 31N. Only the 4326 concave hulls and centres are selected straight from
    # a table; every other geometry is computed and cast back. See revision
    # 7a1c4e9b2d56.
    "v_thunderstorm": ("geometry", "POLYGON", 4326),
    "v_thunderstorm_25831": ("geometry", "POLYGON", 25831),
    "v_thunderstorm_convex_hull": ("geometry", "POLYGON", 4326),
    "v_thunderstorm_convex_hull_25831": ("geometry", "POLYGON", 25831),
    "v_thunderstorm_evolution": ("geometry", "POINT", 4326),
    "v_thunderstorm_evolution_25831": ("geometry", "POINT", 25831),
    "v_thunderstorm_evolution_hull": ("geometry", "POLYGON", 4326),
    "v_thunderstorm_evolution_hull_25831": ("geometry", "POLYGON", 25831),
    "v_thunderstorm_evolution_convex_hull": ("geometry", "POLYGON", 4326),
    "v_thunderstorm_evolution_convex_hull_25831": ("geometry", "POLYGON", 25831),
    "v_thunderstorm_vector": ("geometry", "LINESTRING", 4326),
    "v_thunderstorm_vector_25831": ("geometry", "LINESTRING", 25831),
    "v_thunderstorm_path": ("geometry", "LINESTRING", 4326),
    "v_thunderstorm_path_25831": ("geometry", "LINESTRING", 25831),
    # Cellsearch (Tuomi & Larjavaara 2005): the running centre after each flash,
    # and the line through them per cell. See revision e7147a41b62b.
    "v_thunderstorm_cellsearch_centre": ("geometry", "POINT", 4326),
    "v_thunderstorm_cellsearch_centre_25831": ("geometry", "POINT", 25831),
    "v_thunderstorm_cellsearch_path": ("geometry", "LINESTRING", 4326),
    "v_thunderstorm_cellsearch_path_25831": ("geometry", "LINESTRING", 25831),
    # The nine thunderstorm layers again in ETRS89 / TM35FIN, FMI's grid: the
    # same SQL as their 25831 twins. See revision 5353369ebdc8.
    "v_thunderstorm_3067": ("geometry", "POLYGON", 3067),
    "v_thunderstorm_convex_hull_3067": ("geometry", "POLYGON", 3067),
    "v_thunderstorm_evolution_3067": ("geometry", "POINT", 3067),
    "v_thunderstorm_evolution_hull_3067": ("geometry", "POLYGON", 3067),
    "v_thunderstorm_evolution_convex_hull_3067": ("geometry", "POLYGON", 3067),
    "v_thunderstorm_vector_3067": ("geometry", "LINESTRING", 3067),
    "v_thunderstorm_path_3067": ("geometry", "LINESTRING", 3067),
    "v_thunderstorm_cellsearch_centre_3067": ("geometry", "POINT", 3067),
    "v_thunderstorm_cellsearch_path_3067": ("geometry", "LINESTRING", 3067),
    # And in NAD83 / Alaska Albers, the Alaska network's CRS: the same SQL as their
    # 3067 twins. See revision 92cfa94c65e5.
    "v_thunderstorm_3338": ("geometry", "POLYGON", 3338),
    "v_thunderstorm_convex_hull_3338": ("geometry", "POLYGON", 3338),
    "v_thunderstorm_evolution_3338": ("geometry", "POINT", 3338),
    "v_thunderstorm_evolution_hull_3338": ("geometry", "POLYGON", 3338),
    "v_thunderstorm_evolution_convex_hull_3338": ("geometry", "POLYGON", 3338),
    "v_thunderstorm_vector_3338": ("geometry", "LINESTRING", 3338),
    "v_thunderstorm_path_3338": ("geometry", "LINESTRING", 3338),
    "v_thunderstorm_cellsearch_centre_3338": ("geometry", "POINT", 3338),
    "v_thunderstorm_cellsearch_path_3338": ("geometry", "LINESTRING", 3338),
}

#: Dataset views with no geometry column, loaded by QGIS as plain tables. They are
#: checked like the others except for the geometry registration.
#:
#: South Korea's KFS statistics publish place names and no coordinate, so the view
#: has no geometry to select. See revision a8ac4314f84e.
TABLE_VIEWS = {
    "v_kfs_wildfire",
}



@pytest.fixture
def alembic_config(postgresql):
    """An Alembic ``Config`` pointing at the ephemeral test database."""
    info = postgresql.info
    url = f"postgresql+psycopg://{info.user}:{info.password or ''}@{info.host}:{info.port}/{info.dbname}"
    config = Config(str(ROOT_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT_DIR / "alembic"))
    # Overrides the URL that alembic/env.py builds from the environment, so the
    # tests can never touch the real database configured in .env.
    config.set_main_option("sqlalchemy.url", url)
    config.attributes["configure_logger"] = False
    return config, url


def test_migrations_upgrade_to_head(alembic_config):
    """``alembic upgrade head`` builds the whole schema from an empty database."""
    config, url = alembic_config
    upgrade(config, "head")

    engine = create_engine(url)
    tables = set(inspect(engine).get_table_names())
    engine.dispose()

    assert {"data_provider", "wildfire", "gwis_wildfire"} <= tables


def test_migrations_match_the_models(alembic_config):
    """After upgrading, the database matches ``Base.metadata`` exactly.

    A failure here means a model was changed without generating the matching
    revision — run ``make migration M="..."``.
    """
    config, url = alembic_config
    upgrade(config, "head")

    engine = create_engine(url)
    with engine.connect() as connection:
        context = MigrationContext.configure(
            connection,
            opts={
                "include_object": alembic_helpers.include_object,
                "compare_type": True,
                "compare_server_default": True,
            },
        )
        differences = compare_metadata(context, Base.metadata)
    engine.dispose()

    assert differences == []


@pytest.mark.parametrize("table", ["wildfire", "ignition", "lightning", "thunderstorm_experiment",
                                   "thunderstorm", "thunderstorm_tracking",
                                   "thunderstorm_evolution", "thunderstorm_cellsearch_flash"])
def test_the_sequence_backed_ids_have_a_usable_sequence(alembic_config, table):
    """The wildfire importers draw ids with ``nextval(pg_get_serial_sequence(...))``.

    ``compare_metadata`` does not catch a primary key created as a plain integer
    instead of a ``SERIAL``: the difference is a missing owned sequence, not a
    type or a default the model states explicitly. So the drift test would pass
    while the import fails on ``nextval(NULL)``. This checks the sequence directly
    on the schema the *migrations* build, not the one ``create_all`` builds.
    """
    config, url = alembic_config
    upgrade(config, "head")

    engine = create_engine(url)
    with engine.connect() as connection:
        sequence = connection.execute(
            text("SELECT pg_get_serial_sequence(:table, 'id')"), {"table": table}
        ).scalar()
        assert sequence is not None, f"{table}.id has no owned sequence"
        # And it actually advances, which is all the transform asks of it.
        assert connection.execute(text(f"SELECT nextval('{sequence}')")).scalar() >= 1
    engine.dispose()


@pytest.mark.parametrize("view", sorted(VIEWS.keys() | TABLE_VIEWS))
def test_the_dataset_views_are_queryable(alembic_config, view):
    """Each dataset view exists after upgrading and its ``SELECT`` runs.

    ``CREATE VIEW`` already parses the query against the real schema, so a view
    naming a column that does not exist fails the upgrade rather than this
    assertion. What is checked here is the step after that: the join actually
    executes, and the view is a view rather than something the recipe left half
    made.
    """
    config, url = alembic_config
    upgrade(config, "head")

    engine = create_engine(url)
    with engine.connect() as connection:
        assert view in set(inspect(engine).get_view_names())
        # Empty database, so the count is 0 — running the query is the assertion.
        assert connection.execute(text(f"SELECT count(*) FROM {view}")).scalar() == 0
    engine.dispose()


@pytest.mark.parametrize("view", sorted(VIEWS.keys() | TABLE_VIEWS))
def test_the_dataset_views_carry_a_qgis_usable_key(alembic_config, view):
    """Every view exposes ``id`` as a plain integer.

    QGIS cannot infer a primary key for a view: it needs a unique integer column
    to identify features with, and picks ``id`` here. A view that returned it as
    ``bigint``, or dropped it, would still load in QGIS and then misbehave on
    selection and editing, so it is checked explicitly.
    """
    config, url = alembic_config
    upgrade(config, "head")

    engine = create_engine(url)
    with engine.connect() as connection:
        data_type = connection.execute(
            text(
                "SELECT data_type FROM information_schema.columns "
                "WHERE table_name = :view AND column_name = 'id'"
            ),
            {"view": view},
        ).scalar()
    engine.dispose()

    assert data_type == "integer"


@pytest.mark.parametrize("view", sorted(VIEWS))
def test_the_dataset_views_register_their_geometry(alembic_config, view):
    """PostGIS resolves each view's geometry column, with the right type and SRID.

    This is the property the views are written around. Selecting a geometry
    column straight through keeps its type modifier, which is what puts the view
    in ``geometry_columns`` and lets QGIS detect geometry type and SRID on its
    own. Wrap that column in a function without casting the result back and the
    entry silently degrades to an untyped ``GEOMETRY`` with SRID 0 — the view
    still loads, but only after the user fills the two in by hand.
    """
    config, url = alembic_config
    upgrade(config, "head")

    column, geometry_type, srid = VIEWS[view]
    engine = create_engine(url)
    with engine.connect() as connection:
        registered = connection.execute(
            text(
                "SELECT type, srid FROM geometry_columns "
                "WHERE f_table_name = :view AND f_geometry_column = :column"
            ),
            {"view": view, "column": column},
        ).one_or_none()
    engine.dispose()

    assert registered is not None, f"{view}.{column} is not registered in geometry_columns"
    assert tuple(registered) == (geometry_type, srid)


def test_a_dataset_view_flattens_the_two_tables(alembic_config):
    """A wildfire inserted across the inheritance comes back as one view row.

    The other view tests check shape; this one checks the join is right. The
    parent's columns, the subclass's identifier and the provider's name have to
    arrive on a single row, and ``start_date_time_local`` has to give back the
    wall-clock reading the provider published — 2021-07-29 local from the instant
    ``2021-07-29T07:00:00Z`` and ``America/Los_Angeles``, the worked example in
    the ``wildfire`` module docstring.
    """
    config, url = alembic_config
    upgrade(config, "head")

    engine = create_engine(url)
    with engine.begin() as connection:
        provider_id = connection.execute(
            text(
                "INSERT INTO data_provider (name, product, full_name) "
                "VALUES ('GWIS', 'Global Wildfire Database', 'Global Wildfire Information System') "
                "RETURNING id"
            )
        ).scalar()
        wildfire_id = connection.execute(
            text(
                "INSERT INTO wildfire (type, data_provider_id, start_date_time, time_zone, perimeter) "
                "VALUES ('gwis_wildfire', :provider_id, '2021-07-29T07:00:00Z', 'America/Los_Angeles', "
                "ST_GeomFromText('MULTIPOLYGON(((0 0, 0 1, 1 1, 1 0, 0 0)))', 4326)) "
                "RETURNING id"
            ),
            {"provider_id": provider_id},
        ).scalar()
        connection.execute(
            text("INSERT INTO gwis_wildfire (id, gwis_id) VALUES (:id, '24935861')"),
            {"id": wildfire_id},
        )

    with engine.connect() as connection:
        row = connection.execute(
            text(
                "SELECT id, gwis_id, data_provider_name, admin_boundary_name, "
                "start_date_time_local, end_date_time_local, ST_SRID(perimeter) "
                "FROM v_gwis_wildfire"
            )
        ).one()
    engine.dispose()

    assert row.id == wildfire_id
    assert row.gwis_id == "24935861"
    assert row.data_provider_name == "GWIS"
    # LEFT JOIN: an unresolved boundary must not drop the fire from the view.
    assert row.admin_boundary_name is None
    assert row.start_date_time_local == datetime.datetime(2021, 7, 29, 0, 0)
    # NULL in, NULL out — the fire is still burning, not extinguished at epoch.
    assert row.end_date_time_local is None
    assert row.st_srid == 4326


def test_the_egif_wildfire_view_keeps_a_fire_that_has_no_coordinate(alembic_config):
    """A *parte* with no published point must still be a row in the layer.

    ``v_egif_wildfire`` inner-joined the ignition while ``ignition_id`` was
    NOT NULL. Now that 22,855 fires of the 2004-2023 archive are known to publish
    no coordinate, that join would drop 9% of the data from the view while leaving
    it looking perfectly healthy — the failure mode a test has to exist for. The
    fire arrives with a NULL geometry instead: a feature with no location rather
    than no feature.
    """
    config, url = alembic_config
    upgrade(config, "head")

    engine = create_engine(url)
    with engine.begin() as connection:
        provider_id = connection.execute(
            text(
                "INSERT INTO data_provider (name, product, full_name) "
                "VALUES ('EGIF', 'Estadistica General de Incendios Forestales', 'MITECO') "
                "RETURNING id"
            )
        ).scalar()
        wildfire_id = connection.execute(
            text(
                "INSERT INTO wildfire (type, data_provider_id, start_date_time, time_zone) "
                "VALUES ('egif_wildfire', :provider_id, '2005-08-14T13:00:00Z', 'Europe/Madrid') "
                "RETURNING id"
            ),
            {"provider_id": provider_id},
        ).scalar()
        connection.execute(
            text(
                "INSERT INTO egif_wildfire (id, report_number, campaign, province_ine_code, "
                "ignition_id) VALUES (:id, '2005330001', 2005, '33', NULL)"
            ),
            {"id": wildfire_id},
        )

    with engine.connect() as connection:
        row = connection.execute(
            text(
                "SELECT id, report_number, ignition_id, utm_zone, datum, datum_code, "
                "geometry, has_full_report FROM v_egif_wildfire"
            )
        ).one()
    engine.dispose()

    assert row.id == wildfire_id
    assert row.report_number == "2005330001"
    assert row.ignition_id is None
    assert row.utm_zone is None
    # No datum either: the XML publishes none before the 2014-2016 campaigns.
    assert (row.datum, row.datum_code) == (None, None)
    assert row.geometry is None
    # Excel-only provenance: no report row, so no XML has been read for this fire.
    assert row.has_full_report is False


def test_the_wod_views_flatten_a_record_with_its_terrain_and_weather(alembic_config):
    """One WOD record, inserted across its six tables, comes back whole.

    The ignition view is the one a fire-environment analysis loads, so the terrain and
    weather have to arrive on the point's row; the wildfire view has to keep a point
    record although it has no perimeter to draw.
    """
    config, url = alembic_config
    upgrade(config, "head")

    engine = create_engine(url)
    with engine.begin() as connection:
        provider_id = connection.execute(text(
            "INSERT INTO data_provider (name, product, full_name) "
            "VALUES ('Bioeconomy Science Institute', 'Wildfire Occurrence Database (WOD)', "
            "'Bioeconomy Science Institute') RETURNING id")).scalar()
        ignition_id = connection.execute(text(
            "INSERT INTO ignition (type, data_provider_id, geometry, date_time, time_zone) "
            "VALUES ('wod_ignition', :provider_id, "
            "ST_GeomFromText('POINT(174.61 -36.83)', 4326), '1998-07-30T11:35:00Z', "
            "'Pacific/Auckland') RETURNING id"), {"provider_id": provider_id}).scalar()
        connection.execute(text(
            "INSERT INTO wod_ignition (id, wod_id, year, source, geometry_nztm) "
            "VALUES (:id, 'WOD1', 1998, 'FENZ', "
            "ST_GeomFromText('POINT(1743575 5922720)', 2193))"), {"id": ignition_id})
        wildfire_id = connection.execute(text(
            "INSERT INTO wildfire (type, data_provider_id, start_date_time, time_zone) "
            "VALUES ('wod_wildfire', :provider_id, '1998-07-30T11:35:00Z', "
            "'Pacific/Auckland') RETURNING id"), {"provider_id": provider_id}).scalar()
        connection.execute(text(
            "INSERT INTO wod_wildfire (id, wod_id, source, year, report_date, report_time, "
            "season, financial_year, area_ha, fire_cause, ignition_id) "
            "VALUES (:id, 'WOD1', 'FENZ', 1998, '1998-07-30', '23:35', 'Winter', 1998, "
            "0, 'human', :ignition_id)"), {"id": wildfire_id, "ignition_id": ignition_id})
        connection.execute(text(
            "INSERT INTO wod_terrain (id, elev, land_cvr) "
            "VALUES (:id, 80.95, 'Built-up Area (settlement)')"), {"id": wildfire_id})
        connection.execute(text(
            "INSERT INTO wod_weather (id, temp_noon, fdc_noon, enso) "
            "VALUES (:id, 16.0, 1, 'La Nina')"), {"id": wildfire_id})

    with engine.connect() as connection:
        point = connection.execute(text(
            "SELECT id, wildfire_id, wod_id, fire_cause, date_time_local, elev, land_cvr, "
            "temp_noon, fdc_noon, enso, has_perimeter FROM v_wod_ignition_2193")).one()
        fire = connection.execute(text(
            "SELECT id, wod_id, start_date_time_local, has_perimeter, perimeter "
            "FROM v_wod_wildfire")).one()
    engine.dispose()

    assert (point.id, point.wildfire_id, point.wod_id) == (ignition_id, wildfire_id, "WOD1")
    assert point.fire_cause == "human"
    assert point.date_time_local == datetime.datetime(1998, 7, 30, 23, 35)
    assert (point.elev, point.land_cvr) == (80.95, "Built-up Area (settlement)")
    assert (point.temp_noon, point.fdc_noon, point.enso) == (16.0, 1, "La Nina")
    assert point.has_perimeter is False
    assert (fire.id, fire.wod_id) == (wildfire_id, "WOD1")
    assert fire.start_date_time_local == datetime.datetime(1998, 7, 30, 23, 35)
    assert fire.has_perimeter is False and fire.perimeter is None


def test_the_meteocat_lightning_views_flatten_a_stroke(alembic_config):
    """One stroke, inserted across its two tables, comes back whole in all three views.

    The 25831 view computes its point, so it is the one that can be wrong: the stroke
    has to arrive on the UTM 31N grid, not with its degrees relabelled.
    """
    config, url = alembic_config
    upgrade(config, "head")

    engine = create_engine(url)
    with engine.begin() as connection:
        provider_id = connection.execute(text(
            "INSERT INTO data_provider (name, product, full_name) "
            "VALUES ('MeteoCat', 'XDDE', 'Servei Meteorològic de Catalunya') RETURNING id")).scalar()
        stroke_id = connection.execute(text(
            "INSERT INTO lightning (type, data_provider_id, date_time, geometry, peak_current, "
            "cloud_to_ground) VALUES ('meteocat_lightning', :provider_id, "
            "'2014-05-26T08:29:25.737483Z', ST_GeomFromText('POINT(2.1812854 41.3828)', 4326), "
            "-22.903, true) RETURNING id"), {"provider_id": provider_id}).scalar()
        connection.execute(text(
            "INSERT INTO meteocat_lightning (id, network_version, flash_id, multiplicity, "
            "stroke_index, chi_squared, ellipse_major_axis, ellipse_minor_axis, "
            "number_of_sensors, municipality_code, geometry_etrs89) "
            "VALUES (:id, 2, 9926356, 2, 1, 4, 1800, 500, 2, '082589', "
            "ST_GeomFromText('POINT(2.1812854 41.3828)', 4258))"), {"id": stroke_id})

    with engine.connect() as connection:
        rows = {
            view: connection.execute(text(
                f"SELECT id, flash_id, multiplicity, stroke_index, peak_current, "
                f"network_version, municipality_code, data_provider_name, admin_boundary_name, "
                f"date_time, ST_SRID(geometry) AS srid, ST_X(geometry) AS x, "
                f"ST_Y(geometry) AS y FROM {view}")).one()
            for view in ("v_meteocat_lightning_4326", "v_meteocat_lightning_4258",
                         "v_meteocat_lightning_25831")
        }
    engine.dispose()

    for row in rows.values():
        assert (row.id, row.flash_id, row.multiplicity, row.stroke_index) == (stroke_id, 9926356, 2, 1)
        assert (row.peak_current, row.network_version) == (-22.903, 2)
        assert row.municipality_code == "082589"
        assert row.data_provider_name == "MeteoCat"
        # LEFT JOIN: a stroke at sea has no boundary and must not vanish.
        assert row.admin_boundary_name is None
        assert row.date_time == datetime.datetime(2014, 5, 26, 8, 29, 25, 737483,
                                                  tzinfo=datetime.timezone.utc)
    assert [rows[v].srid for v in sorted(rows)] == [25831, 4258, 4326]
    assert (rows["v_meteocat_lightning_4258"].x, rows["v_meteocat_lightning_4258"].y) == \
        (2.1812854, 41.3828)
    # Barcelona on UTM 31N: about 431 km east, 4,581 km north.
    projected = rows["v_meteocat_lightning_25831"]
    assert 430_000 < projected.x < 432_000
    assert 4_580_000 < projected.y < 4_583_000


def test_the_meteocat_25831_view_uses_its_expression_index(alembic_config):
    """A bounding-box filter on the computed geometry is answered from the index.

    The view reprojects six million points; without the index every QGIS pan is a
    sequential scan of all of them. The index only helps if the view's expression and
    the index's are the same, and nothing else would notice them drifting apart.
    """
    config, url = alembic_config
    upgrade(config, "head")

    engine = create_engine(url)
    with engine.connect() as connection:
        connection.execute(text("SET enable_seqscan = off"))
        plan = "\n".join(connection.execute(text(
            "EXPLAIN SELECT id FROM v_meteocat_lightning_25831 WHERE geometry && "
            "ST_MakeEnvelope(400000, 4550000, 450000, 4600000, 25831)")).scalars())
    engine.dispose()

    assert "idx_meteocat_lightning_geometry_25831" in plan


def test_the_fmi_lightning_views_flatten_a_stroke(alembic_config):
    """One stroke, inserted across its two tables, comes back whole in all three views.

    The 3067 view computes its point, so it is the one that can be wrong: the stroke
    has to arrive on the TM35FIN grid, not with its degrees relabelled.
    """
    config, url = alembic_config
    upgrade(config, "head")

    engine = create_engine(url)
    with engine.begin() as connection:
        provider_id = connection.execute(text(
            "INSERT INTO data_provider (name, product, full_name) "
            "VALUES ('FMI', 'Lightning strikes', "
            "'Ilmatieteen laitos (Finnish Meteorological Institute)') RETURNING id")).scalar()
        stroke_id = connection.execute(text(
            "INSERT INTO lightning (type, data_provider_id, date_time, geometry, peak_current, "
            "cloud_to_ground) VALUES ('fmi_lightning', :provider_id, '2023-07-01T12:00:00Z', "
            "ST_GeomFromText('POINT(24.9384 60.1699)', 4326), -83, true) RETURNING id"),
            {"provider_id": provider_id}).scalar()
        connection.execute(text(
            "INSERT INTO fmi_lightning (id, flash_id, multiplicity, stroke_index, "
            "published_multiplicity, number_of_sensors, degrees_of_freedom, chi_squared, "
            "ellipse_major_axis, ellipse_minor_axis, ellipse_angle, rise_time, "
            "peak_to_zero_time, stroke_status, angle_indicator, signal_indicator, "
            "timing_indicator, geometry_etrs89) "
            "VALUES (:id, 30645787, 4, 1, 4, 10, 7, 0.4, 700, 100, 109.9, 8.9, 30.4, 17, "
            "1, 0, 1, ST_GeomFromText('POINT(24.9384 60.1699)', 4258))"), {"id": stroke_id})

    with engine.connect() as connection:
        rows = {
            view: connection.execute(text(
                f"SELECT id, flash_id, multiplicity, stroke_index, published_multiplicity, "
                f"peak_current, number_of_sensors, ellipse_major_axis, stroke_status, "
                f"angle_indicator, signal_indicator, timing_indicator, data_provider_name, "
                f"admin_boundary_name, date_time, ST_SRID(geometry) AS srid, "
                f"ST_X(geometry) AS x, ST_Y(geometry) AS y FROM {view}")).one()
            for view in ("v_fmi_lightning_4326", "v_fmi_lightning_4258", "v_fmi_lightning_3067")
        }
    engine.dispose()

    for row in rows.values():
        assert (row.id, row.flash_id, row.multiplicity, row.stroke_index) == (stroke_id, 30645787, 4, 1)
        assert (row.published_multiplicity, row.peak_current, row.number_of_sensors) == (4, -83, 10)
        assert (row.ellipse_major_axis, row.stroke_status) == (700, 17)
        assert (row.angle_indicator, row.signal_indicator, row.timing_indicator) == (1, 0, 1)
        assert row.data_provider_name == "FMI"
        # LEFT JOIN: a stroke at sea has no boundary and must not vanish.
        assert row.admin_boundary_name is None
        assert row.date_time == datetime.datetime(2023, 7, 1, 12, 0, tzinfo=datetime.timezone.utc)
    assert [rows[v].srid for v in sorted(rows)] == [3067, 4258, 4326]
    assert (rows["v_fmi_lightning_4258"].x, rows["v_fmi_lightning_4258"].y) == (24.9384, 60.1699)
    # Helsinki on TM35FIN: about 386 km east, 6,672 km north.
    projected = rows["v_fmi_lightning_3067"]
    assert 385_000 < projected.x < 387_000
    assert 6_671_000 < projected.y < 6_673_000


def test_the_fmi_3067_view_uses_its_expression_index(alembic_config):
    """A bounding-box filter on the computed geometry is answered from the index."""
    config, url = alembic_config
    upgrade(config, "head")

    engine = create_engine(url)
    with engine.connect() as connection:
        connection.execute(text("SET enable_seqscan = off"))
        plan = "\n".join(connection.execute(text(
            "EXPLAIN SELECT id FROM v_fmi_lightning_3067 WHERE geometry && "
            "ST_MakeEnvelope(350000, 6650000, 400000, 6700000, 3067)")).scalars())
    engine.dispose()

    assert "idx_fmi_lightning_geometry_3067" in plan


def test_the_fmi_lightning_checks_are_migrated(alembic_config):
    """``compare_metadata`` ignores CHECK constraints, so their names are compared here."""
    from src.providers.finland_fmi.lightning import FmiLightning

    config, url = alembic_config
    upgrade(config, "head")

    expected = {constraint.name for constraint in FmiLightning.__table__.constraints
                if constraint.__class__.__name__ == "CheckConstraint"}
    engine = create_engine(url)
    with engine.connect() as connection:
        migrated = set(connection.execute(text(
            "SELECT conname FROM pg_constraint WHERE contype = 'c' "
            "AND conrelid = 'fmi_lightning'::regclass")).scalars())
    engine.dispose()

    assert migrated == expected
    assert len(expected) == 11


def test_the_alaska_uswfs_lightning_views_flatten_a_stroke(alembic_config):
    """One stroke, inserted across its two tables, comes back whole in both views.

    The 3338 view computes its point, so it is the one that can be wrong: the stroke
    has to arrive on Alaska Albers, not with its degrees relabelled.
    """
    config, url = alembic_config
    upgrade(config, "head")

    engine = create_engine(url)
    with engine.begin() as connection:
        provider_id = connection.execute(text(
            "INSERT INTO data_provider (name, product, full_name) "
            "VALUES ('USWFS', 'ALDN', 'U.S. Wildland Fire Service, Alaska Geographic Area') "
            "RETURNING id")).scalar()
        stroke_id = connection.execute(text(
            "INSERT INTO lightning (type, data_provider_id, date_time, geometry, peak_current, "
            "cloud_to_ground) VALUES ('alaska_uswfs_lightning', :provider_id, "
            "'2025-07-01T22:42:58.009Z', ST_GeomFromText('POINT(-141.6709543 65.3145394)', 4326), "
            "-17.1, true) RETURNING id"), {"provider_id": provider_id}).scalar()
        connection.execute(text(
            "INSERT INTO alaska_uswfs_lightning (id, flash_id, multiplicity, stroke_index, "
            "network_code, sequence_number, gdop, ellipse_semi_major_axis, "
            "ellipse_semi_minor_axis, ellipse_angle) "
            "VALUES (:id, :id, 3, 1, 0, 53586, 3, 3000, 1000, 72)"), {"id": stroke_id})

    with engine.connect() as connection:
        rows = {
            view: connection.execute(text(
                f"SELECT id, flash_id, multiplicity, stroke_index, peak_current, "
                f"network_code, sequence_number, gdop, ellipse_semi_major_axis, "
                f"ellipse_semi_minor_axis, ellipse_angle, data_provider_name, "
                f"data_provider_product, admin_boundary_name, date_time, "
                f"ST_SRID(geometry) AS srid, ST_X(geometry) AS x, ST_Y(geometry) AS y "
                f"FROM {view}")).one()
            for view in ("v_alaska_uswfs_lightning_4326", "v_alaska_uswfs_lightning_3338")
        }
    engine.dispose()

    for row in rows.values():
        assert (row.id, row.flash_id, row.multiplicity, row.stroke_index) == (stroke_id, stroke_id, 3, 1)
        assert (row.peak_current, row.network_code, row.sequence_number, row.gdop) == (-17.1, 0, 53586, 3)
        assert (row.ellipse_semi_major_axis, row.ellipse_semi_minor_axis, row.ellipse_angle) == \
            (3000, 1000, 72)
        assert (row.data_provider_name, row.data_provider_product) == ("USWFS", "ALDN")
        # LEFT JOIN: a stroke at sea has no boundary and must not vanish.
        assert row.admin_boundary_name is None
        assert row.date_time == datetime.datetime(2025, 7, 1, 22, 42, 58, 9000,
                                                  tzinfo=datetime.timezone.utc)
    assert [rows[v].srid for v in sorted(rows)] == [3338, 4326]
    assert (rows["v_alaska_uswfs_lightning_4326"].x, rows["v_alaska_uswfs_lightning_4326"].y) == \
        (-141.6709543, 65.3145394)
    # Near the Alaska-Yukon border on Alaska Albers: about 572 km east, 1,759 km north.
    projected = rows["v_alaska_uswfs_lightning_3338"]
    assert 571_000 < projected.x < 573_000
    assert 1_758_000 < projected.y < 1_761_000


def test_the_alaska_uswfs_3338_view_uses_its_partial_index(alembic_config):
    """A bounding-box filter on the computed geometry is answered from the index on
    ``lightning`` — which the planner only takes because the view filters on the type
    the index is restricted to."""
    config, url = alembic_config
    upgrade(config, "head")

    engine = create_engine(url)
    with engine.connect() as connection:
        definition = connection.execute(text(
            "SELECT indexdef FROM pg_indexes "
            "WHERE indexname = 'idx_lightning_alaska_uswfs_geometry_3338'")).scalar()
        connection.execute(text("SET enable_seqscan = off"))
        plan = "\n".join(connection.execute(text(
            "EXPLAIN SELECT id FROM v_alaska_uswfs_lightning_3338 WHERE geometry && "
            "ST_MakeEnvelope(250000, 1600000, 350000, 1700000, 3338)")).scalars())
    engine.dispose()

    assert " ON public.lightning USING gist " in definition
    assert definition.endswith("WHERE ((type)::text = 'alaska_uswfs_lightning'::text)")
    assert "idx_lightning_alaska_uswfs_geometry_3338" in plan


def test_the_alaska_uswfs_lightning_checks_are_migrated(alembic_config):
    """``compare_metadata`` ignores CHECK constraints, so their names are compared here."""
    from src.providers.alaska_uswfs.lightning import AlaskaUswfsLightning

    config, url = alembic_config
    upgrade(config, "head")

    expected = {constraint.name for constraint in AlaskaUswfsLightning.__table__.constraints
                if constraint.__class__.__name__ == "CheckConstraint"}
    engine = create_engine(url)
    with engine.connect() as connection:
        migrated = set(connection.execute(text(
            "SELECT conname FROM pg_constraint WHERE contype = 'c' "
            "AND conrelid = 'alaska_uswfs_lightning'::regclass")).scalars())
    engine.dispose()

    assert migrated == expected
    assert len(expected) == 9


@pytest.mark.parametrize("table", ["wod_terrain", "wod_weather"])
def test_the_wod_side_tables_go_with_their_fire(alembic_config, table):
    """The WOD import replaces a year with SQL deletes of ``wod_wildfire``.

    Stated against the migrated schema because the cascade is what the import relies
    on and ``compare_metadata`` is not a reliable judge of ``ON DELETE``.
    """
    config, url = alembic_config
    upgrade(config, "head")

    engine = create_engine(url)
    with engine.connect() as connection:
        actions = connection.execute(text(
            "SELECT confdeltype FROM pg_constraint "
            "WHERE contype = 'f' AND conrelid = CAST(:table AS regclass) "
            "AND confrelid = CAST('wod_wildfire' AS regclass)"), {"table": table}).scalars().all()
    engine.dispose()

    assert actions == ["c"]


def test_migrations_downgrade_to_base(alembic_config):
    """Every revision can be undone, leaving no GisFIRE table or view behind."""
    config, url = alembic_config
    upgrade(config, "head")
    downgrade(config, "base")

    engine = create_engine(url)
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    views = set(inspector.get_view_names())
    engine.dispose()

    assert "data_provider" not in tables
    assert "wildfire" not in tables
    assert "gwis_wildfire" not in tables
    assert views & set(VIEWS) == set()


def test_the_match_method_constraint_accepts_every_method(alembic_config):
    """The migrations' CHECK list and the model's ``MATCH_METHODS`` agree.

    ``compare_metadata`` does not compare check constraints, so the drift test above
    passes happily while a method added to the model is refused by the database the
    migrations built — which is a failure that only shows up in a real run, at the
    moment the new rule first fires. This closes that gap by inserting one fire per
    method and letting the constraint judge.
    """
    from src.providers.catalonia_darpa.wildfire import MATCH_METHOD_CONFIDENCE
    from src.providers.catalonia_darpa.wildfire import MATCH_METHODS

    config, url = alembic_config
    upgrade(config, "head")

    engine = create_engine(url)
    with engine.begin() as connection:
        provider_id = connection.execute(text(
            "INSERT INTO data_provider (name, product, full_name) "
            "VALUES ('DARPA', 'Perimetres', 'Departament') RETURNING id")).scalar()
        egif_provider = connection.execute(text(
            "INSERT INTO data_provider (name, product, full_name) "
            "VALUES ('EGIF', 'EGIF', 'MITECO') RETURNING id")).scalar()
        egif_parent = connection.execute(text(
            "INSERT INTO wildfire (type, data_provider_id, start_date_time, time_zone) "
            "VALUES ('egif_wildfire', :p, '1994-08-11T10:00:00Z', 'Europe/Madrid') "
            "RETURNING id"), {"p": egif_provider}).scalar()
        connection.execute(text(
            "INSERT INTO egif_wildfire (id, report_number, campaign, province_ine_code) "
            "VALUES (:id, '1994080496', 1994, '08')"), {"id": egif_parent})

        for index, method in enumerate(MATCH_METHODS):
            parent = connection.execute(text(
                "INSERT INTO wildfire (type, data_provider_id, start_date_time, time_zone) "
                "VALUES ('darpa_wildfire', :p, '1994-08-11T00:00:00Z', 'Europe/Madrid') "
                "RETURNING id"), {"p": provider_id}).scalar()
            connection.execute(text(
                "INSERT INTO darpa_wildfire (id, source_layer, code, fire_date, year, "
                "municipality_name, part_count, egif_wildfire_id, match_method, "
                "match_confidence, matched_at) "
                "VALUES (:id, 'incendis1994', :code, '1994-08-11', 1994, 'Subirats', 1, "
                ":egif, :method, :confidence, now())"),
                {"id": parent, "code": f"89449{index}", "egif": egif_parent,
                 "method": method, "confidence": MATCH_METHOD_CONFIDENCE[method]})

    with engine.connect() as connection:
        stored = set(connection.scalars(text(
            "SELECT match_method FROM darpa_wildfire")))
    engine.dispose()

    assert stored == set(MATCH_METHODS)


def test_the_rediam_match_method_constraint_accepts_every_method(alembic_config):
    """The migrations' CHECK list and the model's ``MATCH_METHODS`` agree.

    The Andalusian half of the same gap the test above closes for Catalonia:
    ``compare_metadata`` does not compare check constraints, so a method added to the
    model would pass the drift test and be refused by the database at the moment the
    new rule first fires.

    The list here is six values and not Catalonia's eight, and that is the point of
    the last assertion: ``date`` and ``date_name`` are the branches the Catalan
    cascade takes when a code carries no province, every Andalusian code carries one,
    and a database that accepted them would be accepting a binding this cascade must
    never write.
    """
    from src.providers.andalusia_rediam.wildfire import MATCH_METHOD_CONFIDENCE
    from src.providers.andalusia_rediam.wildfire import MATCH_METHODS

    config, url = alembic_config
    upgrade(config, "head")

    engine = create_engine(url)
    with engine.begin() as connection:
        provider_id = connection.execute(text(
            "INSERT INTO data_provider (name, product, full_name) "
            "VALUES ('REDIAM', 'Perimetros', 'Red de Informacion Ambiental') "
            "RETURNING id")).scalar()
        egif_provider = connection.execute(text(
            "INSERT INTO data_provider (name, product, full_name) "
            "VALUES ('EGIF', 'EGIF', 'MITECO') RETURNING id")).scalar()
        egif_parent = connection.execute(text(
            "INSERT INTO wildfire (type, data_provider_id, start_date_time, time_zone) "
            "VALUES ('egif_wildfire', :p, '2022-08-01T10:00:00Z', 'Europe/Madrid') "
            "RETURNING id"), {"p": egif_provider}).scalar()
        connection.execute(text(
            "INSERT INTO egif_wildfire (id, report_number, campaign, province_ine_code) "
            "VALUES (:id, '2022040091', 2022, '04')"), {"id": egif_parent})

        for index, method in enumerate(MATCH_METHODS):
            parent = connection.execute(text(
                "INSERT INTO wildfire (type, data_provider_id, start_date_time, time_zone) "
                "VALUES ('rediam_wildfire', :p, '2022-08-01T00:00:00Z', 'Europe/Madrid') "
                "RETURNING id"), {"p": provider_id}).scalar()
            connection.execute(text(
                "INSERT INTO rediam_wildfire (id, source_layer, code, fire_date, year, "
                "municipality_name, province_name, part_count, egif_wildfire_id, "
                "match_method, match_confidence, matched_at) "
                "VALUES (:id, 'PERIMETROS_COR_2008_2025', :code, '2022-08-01', 2022, "
                "'DALIAS', 'Almeria', 1, :egif, :method, :confidence, now())"),
                {"id": parent, "code": f"202204009{index}", "egif": egif_parent,
                 "method": method, "confidence": MATCH_METHOD_CONFIDENCE[method]})

    with engine.connect() as connection:
        stored = set(connection.scalars(text(
            "SELECT match_method FROM rediam_wildfire")))
    engine.dispose()

    assert stored == set(MATCH_METHODS)
    # The two Catalan-only rules are refused, not merely unused.
    assert {"date", "date_name"} & stored == set()


def _a_conaf_report(connection, provider_id, *, number, region_code="08"):
    """Insert one CONAF report and its ignition, returning the report's id.

    Four rows for one fire — ``ignition``, ``conaf_ignition``, ``wildfire``,
    ``conaf_wildfire`` — because both halves of the pair use joined table
    inheritance. The point is on the mainland grid, which is what
    ``ck_conaf_ignition_one_grid`` wants exactly one of.
    """
    ignition_parent = connection.execute(text(
        "INSERT INTO ignition (type, data_provider_id, geometry, date_time, time_zone) "
        "VALUES ('conaf_ignition', :p, ST_SetSRID(ST_MakePoint(-72.5, -36.5), 4326), "
        "'2019-01-15T18:30:00Z', 'America/Santiago') RETURNING id"),
        {"p": provider_id}).scalar()
    connection.execute(text(
        "INSERT INTO conaf_ignition (id, season_start_year, number, region_code, "
        "geometry_utm19s) VALUES (:id, 2018, :number, :region_code, "
        "ST_Transform(ST_SetSRID(ST_MakePoint(-72.5, -36.5), 4326), 32719))"),
        {"id": ignition_parent, "number": number, "region_code": region_code})
    parent = connection.execute(text(
        "INSERT INTO wildfire (type, data_provider_id, start_date_time, time_zone) "
        "VALUES ('conaf_wildfire', :p, '2019-01-15T18:30:00Z', 'America/Santiago') "
        "RETURNING id"), {"p": provider_id}).scalar()
    connection.execute(text(
        "INSERT INTO conaf_wildfire (id, ignition_id, season, season_start_year, "
        "number, name, region_code, date_time_precision, area_totals_agree) "
        "VALUES (:id, :ignition, '2018-2019', 2018, :number, 'EL BOLDO', "
        ":region_code, 'minute', true)"),
        {"id": parent, "ignition": ignition_parent, "number": number,
         "region_code": region_code})
    return parent


def test_the_conaf_match_method_constraint_accepts_every_method(alembic_config):
    """The migrations' CHECK list and the model's ``MATCH_METHODS`` agree.

    The Chilean half of the gap the two tests above close for Catalonia and
    Andalusia: ``compare_metadata`` does not compare check constraints, so a method
    added to the model would pass the drift test and be refused by the database the
    migrations built, at the moment the new rule first fires.

    The constraint arrives in its own revision, ``2c9f4e7b81a6``, rather than with
    the tables in ``268b915dce92`` — the vocabulary was the binder's and the binder
    did not exist yet — so this test is also what proves that second revision ran.
    """
    from src.providers.chile_conaf_magnitud import MATCH_METHOD_CONFIDENCE
    from src.providers.chile_conaf_magnitud import MATCH_METHODS

    config, url = alembic_config
    upgrade(config, "head")

    engine = create_engine(url)
    with engine.begin() as connection:
        report_provider = connection.execute(text(
            "INSERT INTO data_provider (name, product, full_name) "
            "VALUES ('CONAF', 'Incendios forestales por temporada', "
            "'Corporacion Nacional Forestal') RETURNING id")).scalar()
        perimeter_provider = connection.execute(text(
            "INSERT INTO data_provider (name, product, full_name) "
            "VALUES ('CONAF', 'Incendios forestales de magnitud', "
            "'Corporacion Nacional Forestal') RETURNING id")).scalar()

        for index, method in enumerate(MATCH_METHODS):
            # One report each, because the binder never binds two perimeters to one
            # report and a test that did would be pinning the wrong behaviour.
            report = _a_conaf_report(connection, report_provider, number=200 + index)
            parent = connection.execute(text(
                "INSERT INTO wildfire (type, data_provider_id, start_date_time, "
                "time_zone, perimeter) VALUES ('conaf_magnitud_wildfire', :p, "
                "'2019-01-15T18:30:00Z', 'America/Santiago', "
                "ST_Multi(ST_Buffer(ST_SetSRID(ST_MakePoint(-72.5, -36.5), 4326), 0.01))) "
                "RETURNING id"), {"p": perimeter_provider}).scalar()
            connection.execute(text(
                "INSERT INTO conaf_magnitud_wildfire (id, season, season_start_year, "
                "number, name, region_code, part_count, date_time_precision, "
                "perimeter_utm19s, conaf_wildfire_id, match_method, match_confidence, "
                "matched_at) VALUES (:id, '2018-2019', 2018, :number, 'EL BOLDO', '08', "
                "1, 'minute', ST_Multi(ST_Buffer(ST_Transform(ST_SetSRID("
                "ST_MakePoint(-72.5, -36.5), 4326), 32719), 500)), :report, :method, "
                ":confidence, now())"),
                {"id": parent, "number": 200 + index, "report": report,
                 "method": method, "confidence": MATCH_METHOD_CONFIDENCE[method]})

    with engine.connect() as connection:
        stored = set(connection.scalars(text(
            "SELECT match_method FROM conaf_magnitud_wildfire")))
    engine.dispose()

    assert stored == set(MATCH_METHODS)
    # The Iberian binders' rules are refused, not merely unused: Chile matches on a
    # published running number and a name, never on a report code or a bare date.
    assert {"date", "date_name", "code", "code_year"} & stored == set()


def test_a_conaf_geometry_belongs_to_exactly_one_grid(alembic_config):
    """``conaf_ignition`` refuses a point on both grids, and a point on neither.

    Chile is the only provider in the schema publishing on two projected CRSs — the
    mainland on EPSG:32719 and Easter Island on EPSG:32712 — so it is the only one
    whose grid column is a pair. ``ck_conaf_ignition_one_grid`` is what keeps that
    pair from becoming a row that is on both grids at once, which would be two
    different claims about where the fire was, or on neither, which would be a point
    row with no published point in it.

    Written against the migrated schema rather than against ``create_all`` because
    the ``CHECK`` uses ``num_nonnulls``, and a constraint that renders differently
    through Alembic than through the ORM would pass a model test and fail here.
    """
    config, url = alembic_config
    upgrade(config, "head")

    engine = create_engine(url)
    with engine.begin() as connection:
        provider_id = connection.execute(text(
            "INSERT INTO data_provider (name, product, full_name) "
            "VALUES ('CONAF', 'Incendios forestales por temporada', "
            "'Corporacion Nacional Forestal') RETURNING id")).scalar()

        def an_ignition(utm19s: str | None, utm12s: str | None):
            parent = connection.execute(text(
                "INSERT INTO ignition (type, data_provider_id, geometry, date_time, "
                "time_zone) VALUES ('conaf_ignition', :p, "
                "ST_SetSRID(ST_MakePoint(-72.5, -36.5), 4326), "
                "'2019-01-15T18:30:00Z', 'America/Santiago') RETURNING id"),
                {"p": provider_id}).scalar()
            connection.execute(text(
                "INSERT INTO conaf_ignition (id, season_start_year, geometry_utm19s, "
                "geometry_utm12s) VALUES (:id, 2018, "
                "ST_GeomFromEWKT(CAST(:utm19s AS text)), "
                "ST_GeomFromEWKT(CAST(:utm12s AS text)))"),
                {"id": parent, "utm19s": utm19s, "utm12s": utm12s})

        mainland = "SRID=32719;POINT(722000 5957000)"
        rapa_nui = "SRID=32712;POINT(660000 6998000)"

        # One grid: accepted, once for each.
        an_ignition(mainland, None)
        an_ignition(None, rapa_nui)

    for utm19s, utm12s in ((mainland, rapa_nui), (None, None)):
        with pytest.raises(IntegrityError):
            with engine.begin() as connection:
                provider_id = connection.execute(text(
                    "SELECT id FROM data_provider WHERE name = 'CONAF' LIMIT 1")).scalar()
                parent = connection.execute(text(
                    "INSERT INTO ignition (type, data_provider_id, geometry, date_time, "
                    "time_zone) VALUES ('conaf_ignition', :p, "
                    "ST_SetSRID(ST_MakePoint(-72.5, -36.5), 4326), "
                    "'2019-01-15T18:30:00Z', 'America/Santiago') RETURNING id"),
                    {"p": provider_id}).scalar()
                connection.execute(text(
                    "INSERT INTO conaf_ignition (id, season_start_year, geometry_utm19s, "
                    "geometry_utm12s) VALUES (:id, 2018, "
                    "ST_GeomFromEWKT(CAST(:utm19s AS text)), "
                    "ST_GeomFromEWKT(CAST(:utm12s AS text)))"),
                    {"id": parent, "utm19s": utm19s, "utm12s": utm12s})

    with engine.connect() as connection:
        assert connection.execute(text(
            "SELECT count(*) FROM conaf_ignition")).scalar() == 2
    engine.dispose()


# --------------------------------------------------------------------------
# Thunderstorms
# --------------------------------------------------------------------------

#: Three windows of one storm, 2 min apart (W = 10 min, S = 2 min): north by
#: 0.01°, then east by 0.01°.
_CENTRES = [(2.0, 41.0), (2.0, 41.01), (2.01, 41.01)]
_STORM_START = datetime.datetime(2015, 7, 1, 14, 0, tzinfo=datetime.timezone.utc)
#: An L: area 3 square units, convex hull area 3.5.
_L_HULL = ("POLYGON((1.6 41.3, 1.8 41.3, 1.8 41.4, 1.7 41.4, 1.7 41.5, 1.6 41.5, 1.6 41.3))")


def _completed(status: str) -> datetime.datetime | None:
    """A run has a completion instant exactly when it is complete."""
    return _STORM_START + datetime.timedelta(days=200) if status == "complete" else None


#: The storm's Cellsearch flashes: the running centre after each one and the
#: minute of its representative stroke. Three flashes over 30 minutes.
_FLASH_CENTRES = [(1.65, 41.31), (1.70, 41.33), (1.75, 41.35)]
_FLASH_MINUTES = (0, 10, 30)
#: The storm's flash count and area (km²): 100 · 3 / 50 = 6 flashes per 100 km².
_FLASHES, _AREA = 3, 50.0


def _a_thunderstorm_run(connection, *, centres=_CENTRES, experiment_status="complete",
                        tracking_status="complete", algorithm="DBSCAN", flashes=True,
                        flash_minutes=_FLASH_MINUTES):
    """An experiment with one storm and one tracking of it; returns their ids.

    With ``flashes`` the storm also has a flash count, an area, four linked
    strokes and three Cellsearch flashes (``_FLASH_CENTRES`` at
    ``flash_minutes``) represented by the first three; without, those columns
    are NULL and there are no strokes.
    """
    provider_id = connection.execute(text(
        "INSERT INTO data_provider (name, product, full_name) VALUES ('MeteoCat', 'XDDE', 'SMC') "
        "ON CONFLICT (name, product) DO UPDATE SET name = EXCLUDED.name RETURNING id")).scalar()
    experiment_id = connection.execute(text(
        "INSERT INTO thunderstorm_experiment (data_provider_id, algorithm, parameters, "
        "lightning_filter, hull_parameters, date_time_start, date_time_end, software_version, "
        "status, completed_at) VALUES (:provider_id, :algorithm, '{\"eps_m\": 10000}', '{}', "
        "'{\"ratio\": 0.3}', '2015-01-01Z', '2016-01-01Z', 'test', :status, :completed) "
        "RETURNING id"),
        {"provider_id": provider_id, "algorithm": algorithm, "status": experiment_status,
         "completed": _completed(experiment_status)}).scalar()
    storm_id = connection.execute(text(
        "INSERT INTO thunderstorm (experiment_id, label, date_time_start, date_time_end, "
        "number_of_lightnings, number_of_flashes, area, concave_hull) VALUES (:experiment_id, 0, "
        "'2015-07-01T14:00Z', '2015-07-01T14:42Z', 120, :flashes, :area, "
        "ST_GeomFromText(:hull, 4326)) RETURNING id"),
        {"experiment_id": experiment_id, "hull": _L_HULL,
         "flashes": _FLASHES if flashes else None, "area": _AREA if flashes else None}).scalar()
    if flashes:
        for index, minute in enumerate((*flash_minutes, 41)):
            stroke_id = connection.execute(text(
                "INSERT INTO lightning (type, data_provider_id, date_time, geometry, "
                "peak_current, cloud_to_ground) VALUES ('lightning', :provider_id, :date_time, "
                "ST_SetSRID(ST_MakePoint(1.7, 41.4), 4326), -20.0, true) RETURNING id"),
                {"provider_id": provider_id,
                 "date_time": _STORM_START + datetime.timedelta(minutes=minute)}).scalar()
            connection.execute(text(
                "INSERT INTO thunderstorm_lightning (thunderstorm_id, lightning_id, experiment_id) "
                "VALUES (:storm_id, :stroke_id, :experiment_id)"),
                {"storm_id": storm_id, "stroke_id": stroke_id, "experiment_id": experiment_id})
            if index < len(flash_minutes):
                x, y = _FLASH_CENTRES[index]
                connection.execute(text(
                    "INSERT INTO thunderstorm_cellsearch_flash (thunderstorm_id, sequence, "
                    "experiment_id, lightning_id, centre) VALUES (:storm_id, :sequence, "
                    ":experiment_id, :stroke_id, ST_SetSRID(ST_MakePoint(:x, :y), 4326))"),
                    {"storm_id": storm_id, "sequence": index + 1, "experiment_id": experiment_id,
                     "stroke_id": stroke_id, "x": x, "y": y})
    tracking_id = connection.execute(text(
        "INSERT INTO thunderstorm_tracking (experiment_id, window_length, window_step, "
        "hull_parameters, software_version, status, completed_at) VALUES (:experiment_id, "
        "'10 min', '2 min', '{}', 'test', :status, :completed) RETURNING id"),
        {"experiment_id": experiment_id, "status": tracking_status,
         "completed": _completed(tracking_status)}).scalar()
    windows = []
    for sequence, (x, y) in enumerate(centres, start=1):
        start = _STORM_START + datetime.timedelta(minutes=2 * (sequence - 1))
        windows.append(connection.execute(text(
            "INSERT INTO thunderstorm_evolution (tracking_id, thunderstorm_id, experiment_id, "
            "sequence, window_start, window_end, number_of_lightnings, centre, concave_hull) "
            "VALUES (:tracking_id, :storm_id, :experiment_id, :sequence, :start, :end, 10, "
            "ST_SetSRID(ST_MakePoint(:x, :y), 4326), ST_GeomFromText(:hull, 4326)) RETURNING id"),
            {"tracking_id": tracking_id, "storm_id": storm_id, "experiment_id": experiment_id,
             "sequence": sequence, "start": start, "end": start + datetime.timedelta(minutes=10),
             "x": x, "y": y, "hull": _L_HULL}).scalar())
    return experiment_id, storm_id, tracking_id, windows


def test_the_thunderstorm_view_summarises_a_storm(alembic_config):
    config, url = alembic_config
    upgrade(config, "head")

    engine = create_engine(url)
    with engine.begin() as connection:
        experiment_id, storm_id, _, _ = _a_thunderstorm_run(connection)
    with engine.connect() as connection:
        row = connection.execute(text(
            "SELECT id, experiment_id, algorithm, data_provider_name, label, duration_s, "
            "number_of_lightnings, lightnings_per_minute, ST_Area(geometry) AS area "
            "FROM v_thunderstorm")).one()
    engine.dispose()

    assert (row.id, row.experiment_id, row.label) == (storm_id, experiment_id, 0)
    assert (row.algorithm, row.data_provider_name) == ("DBSCAN", "MeteoCat")
    assert row.duration_s == 42 * 60
    assert row.number_of_lightnings == 120
    assert row.lightnings_per_minute == pytest.approx(120 / 42)
    assert row.area == pytest.approx(0.03)


def test_the_convex_hull_views_fill_in_the_concave_hull(alembic_config):
    """The L's convex hull closes its notch: 3.5 squares instead of 3, and no point lost."""
    config, url = alembic_config
    upgrade(config, "head")

    engine = create_engine(url)
    with engine.begin() as connection:
        _a_thunderstorm_run(connection)
    with engine.connect() as connection:
        ratios = {view: connection.execute(text(
            f"SELECT ST_Area(c.geometry) / ST_Area(h.geometry) FROM {view} c "
            f"JOIN {hull} h ON h.id = c.id")).scalar()
            for view, hull in (("v_thunderstorm_convex_hull", "v_thunderstorm"),
                               ("v_thunderstorm_evolution_convex_hull",
                                "v_thunderstorm_evolution_hull"))}
        contains = connection.execute(text(
            "SELECT ST_Contains(c.geometry, h.geometry) FROM v_thunderstorm_convex_hull c "
            "JOIN v_thunderstorm h ON h.id = c.id")).scalar()
    engine.dispose()

    assert ratios == {view: pytest.approx(3.5 / 3) for view in ratios}
    assert contains is True


def test_the_evolution_view_measures_each_move_on_the_spheroid(alembic_config):
    """Distances and bearings agree with an independent geodesic (pyproj, WGS 84)."""
    from pyproj import Geod

    config, url = alembic_config
    upgrade(config, "head")

    engine = create_engine(url)
    with engine.begin() as connection:
        _, _, _, windows = _a_thunderstorm_run(connection)
    with engine.connect() as connection:
        rows = connection.execute(text(
            "SELECT id, sequence, date_time, displacement_m, elapsed_s, speed_m_s, bearing_deg, "
            "u_m_s, v_m_s, ST_X(geometry) AS x, ST_Y(geometry) AS y "
            "FROM v_thunderstorm_evolution ORDER BY sequence")).all()
    engine.dispose()

    geod = Geod(ellps="WGS84")
    assert [row.id for row in rows] == windows
    # A window stands for its midpoint.
    assert [row.date_time for row in rows] == [
        _STORM_START + datetime.timedelta(minutes=minute) for minute in (5, 7, 9)]
    assert [(row.x, row.y) for row in rows] == _CENTRES
    first = rows[0]
    assert (first.displacement_m, first.elapsed_s, first.speed_m_s, first.bearing_deg,
            first.u_m_s, first.v_m_s) == (None,) * 6
    for row, (previous, current) in zip(rows[1:], zip(_CENTRES, _CENTRES[1:])):
        azimuth, _, distance = geod.inv(*previous, *current)
        assert row.elapsed_s == 120
        assert row.displacement_m == pytest.approx(distance, abs=0.01)
        assert row.bearing_deg == pytest.approx(azimuth % 360, abs=1e-3)
        assert row.speed_m_s == pytest.approx(distance / 120, abs=1e-4)
        assert row.u_m_s == pytest.approx(row.speed_m_s * math.sin(math.radians(azimuth)), abs=1e-4)
        assert row.v_m_s == pytest.approx(row.speed_m_s * math.cos(math.radians(azimuth)), abs=1e-4)
    # North, then east.
    assert rows[1].bearing_deg == pytest.approx(0, abs=1e-3)
    assert rows[2].bearing_deg == pytest.approx(90, abs=0.01)


def test_a_centre_that_does_not_move_has_zero_velocity(alembic_config):
    config, url = alembic_config
    upgrade(config, "head")

    engine = create_engine(url)
    with engine.begin() as connection:
        _a_thunderstorm_run(connection, centres=[(2.0, 41.0), (2.0, 41.0)])
    with engine.connect() as connection:
        row = connection.execute(text(
            "SELECT displacement_m, speed_m_s, u_m_s, v_m_s FROM v_thunderstorm_evolution "
            "WHERE sequence = 2")).one()
    engine.dispose()

    assert tuple(row) == (0, 0, 0, 0)


def test_the_vector_view_draws_each_move_from_the_previous_centre(alembic_config):
    config, url = alembic_config
    upgrade(config, "head")

    engine = create_engine(url)
    with engine.begin() as connection:
        _, _, _, windows = _a_thunderstorm_run(connection)
    with engine.connect() as connection:
        rows = connection.execute(text(
            "SELECT id, ST_AsText(geometry) AS line FROM v_thunderstorm_vector "
            "ORDER BY sequence")).all()
    engine.dispose()

    # The first window has no vector; each vector carries the id of its head.
    assert [row.id for row in rows] == windows[1:]
    assert [row.line for row in rows] == ["LINESTRING(2 41,2 41.01)",
                                          "LINESTRING(2 41.01,2.01 41.01)"]


def test_the_path_view_joins_the_centres_and_sums_the_motion(alembic_config):
    from pyproj import Geod

    config, url = alembic_config
    upgrade(config, "head")

    engine = create_engine(url)
    with engine.begin() as connection:
        _, storm_id, tracking_id, windows = _a_thunderstorm_run(connection)
    with engine.connect() as connection:
        path = connection.execute(text(
            "SELECT *, ST_AsText(geometry) AS line FROM v_thunderstorm_path")).one()
        speeds = connection.execute(text(
            "SELECT u_m_s, v_m_s FROM v_thunderstorm_evolution WHERE sequence > 1 "
            "ORDER BY sequence")).all()
    engine.dispose()

    geod = Geod(ellps="WGS84")
    legs = [geod.inv(*a, *b)[2] for a, b in zip(_CENTRES, _CENTRES[1:])]
    net = geod.inv(*_CENTRES[0], *_CENTRES[-1])[2]
    mean_u = sum(u for u, _ in speeds) / 2
    mean_v = sum(v for _, v in speeds) / 2

    assert (path.id, path.tracking_id, path.thunderstorm_id) == (windows[0], tracking_id, storm_id)
    assert path.number_of_windows == 3
    assert path.date_time_start == _STORM_START + datetime.timedelta(minutes=5)
    assert path.date_time_end == _STORM_START + datetime.timedelta(minutes=9)
    assert path.duration_s == 240
    assert path.distance_m == pytest.approx(sum(legs), abs=0.01)
    assert path.net_displacement_m == pytest.approx(net, abs=0.01)
    assert path.mean_speed_m_s == pytest.approx(sum(legs) / 240, abs=1e-4)
    assert (path.mean_u_m_s, path.mean_v_m_s) == (pytest.approx(mean_u), pytest.approx(mean_v))
    # North-east-ish: the mean velocity, not the mean of 0° and 90°'s neighbours.
    assert path.bearing_deg == pytest.approx(math.degrees(math.atan2(mean_u, mean_v)), abs=1e-6)
    assert path.line == "LINESTRING(2 41,2 41.01,2.01 41.01)"


def test_a_storm_seen_in_one_window_has_no_path(alembic_config):
    config, url = alembic_config
    upgrade(config, "head")

    engine = create_engine(url)
    with engine.begin() as connection:
        _a_thunderstorm_run(connection, centres=[(2.0, 41.0)])
    with engine.connect() as connection:
        counts = [connection.execute(text(f"SELECT count(*) FROM {view}")).scalar()
                  for view in ("v_thunderstorm_evolution", "v_thunderstorm_vector",
                               "v_thunderstorm_path")]
    engine.dispose()

    assert counts == [1, 0, 0]


@pytest.mark.parametrize(("experiment_status", "tracking_status", "storms", "windows"), [
    pytest.param("running", "complete", 0, 0, id="experiment-running"),
    pytest.param("failed", "complete", 0, 0, id="experiment-failed"),
    pytest.param("complete", "running", 1, 0, id="tracking-running"),
    pytest.param("complete", "failed", 1, 0, id="tracking-failed"),
])
def test_the_thunderstorm_views_show_complete_runs_only(alembic_config, experiment_status,
                                                        tracking_status, storms, windows):
    config, url = alembic_config
    upgrade(config, "head")

    engine = create_engine(url)
    with engine.begin() as connection:
        _a_thunderstorm_run(connection, experiment_status=experiment_status,
                            tracking_status=tracking_status)
    with engine.connect() as connection:
        counts = {view: connection.execute(text(f"SELECT count(*) FROM {view}")).scalar()
                  for view in VIEWS if view.startswith("v_thunderstorm")}
    engine.dispose()

    for view, number in counts.items():
        # The layer, whatever its CRS: v_thunderstorm_3067 is v_thunderstorm.
        layer = view.removesuffix("_25831").removesuffix("_3067").removesuffix("_3338")
        storm_level = layer in ("v_thunderstorm", "v_thunderstorm_convex_hull",
                                "v_thunderstorm_cellsearch_path")
        if layer == "v_thunderstorm_cellsearch_centre":
            # One row per flash; they hang off the experiment, not the tracking.
            assert number == _FLASHES * storms, view
        else:
            assert number == (storms if storm_level else windows), view


def test_the_thunderstorm_25831_views_are_on_the_utm_grid(alembic_config):
    """Reprojected, not relabelled: the Penedès is some 400 km east, 4,540 km north."""
    config, url = alembic_config
    upgrade(config, "head")

    engine = create_engine(url)
    with engine.begin() as connection:
        _a_thunderstorm_run(connection)
    with engine.connect() as connection:
        extents = {view: connection.execute(text(
            f"SELECT ST_XMin(ST_Extent(geometry)), ST_YMin(ST_Extent(geometry)) FROM {view}")).one()
            for view in VIEWS if view.startswith("v_thunderstorm") and view.endswith("_25831")}
    engine.dispose()

    assert len(extents) == 9
    for view, (x, y) in extents.items():
        assert 380_000 < x < 420_000, view
        assert 4_530_000 < y < 4_580_000, view


@pytest.mark.parametrize("srid", [
    pytest.param(3067, id="tm35fin"),
    pytest.param(3338, id="alaska-albers"),
])
def test_the_thunderstorm_projected_views_are_the_4326_ones_reprojected(alembic_config, srid):
    """Each 3067 (3338) view is its 4326 twin reprojected, row for row: same ids,
    and the extent of the twin's geometries transformed to EPSG:3067 (3338)."""
    config, url = alembic_config
    upgrade(config, "head")

    engine = create_engine(url)
    with engine.begin() as connection:
        _a_thunderstorm_run(connection)
    suffix = f"_{srid}"
    views = [view for view in VIEWS if view.startswith("v_thunderstorm") and view.endswith(suffix)]
    with engine.connect() as connection:
        for view in views:
            twin = view.removesuffix(suffix)
            ids, extent = connection.execute(text(
                f"SELECT array_agg(id ORDER BY id), ST_Extent(geometry)::text FROM {view}")).one()
            twin_ids, twin_extent = connection.execute(text(
                f"SELECT array_agg(id ORDER BY id), ST_Extent(ST_Transform(geometry, {srid}))::text "
                f"FROM {twin}")).one()
            assert ids == twin_ids and ids, view
            assert extent == twin_extent, view
    engine.dispose()

    assert len(views) == 9


def _revision_module(name: str):
    """A revision file of ``alembic/versions``, loaded as a module."""
    path, = (ROOT_DIR / "alembic" / "versions").glob(f"*-{name}_*.py")
    spec = importlib.util.spec_from_file_location(f"revision_{name}", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_thunderstorm_3338_views_are_the_3067_ones_with_another_srid():
    """Revision 92cfa94c65e5 keeps its own copy of the SQL: it must be revision
    5353369ebdc8's with 3338 for 3067, and nothing else."""
    tm35fin = _revision_module("5353369ebdc8").VIEWS
    alaska_albers = _revision_module("92cfa94c65e5").VIEWS

    assert len(tm35fin) == len(alaska_albers) == 9
    for twin, view in zip(tm35fin, alaska_albers):
        assert view.name == twin.name.replace("_3067", "_3338")
        assert "3067" not in view.sqltext and "3338" in view.sqltext, view.name
        assert view.sqltext == twin.sqltext.replace("3067", "3338"), view.name


def test_a_storm_across_the_antimeridian_is_whole_in_alaska_albers(alembic_config):
    """A hull is stored in EPSG:4326 vertex by vertex, so a storm across 180° has
    vertices on both sides of it; the 3338 layer reprojects them back into the
    storm's own shape: some 34 km wide, not the width of the globe."""
    config, url = alembic_config
    upgrade(config, "head")

    engine = create_engine(url)
    with engine.begin() as connection:
        _, storm_id, _, _ = _a_thunderstorm_run(connection, flashes=False)
        # A 0.4° × 0.2° box in the western Aleutians, astride the antimeridian.
        connection.execute(text(
            "UPDATE thunderstorm SET concave_hull = ST_GeomFromText(:hull, 4326) WHERE id = :id"),
            {"id": storm_id,
             "hull": "POLYGON((179.8 52.0, -179.8 52.0, -179.8 52.2, 179.8 52.2, 179.8 52.0))"})
    with engine.connect() as connection:
        width_4326, = connection.execute(text(
            "SELECT ST_XMax(geometry) - ST_XMin(geometry) FROM v_thunderstorm")).one()
        width_3338, area_3338 = connection.execute(text(
            "SELECT ST_XMax(geometry) - ST_XMin(geometry), ST_Area(geometry) "
            "FROM v_thunderstorm_3338")).one()
    engine.dispose()

    assert width_4326 == pytest.approx(359.6)
    # The box is 27.4 km × 22.2 km on the ground. Albers turns it (some 22° at
    # 180°), so its x extent lies between its longer side and its diagonal, 35 km:
    # nowhere near thousands of kilometres.
    assert 27_000 < width_3338 < 35_500
    assert area_3338 == pytest.approx(27_400 * 22_200, rel=0.05)


def test_the_thunderstorm_views_show_flashes_area_and_density(alembic_config):
    config, url = alembic_config
    upgrade(config, "head")

    engine = create_engine(url)
    with engine.begin() as connection:
        _a_thunderstorm_run(connection)
    with engine.connect() as connection:
        rows = {view: connection.execute(text(
            f"SELECT number_of_flashes, area_km2, density_per_100km2 FROM {view}")).one()
            for view in ("v_thunderstorm", "v_thunderstorm_25831", "v_thunderstorm_convex_hull",
                         "v_thunderstorm_convex_hull_25831")}
    engine.dispose()

    for view, row in rows.items():
        assert tuple(row) == (_FLASHES, _AREA, pytest.approx(6.0)), view


def test_the_thunderstorm_views_leave_the_flash_columns_null_without_flashes(alembic_config):
    """A stroke-based algorithm stores no flash count and no area."""
    config, url = alembic_config
    upgrade(config, "head")

    engine = create_engine(url)
    with engine.begin() as connection:
        _a_thunderstorm_run(connection, flashes=False)
    with engine.connect() as connection:
        row = connection.execute(text(
            "SELECT number_of_flashes, area_km2, density_per_100km2, number_of_lightnings "
            "FROM v_thunderstorm")).one()
    engine.dispose()

    assert tuple(row) == (None, None, None, 120)


def test_the_cellsearch_centre_view_lists_each_flash(alembic_config):
    config, url = alembic_config
    upgrade(config, "head")

    engine = create_engine(url)
    with engine.begin() as connection:
        experiment_id, storm_id, _, _ = _a_thunderstorm_run(connection, algorithm="CELLSEARCH")
        flash_ids = connection.execute(text(
            "SELECT id FROM thunderstorm_cellsearch_flash ORDER BY sequence")).scalars().all()
    with engine.connect() as connection:
        rows = connection.execute(text(
            "SELECT *, ST_X(geometry) AS x, ST_Y(geometry) AS y "
            "FROM v_thunderstorm_cellsearch_centre ORDER BY sequence")).all()
    engine.dispose()

    assert [row.id for row in rows] == flash_ids
    assert {(row.thunderstorm_id, row.experiment_id, row.algorithm, row.label,
             row.cell_number_of_flashes) for row in rows} == {
        (storm_id, experiment_id, "CELLSEARCH", 0, _FLASHES)}
    assert [row.sequence for row in rows] == [1, 2, 3]
    assert [row.date_time for row in rows] == [
        _STORM_START + datetime.timedelta(minutes=minute) for minute in _FLASH_MINUTES]
    assert [(row.x, row.y) for row in rows] == _FLASH_CENTRES


def test_the_cellsearch_path_view_joins_the_centres_with_the_article_statistics(alembic_config):
    from pyproj import Geod

    config, url = alembic_config
    upgrade(config, "head")

    engine = create_engine(url)
    with engine.begin() as connection:
        experiment_id, storm_id, _, _ = _a_thunderstorm_run(connection)
    with engine.connect() as connection:
        path = connection.execute(text(
            "SELECT *, ST_AsText(geometry) AS line FROM v_thunderstorm_cellsearch_path")).one()
        utm_length = connection.execute(text(
            "SELECT ST_Length(geometry) FROM v_thunderstorm_cellsearch_path_25831")).scalar()
    engine.dispose()

    geod = Geod(ellps="WGS84")
    legs = [geod.inv(*a, *b)[2] for a, b in zip(_FLASH_CENTRES, _FLASH_CENTRES[1:])]
    net = geod.inv(*_FLASH_CENTRES[0], *_FLASH_CENTRES[-1])[2]

    assert (path.id, path.experiment_id, path.label) == (storm_id, experiment_id, 0)
    assert path.number_of_flashes == _FLASHES
    # The lifetime is the flashes' (0 to 30 min), not the storm's 42 min of strokes.
    assert path.date_time_start == _STORM_START
    assert path.date_time_end == _STORM_START + datetime.timedelta(minutes=30)
    assert path.lifetime_min == 30
    assert path.flash_rate_per_min == pytest.approx(_FLASHES / 30)
    assert (path.area_km2, path.density_per_100km2) == (_AREA, pytest.approx(6.0))
    assert path.path_length_m == pytest.approx(sum(legs), abs=0.01)
    assert path.net_displacement_m == pytest.approx(net, abs=0.01)
    assert path.line == "LINESTRING(1.65 41.31,1.7 41.33,1.75 41.35)"
    # The UTM line is the same path, within the scale factor of the projection.
    assert utm_length == pytest.approx(sum(legs), rel=1e-3)


def test_a_cell_whose_flashes_are_simultaneous_has_no_flash_rate(alembic_config):
    config, url = alembic_config
    upgrade(config, "head")

    engine = create_engine(url)
    with engine.begin() as connection:
        _a_thunderstorm_run(connection, flash_minutes=(5, 5, 5))
    with engine.connect() as connection:
        row = connection.execute(text(
            "SELECT lifetime_min, flash_rate_per_min FROM v_thunderstorm_cellsearch_path")).one()
    engine.dispose()

    assert tuple(row) == (0, None)


def test_downgrading_the_cellsearch_views_restores_the_previous_ones(alembic_config):
    """Revision e7147a41b62b puts back 7a1c4e9b2d56's definitions, then reapplies cleanly."""
    config, url = alembic_config
    upgrade(config, "head")
    downgrade(config, "687521539664")

    engine = create_engine(url)
    inspector = inspect(engine)
    views = set(inspector.get_view_names())
    columns = {column["name"] for column in inspector.get_columns("v_thunderstorm")}
    engine.dispose()

    assert not any(view.startswith("v_thunderstorm_cellsearch") for view in views)
    assert {"v_thunderstorm", "v_thunderstorm_25831", "v_thunderstorm_convex_hull",
            "v_thunderstorm_convex_hull_25831"} <= views
    assert {"number_of_flashes", "area_km2", "density_per_100km2"} & columns == set()
    assert "lightnings_per_minute" in columns
    upgrade(config, "head")


def test_the_thunderstorm_checks_are_migrated(alembic_config):
    """``compare_metadata`` ignores CHECK constraints, so their names are compared here."""
    from src.data_model import thunderstorm
    from src.data_model import thunderstorm_cellsearch

    config, url = alembic_config
    upgrade(config, "head")

    tables = [model.__table__ for model in (
        thunderstorm.ThunderstormExperiment, thunderstorm.Thunderstorm,
        thunderstorm.ThunderstormLightning, thunderstorm.ThunderstormTracking,
        thunderstorm.ThunderstormEvolution, thunderstorm.ThunderstormSpeed,
        thunderstorm_cellsearch.ThunderstormCellsearchFlash)]
    expected = {constraint.name for table in tables for constraint in table.constraints
                if constraint.__class__.__name__ == "CheckConstraint"}
    engine = create_engine(url)
    with engine.connect() as connection:
        migrated = set(connection.execute(text(
            "SELECT conname FROM pg_constraint WHERE contype = 'c' "
            "AND conrelid::regclass::text LIKE 'thunderstorm%'")).scalars())
    engine.dispose()

    assert migrated == expected
    # 21 from 3e8b5d1c7f20; 687521539664 adds summary, number_of_flashes, area and
    # the Cellsearch flash's sequence; f2f79850dadc the speeds' six.
    assert len(expected) == 31


@pytest.mark.parametrize(("table", "referenced", "action"), [
    pytest.param("thunderstorm", "thunderstorm_experiment", "c", id="storm-goes-with-experiment"),
    pytest.param("thunderstorm_tracking", "thunderstorm_experiment", "c",
                 id="tracking-goes-with-experiment"),
    pytest.param("thunderstorm_lightning", "thunderstorm", "c", id="link-goes-with-storm"),
    pytest.param("thunderstorm_lightning", "lightning", "r", id="stroke-in-a-storm-stays"),
    pytest.param("thunderstorm_evolution", "thunderstorm", "c", id="window-goes-with-storm"),
    pytest.param("thunderstorm_evolution", "thunderstorm_tracking", "c",
                 id="window-goes-with-tracking"),
    pytest.param("thunderstorm_cellsearch_flash", "thunderstorm", "c",
                 id="cellsearch-flash-goes-with-storm"),
    pytest.param("thunderstorm_cellsearch_flash", "thunderstorm_lightning", "c",
                 id="cellsearch-flash-goes-with-link"),
    pytest.param("thunderstorm_speed", "thunderstorm", "c", id="speeds-go-with-storm"),
])
def test_the_thunderstorm_foreign_keys_delete_as_designed(alembic_config, table, referenced,
                                                          action):
    """The importer's ``--drop-thunderstorms`` relies on these; ``r`` is RESTRICT."""
    config, url = alembic_config
    upgrade(config, "head")

    engine = create_engine(url)
    with engine.connect() as connection:
        actions = connection.execute(text(
            "SELECT confdeltype FROM pg_constraint WHERE contype = 'f' "
            "AND conrelid = CAST(:table AS regclass) AND confrelid = CAST(:referenced AS regclass)"),
            {"table": table, "referenced": referenced}).scalars().all()
    engine.dispose()

    assert actions == [action]
