"""Create operations schema: loan_applications + operations_metrics + disbursements tables with indexes."""

from alembic import op

# revision identifiers
revision = "002"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE loan_applications (
            id                  SERIAL PRIMARY KEY,
            application_id      VARCHAR(20) UNIQUE NOT NULL,
            lead_id             VARCHAR(20),
            applicant_name      VARCHAR(200) NOT NULL,
            product_type        VARCHAR(50) NOT NULL,
            requested_amount    DECIMAL(15,2) NOT NULL,
            approved_amount     DECIMAL(15,2),
            interest_rate       DECIMAL(5,2),
            tenure_months       INTEGER,
            status              VARCHAR(30) NOT NULL DEFAULT 'submitted',
            submitted_at        TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            reviewed_at         TIMESTAMPTZ,
            approved_at         TIMESTAMPTZ,
            disbursed_at        TIMESTAMPTZ,
            branch_id           INTEGER NOT NULL,
            officer_id          INTEGER NOT NULL,
            processing_days     INTEGER,
            rejection_reason    VARCHAR(200)
        )
    """)

    op.execute("CREATE INDEX idx_applications_status ON loan_applications(status)")
    op.execute("CREATE INDEX idx_applications_product ON loan_applications(product_type)")
    op.execute("CREATE INDEX idx_applications_branch ON loan_applications(branch_id)")
    op.execute("CREATE INDEX idx_applications_officer ON loan_applications(officer_id)")
    op.execute("CREATE INDEX idx_applications_submitted ON loan_applications(submitted_at)")
    op.execute("CREATE INDEX idx_applications_disbursed ON loan_applications(disbursed_at)")

    op.execute("""
        CREATE TABLE operations_metrics (
            id                  SERIAL PRIMARY KEY,
            month               DATE NOT NULL,
            branch_id           INTEGER NOT NULL,
            product_type        VARCHAR(50) NOT NULL,
            applications        INTEGER NOT NULL DEFAULT 0,
            approvals           INTEGER NOT NULL DEFAULT 0,
            rejections          INTEGER NOT NULL DEFAULT 0,
            disbursements       INTEGER NOT NULL DEFAULT 0,
            total_disbursed     DECIMAL(18,2) NOT NULL DEFAULT 0,
            avg_processing_days DECIMAL(5,1),
            UNIQUE(month, branch_id, product_type)
        )
    """)

    op.execute("CREATE INDEX idx_ops_metrics_month ON operations_metrics(month)")
    op.execute("CREATE INDEX idx_ops_metrics_branch ON operations_metrics(branch_id)")

    op.execute("""
        CREATE TABLE disbursements (
            id              SERIAL PRIMARY KEY,
            application_id  VARCHAR(20) NOT NULL,
            amount          DECIMAL(15,2) NOT NULL,
            disbursed_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            method          VARCHAR(30) NOT NULL,
            branch_id       INTEGER NOT NULL,
            officer_id      INTEGER NOT NULL
        )
    """)

    op.execute("CREATE INDEX idx_disbursements_date ON disbursements(disbursed_at)")
    op.execute("CREATE INDEX idx_disbursements_branch ON disbursements(branch_id)")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS disbursements")
    op.execute("DROP TABLE IF EXISTS operations_metrics")
    op.execute("DROP TABLE IF EXISTS loan_applications")
