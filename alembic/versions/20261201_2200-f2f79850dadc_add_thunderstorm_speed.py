"""add thunderstorm speed

Revision ID: f2f79850dadc
Revises: cdeda14cfb8b
Create Date: 2026-12-01 22:00:00.000000+00:00
"""
from __future__ import annotations

from typing import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'f2f79850dadc'
down_revision: str | None = 'cdeda14cfb8b'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this revision.

    The speeds of a thunderstorm, one row per storm, stored by the sweep: three
    speeds of the whole storm (least squares, Hayward, lag space) and the
    speedometer's count, minimum, mean, median and maximum, in km/h, with the
    window and the minimum of flashes they were computed with. Deleted with the
    storm.
    """
    op.create_table('thunderstorm_speed',
    sa.Column('thunderstorm_id', sa.Integer(), nullable=False),
    sa.Column('window_length', sa.Interval(), nullable=False),
    sa.Column('min_flashes', sa.Integer(), nullable=False),
    sa.Column('least_squares_km_h', sa.Float(), nullable=True),
    sa.Column('hayward_km_h', sa.Float(), nullable=True),
    sa.Column('lag_space_km_h', sa.Float(), nullable=True),
    sa.Column('local_speeds', sa.Integer(), nullable=False),
    sa.Column('local_min_km_h', sa.Float(), nullable=True),
    sa.Column('local_mean_km_h', sa.Float(), nullable=True),
    sa.Column('local_median_km_h', sa.Float(), nullable=True),
    sa.Column('local_max_km_h', sa.Float(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("window_length > INTERVAL '0'", name='ck_thunderstorm_speed_window_length'),
    sa.CheckConstraint('min_flashes >= 1', name='ck_thunderstorm_speed_min_flashes'),
    sa.CheckConstraint('local_speeds >= 0', name='ck_thunderstorm_speed_local_speeds'),
    sa.CheckConstraint('least_squares_km_h >= 0 AND hayward_km_h >= 0 AND lag_space_km_h >= 0 '
                       'AND local_min_km_h >= 0 AND local_mean_km_h >= 0 AND local_median_km_h >= 0 '
                       'AND local_max_km_h >= 0', name='ck_thunderstorm_speed_non_negative'),
    sa.CheckConstraint('(local_speeds = 0) = (local_min_km_h IS NULL) '
                       'AND (local_speeds = 0) = (local_mean_km_h IS NULL) '
                       'AND (local_speeds = 0) = (local_median_km_h IS NULL) '
                       'AND (local_speeds = 0) = (local_max_km_h IS NULL)',
                       name='ck_thunderstorm_speed_local'),
    sa.CheckConstraint('local_min_km_h <= local_max_km_h', name='ck_thunderstorm_speed_local_range'),
    sa.ForeignKeyConstraint(['thunderstorm_id'], ['thunderstorm.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('thunderstorm_id')
    )


def downgrade() -> None:
    """Revert this revision."""
    op.drop_table('thunderstorm_speed')
