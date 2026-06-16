"""Create leads schema: leads + lead_interactions tables with indexes."""

from alembic import op

# revision identifiers
revision = "001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE leads (
            id              SERIAL PRIMARY KEY,
            lead_id         VARCHAR(20) UNIQUE NOT NULL,
            applicant_name  VARCHAR(200) NOT NULL,
            phone           VARCHAR(15),
            email           VARCHAR(100),
            source          VARCHAR(50) NOT NULL,
            product_type    VARCHAR(50) NOT NULL,
            requested_amount DECIMAL(15,2) NOT NULL,
            status          VARCHAR(30) NOT NULL DEFAULT 'new',
            assigned_to     INTEGER,
            branch_id       INTEGER,
            created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            converted_at    TIMESTAMPTZ,
            notes           TEXT
        )
    """)

    op.execute("CREATE INDEX idx_leads_status ON leads(status)")
    op.execute("CREATE INDEX idx_leads_assigned ON leads(assigned_to)")
    op.execute("CREATE INDEX idx_leads_branch ON leads(branch_id)")
    op.execute("CREATE INDEX idx_leads_created ON leads(created_at)")
    op.execute("CREATE INDEX idx_leads_product ON leads(product_type)")
    op.execute("CREATE INDEX idx_leads_source ON leads(source)")

    op.execute("""
        CREATE TABLE lead_interactions (
            id              SERIAL PRIMARY KEY,
            lead_id         VARCHAR(20) REFERENCES leads(lead_id),
            agent_id        INTEGER NOT NULL,
            type            VARCHAR(30) NOT NULL,
            outcome         VARCHAR(30) NOT NULL,
            duration_seconds INTEGER,
            notes           TEXT,
            created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
    """)

    op.execute("CREATE INDEX idx_interactions_lead ON lead_interactions(lead_id)")
    op.execute("CREATE INDEX idx_interactions_agent ON lead_interactions(agent_id)")
    op.execute("CREATE INDEX idx_interactions_date ON lead_interactions(created_at)")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS lead_interactions")
    op.execute("DROP TABLE IF EXISTS leads")
