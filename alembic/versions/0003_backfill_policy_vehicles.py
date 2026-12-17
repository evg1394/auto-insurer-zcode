"""Fill missing policy vehicle links from the vehicle of the linked request."""
from alembic import op

revision = "0003_backfill_policy_vehicles"
down_revision = "0002_remove_request_stage_tasks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        UPDATE issued_policies
        SET vehicle_id = (
            SELECT io.vehicle_id
            FROM request_objects ro
            JOIN insured_objects io ON io.id = ro.insured_object_id
            WHERE ro.request_id = issued_policies.request_id
              AND io.vehicle_id IS NOT NULL
            ORDER BY ro.created_at
            LIMIT 1
        )
        WHERE vehicle_id IS NULL
          AND request_id IS NOT NULL
        """
    )


def downgrade() -> None:
    pass
