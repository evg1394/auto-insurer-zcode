"""Normalize legacy vehicle document identifiers before stricter validation.

Revision ID: 0010_vehicle_legacy_normalization
Revises: 0009_vehicle_document_details
"""

from alembic import op
import sqlalchemy as sa

revision = "0010_vehicle_legacy_normalization"
down_revision = "0009_vehicle_document_details"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Earlier UI/API versions could store look-alike Latin letters in standard
    # document series. Convert them to the required Cyrillic representation.
    # Do not touch special-document rows, where arbitrary document formats are allowed.
    op.execute(
        sa.text(
            """
            UPDATE vehicles
            SET pts_series = translate(
                upper(replace(pts_series, ' ', '')),
                'ABEKMHOPCTYX',
                'АВЕКМНОРСТУХ'
            )
            WHERE pts_series IS NOT NULL AND special_document_mode = false
            """
        )
    )
    op.execute(
        sa.text(
            """
            UPDATE vehicles
            SET sts_series = translate(
                upper(replace(sts_series, ' ', '')),
                'ABEKMHOPCTYX',
                'АВЕКМНОРСТУХ'
            )
            WHERE sts_series IS NOT NULL AND special_document_mode = false
            """
        )
    )
    # Normalize legacy Russian/English labels to the internal document codes.
    op.execute(
        sa.text(
            """
            UPDATE vehicles
            SET pts_type = CASE
                WHEN lower(pts_type) IN ('pts', 'птс') THEN 'pts'
                WHEN lower(pts_type) IN ('epts', 'эптс') THEN 'epts'
                ELSE pts_type
            END
            WHERE pts_type IS NOT NULL
            """
        )
    )


def downgrade() -> None:
    # Data normalization is intentionally irreversible.
    pass
