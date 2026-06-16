"""Add attempt_number column to pipeline_runs for retry tracking."""

from alembic import op

revision = "005"
down_revision = "004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE pipeline_runs ADD COLUMN attempt_number INTEGER NOT NULL DEFAULT 1"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE pipeline_runs DROP COLUMN attempt_number")
