from backend.db import docker_init


def test_env_flag_accepts_common_truthy_values(monkeypatch):
    for value in ("1", "true", "TRUE", "yes", "on"):
        monkeypatch.setenv("EXAMPLE_FLAG", value)
        assert docker_init.env_flag("EXAMPLE_FLAG", default=False) is True


def test_env_flag_accepts_common_falsey_values(monkeypatch):
    for value in ("0", "false", "FALSE", "no", "off"):
        monkeypatch.setenv("EXAMPLE_FLAG", value)
        assert docker_init.env_flag("EXAMPLE_FLAG", default=True) is False


def test_seed_decision_skips_existing_data_without_force():
    assert docker_init.should_run_seed(existing_rows=1, force_reseed=False) is False


def test_seed_decision_runs_for_empty_or_forced_data():
    assert docker_init.should_run_seed(existing_rows=0, force_reseed=False) is True
    assert docker_init.should_run_seed(existing_rows=25, force_reseed=True) is True


def test_dsn_for_asyncpg_removes_sqlalchemy_driver():
    assert (
        docker_init.dsn_for_asyncpg("postgresql+asyncpg://user:pass@db:5432/app")
        == "postgresql://user:pass@db:5432/app"
    )


def test_migration_and_seed_steps_match_readme_order():
    assert [(step.db, step.revision) for step in docker_init.MIGRATION_STEPS] == [
        ("leads", "001"),
        ("operations", "002"),
        ("risk", "003"),
        ("audit", "005"),
    ]
    assert [step.module for step in docker_init.SEED_STEPS] == [
        "backend.db.seeds.seed_leads",
        "backend.db.seeds.seed_operations",
        "backend.db.seeds.seed_risk",
        "backend.db.seeds.seed_audit",
    ]
