"""Create audit schema: conversations + pipeline_runs + agent_steps + security_events + users tables with indexes."""

from alembic import op

# revision identifiers
revision = "004"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # --- users ---
    op.execute("""
        CREATE TABLE users (
            id              SERIAL PRIMARY KEY,
            username        VARCHAR(50) UNIQUE NOT NULL,
            password_hash   VARCHAR(200) NOT NULL,
            full_name       VARCHAR(200) NOT NULL,
            role            VARCHAR(30) NOT NULL,
            branch_id       INTEGER,
            is_active       BOOLEAN NOT NULL DEFAULT TRUE,
            created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
    """)
    op.execute("CREATE INDEX idx_users_role ON users(role)")
    op.execute("CREATE INDEX idx_users_branch ON users(branch_id)")

    # --- conversations ---
    op.execute("""
        CREATE TABLE conversations (
            id              SERIAL PRIMARY KEY,
            session_id      VARCHAR(50) NOT NULL,
            user_id         INTEGER NOT NULL,
            turn_number     INTEGER NOT NULL,
            user_prompt     TEXT NOT NULL,
            system_response JSONB NOT NULL,
            intent          VARCHAR(50),
            entities        JSONB,
            created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
    """)
    op.execute("CREATE INDEX idx_conv_session ON conversations(session_id)")
    op.execute("CREATE INDEX idx_conv_user ON conversations(user_id)")
    op.execute("CREATE INDEX idx_conv_created ON conversations(created_at)")

    # --- pipeline_runs ---
    op.execute("""
        CREATE TABLE pipeline_runs (
            id              SERIAL PRIMARY KEY,
            run_id          VARCHAR(50) UNIQUE NOT NULL,
            session_id      VARCHAR(50) NOT NULL,
            user_id         INTEGER NOT NULL,
            prompt          TEXT NOT NULL,
            status          VARCHAR(20) NOT NULL,
            started_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
            completed_at    TIMESTAMPTZ,
            duration_ms     INTEGER,
            total_tokens    INTEGER DEFAULT 0,
            error_message   TEXT
        )
    """)
    op.execute("CREATE INDEX idx_runs_session ON pipeline_runs(session_id)")
    op.execute("CREATE INDEX idx_runs_status ON pipeline_runs(status)")
    op.execute("CREATE INDEX idx_runs_started ON pipeline_runs(started_at)")

    # --- agent_steps (FK to pipeline_runs) ---
    op.execute("""
        CREATE TABLE agent_steps (
            id              SERIAL PRIMARY KEY,
            run_id          VARCHAR(50) REFERENCES pipeline_runs(run_id),
            agent_name      VARCHAR(50) NOT NULL,
            step_order      INTEGER NOT NULL,
            started_at      TIMESTAMPTZ NOT NULL,
            completed_at    TIMESTAMPTZ,
            duration_ms     INTEGER,
            tokens_used     INTEGER DEFAULT 0,
            status          VARCHAR(20) NOT NULL,
            error_message   TEXT,
            metadata        JSONB
        )
    """)
    op.execute("CREATE INDEX idx_steps_run ON agent_steps(run_id)")

    # --- security_events ---
    op.execute("""
        CREATE TABLE security_events (
            id              SERIAL PRIMARY KEY,
            run_id          VARCHAR(50),
            user_id         INTEGER,
            event_type      VARCHAR(50) NOT NULL,
            severity        VARCHAR(20) NOT NULL,
            details         JSONB NOT NULL,
            ip_address      VARCHAR(45),
            created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
        )
    """)
    op.execute("CREATE INDEX idx_security_type ON security_events(event_type)")
    op.execute("CREATE INDEX idx_security_severity ON security_events(severity)")
    op.execute("CREATE INDEX idx_security_created ON security_events(created_at)")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS security_events")
    op.execute("DROP TABLE IF EXISTS agent_steps")
    op.execute("DROP TABLE IF EXISTS pipeline_runs")
    op.execute("DROP TABLE IF EXISTS conversations")
    op.execute("DROP TABLE IF EXISTS users")
