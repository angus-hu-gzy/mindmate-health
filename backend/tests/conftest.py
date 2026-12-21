from pathlib import Path
import sys
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

# 确保 backend 根目录在 sys.path 中
BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import settings
from app.core.cache import user_cache
from app.database import Base, get_db
from app.main import create_app


@pytest.fixture()
def test_env(tmp_path, monkeypatch):
    """为每个测试创建独立的临时 SQLite 数据库与隔离 storage 目录。"""
    db_file = tmp_path / "test_mindmate.db"
    storage_dir = tmp_path / "storage"
    storage_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(settings, "storage_dir", str(storage_dir))
    monkeypatch.setattr(settings, "llm_api_key", "secret-test-llm-key-should-never-leak")
    monkeypatch.setattr(settings, "garmin_personal_api_key", "secret-garmin-key-should-never-leak")
    # 避免在夜间 23:30~07:30 运行 pytest 时因真实挂钟进入默认静默时段而导致常规推荐测试波动
    monkeypatch.setattr("app.services.coaching_service._in_quiet_hours", lambda *args: False)
    user_cache._memory.clear()

    engine = create_engine(
        f"sqlite:///{db_file}",
        connect_args={"check_same_thread": False},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    app = create_app()

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as client:
        yield {
            "client": client,
            "session_factory": TestingSessionLocal,
            "storage_dir": storage_dir,
            "db_file": db_file,
        }

    engine.dispose()
