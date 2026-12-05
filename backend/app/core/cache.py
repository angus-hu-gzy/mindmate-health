import json
import shutil
from pathlib import Path
from typing import Any

from app.config import settings


class UserScopedCache:
    """
    用户隔离的轻量本地缓存（内存 + 磁盘 JSON）。
    设计目标：支持按 user_id 隔离写入与在注销账号时彻底清除。
    """

    def __init__(self) -> None:
        self._memory: dict[str, dict[str, Any]] = {}

    def _user_dir(self, user_id: str) -> Path:
        path = settings.cache_path / user_id
        path.mkdir(parents=True, exist_ok=True)
        return path

    def set(self, user_id: str, key: str, value: Any) -> None:
        self._memory.setdefault(user_id, {})[key] = value
        cache_file = self._user_dir(user_id) / f"{key}.json"
        cache_file.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")

    def get(self, user_id: str, key: str) -> Any | None:
        if user_id in self._memory and key in self._memory[user_id]:
            return self._memory[user_id][key]
        cache_file = settings.cache_path / user_id / f"{key}.json"
        if cache_file.exists():
            data = json.loads(cache_file.read_text(encoding="utf-8"))
            self._memory.setdefault(user_id, {})[key] = data
            return data
        return None

    def clear_user(self, user_id: str) -> bool:
        """清除指定用户的全部内存缓存与磁盘缓存目录。"""
        existed = user_id in self._memory
        self._memory.pop(user_id, None)
        user_dir = settings.cache_path / user_id
        if user_dir.exists():
            shutil.rmtree(user_dir, ignore_errors=True)
            existed = True
        return existed


user_cache = UserScopedCache()
