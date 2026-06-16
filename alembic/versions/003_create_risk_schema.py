"""Create risk schema: risk_assessments + defaults + portfolio_risk tables with indexes."""

from alembic import op

# revision identifiers
revision = "003"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE risk_assessments (
            id                  SERIAL PRIMARY KEY,
            application_id      VARCHAR(20) NOT NULL,
            credit_score        INTEGER,
            debt_to_income      DECIMAL(5,2),
            risk_category       VARCHAR(20) NOT NULL,
            risk_score          DECIMAL(5,2) NOT NULL,
            assessment_date     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            model_version       VARCHAR(20) NOT NULL,
            factors             JSONB,
            recommendation      VARCHAR(20) NOT NULL
        )
    """)

    op.execute("CREATE INDEX idx_risk_application ON risk_assessments(application_id)")
    op.execute("CREATE INDEX idx_risk_category ON risk_assessments(risk_category)")
    op.execute("CREATE INDEX idx_risk_date ON risk_assessments(assessment_date)")
    op.execute("CREATE INDEX idx_risk_score ON risk_assessments(risk_score)")

    op.execute("""
        CREATE TABLE defaults (
            id              SERIAL PRIMARY KEY,
            application_id  VARCHAR(20) NOT NULL,
            default_date    DATE NOT NULL,
            outstanding     DECIMAL(15,2) NOT NULL,
            days_overdue    INTEGER NOT NULL,
            recovery_amount DECIMAL(15,2) DEFAULT 0,
            status          VARCHAR(20) NOT NULL DEFAULT 'active',
            branch_id       INTEGER NOT NULL
        )
    """)

    op.execute("CREATE INDEX idx_defaults_date ON defaults(default_date)")
    op.execute("CREATE INDEX idx_defaults_status ON defaults(status)")
    op.execute("CREATE INDEX idx_defaults_branch ON defaults(branch_id)")

    op.execute("""
        CREATE TABLE portfolio_risk (
            id               SERIAL PRIMARY KEY,
            snapshot_date    DATE NOT NULL,
            branch_id        INTEGER NOT NULL,
            product_type     VARCHAR(50) NOT NULL,
            total_exposure   DECIMAL(18,2) NOT NULL,
            npa_amount       DECIMAL(18,2) NOT NULL DEFAULT 0,
            npa_percentage   DECIMAL(5,2) NOT NULL DEFAULT 0,
            provision_amount DECIMAL(18,2) NOT NULL DEFAULT 0,
            avg_risk_score   DECIMAL(5,2),
            UNIQUE(snapshot_date, branch_id, product_type)
        )
    """)

    op.execute("CREATE INDEX idx_portfolio_date ON portfolio_risk(snapshot_date)")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS portfolio_risk")
    op.execute("DROP TABLE IF EXISTS defaults")
    op.execute("DROP TABLE IF EXISTS risk_assessments")
