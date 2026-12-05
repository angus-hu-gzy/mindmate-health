from pathlib import Path
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

EXPECTED_TABLES = {
    "users",
    "user_preferences",
    "data_import_batches",
    "wearable_metrics",
    "wearable_samples",
    "activities",
    "mood_checkins",
    "interests",
    "recommendations",
    "action_records",
    "feedback",
}


def test_alembic_upgrade_creates_all_11_tables(tmp_path, monkeypatch):
    backend_dir = Path(__file__).resolve().parents[1]
    db_path = tmp_path / "alembic_verify.db"
    db_url = f"sqlite:///{db_path}"

    from app.config import settings

    monkeypatch.setattr(settings, "database_url", db_url)

    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    command.upgrade(alembic_cfg, "head")

    engine = create_engine(db_url)
    tables = set(inspect(engine).get_table_names())
    engine.dispose()

    assert EXPECTED_TABLES.issubset(tables)
