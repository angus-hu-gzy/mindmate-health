from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """全局应用配置，统一由环境变量或 .env 文件加载。"""

    app_name: str = "MindMate API"
    app_env: str = "development"
    debug: bool = True

    database_url: str = "sqlite:///./mindmate.db"

    jwt_secret_key: str = "dev-insecure-change-me-in-production-32chars"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    storage_dir: str = "./storage"
    min_baseline_valid_days: int = 3

    # 可配置 LLM API（仅在后端读取，绝不返回给前端）
    llm_base_url: str = "https://api.openai.com/v1"
    llm_api_key: str = ""
    llm_model: str = "gpt-4o-mini"
    llm_timeout_seconds: int = 20

    # Garmin Personal API（仅限项目开发者个人使用，不面向多用户开放）
    garmin_personal_developer_user_id: str = ""
    garmin_personal_api_base_url: str = "https://personal.connectapi.garmin.com"
    garmin_personal_api_key: str = ""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def storage_path(self) -> Path:
        path = Path(self.storage_dir)
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def uploads_path(self) -> Path:
        path = self.storage_path / "uploads"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def cache_path(self) -> Path:
        path = self.storage_path / "cache"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def credentials_path(self) -> Path:
        path = self.storage_path / "credentials"
        path.mkdir(parents=True, exist_ok=True)
        return path


settings = Settings()
