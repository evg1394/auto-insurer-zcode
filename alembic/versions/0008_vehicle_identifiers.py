"""Add flexible vehicle identifiers and electronic passport type.

Revision ID: 0008_vehicle_identifiers
Revises: 0007_vehicles
"""

import sqlalchemy as sa
from alembic import op

revision = "0008_vehicle_identifiers"
down_revision = "0007_vehicles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("vehicles", sa.Column("body_number", sa.String(length=50), nullable=True))
    op.add_column("vehicles", sa.Column("chassis_number", sa.String(length=50), nullable=True))
    op.add_column("vehicles", sa.Column("pts_type", sa.String(length=10), nullable=True))


def downgrade() -> None:
    op.drop_column("vehicles", "pts_type")
    op.drop_column("vehicles", "chassis_number")
    op.drop_column("vehicles", "body_number")
