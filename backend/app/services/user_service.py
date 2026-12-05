from datetime import date, datetime, timezone
from pathlib import Path
import shutil
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.config import settings
from app.core.cache import user_cache
from app.core.security import create_access_token, hash_password, verify_password
from app.models.coaching import ActionRecord, Feedback, Interest, Recommendation
from app.models.health import (
    Activity,
    DataImportBatch,
    MoodCheckin,
    WearableMetric,
    WearableSample,
)
from app.models.user import User, UserPreference
from app.schemas.user import (
    DeleteAccountResponse,
    UserLoginRequest,
    UserPreferenceUpdateRequest,
    UserRegisterRequest,
)


def _serialize_value(val: Any) -> Any:
    if isinstance(val, (datetime, date)):
        return val.isoformat()
    return val


def _row_to_dict(row: Any, exclude: set[str] | None = None) -> dict[str, Any]:
    exclude = exclude or set()
    return {
        col.name: _serialize_value(getattr(row, col.name))
        for col in row.__table__.columns
        if col.name not in exclude
    }


def register_user(db: Session, payload: UserRegisterRequest) -> tuple[User, str]:
    """注册新用户并初始化默认偏好设置。"""
    existing = db.query(User).filter(User.username == payload.username).first()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="用户名已存在",
        )

    if payload.email:
        existing_email = db.query(User).filter(User.email == payload.email).first()
        if existing_email is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="邮箱已被占用",
            )

    user = User(
        username=payload.username,
        nickname=payload.nickname,
        email=payload.email,
        password_hash=hash_password(payload.password),
        timezone=payload.timezone,
        is_developer=False,
    )
    db.add(user)
    db.flush()

    if settings.garmin_personal_developer_user_id and user.id == settings.garmin_personal_developer_user_id:
        user.is_developer = True

    pref = UserPreference(user_id=user.id)
    db.add(pref)
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id)
    return user, token


def authenticate_user(db: Session, payload: UserLoginRequest) -> tuple[User, str]:
    """校验用户名密码并签发 JWT。"""
    user = db.query(User).filter(User.username == payload.username).first()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户名或密码错误",
        )
    token = create_access_token(user.id)
    return user, token


def get_or_create_preferences(db: Session, user_id: str) -> UserPreference:
    pref = db.query(UserPreference).filter(UserPreference.user_id == user_id).first()
    if pref is None:
        pref = UserPreference(user_id=user_id)
        db.add(pref)
        db.commit()
        db.refresh(pref)
    return pref


def update_preferences(
    db: Session, user_id: str, payload: UserPreferenceUpdateRequest
) -> UserPreference:
    pref = get_or_create_preferences(db, user_id)
    updates = payload.model_dump(exclude_unset=True)
    for key, value in updates.items():
        setattr(pref, key, value)
    db.commit()
    db.refresh(pref)
    return pref


def export_user_data(db: Session, user: User) -> dict[str, Any]:
    """
    导出当前登录用户在全部 11 张表中的个人数据（脱敏 password_hash）。
    严格限制只能导出 current_user 本人的数据。
    """
    uid = user.id
    pref = db.query(UserPreference).filter(UserPreference.user_id == uid).first()

    return {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "schema_version": "1.0",
        "user": _row_to_dict(user, exclude={"password_hash"}),
        "user_preferences": _row_to_dict(pref) if pref else None,
        "data_import_batches": [
            _row_to_dict(r)
            for r in db.query(DataImportBatch).filter(DataImportBatch.user_id == uid).all()
        ],
        "wearable_metrics": [
            _row_to_dict(r)
            for r in db.query(WearableMetric).filter(WearableMetric.user_id == uid).all()
        ],
        "wearable_samples": [
            _row_to_dict(r)
            for r in db.query(WearableSample).filter(WearableSample.user_id == uid).all()
        ],
        "activities": [
            _row_to_dict(r)
            for r in db.query(Activity).filter(Activity.user_id == uid).all()
        ],
        "mood_checkins": [
            _row_to_dict(r)
            for r in db.query(MoodCheckin).filter(MoodCheckin.user_id == uid).all()
        ],
        "interests": [
            _row_to_dict(r)
            for r in db.query(Interest).filter(Interest.user_id == uid).all()
        ],
        "recommendations": [
            _row_to_dict(r)
            for r in db.query(Recommendation).filter(Recommendation.user_id == uid).all()
        ],
        "action_records": [
            _row_to_dict(r)
            for r in db.query(ActionRecord).filter(ActionRecord.user_id == uid).all()
        ],
        "feedback": [
            _row_to_dict(r)
            for r in db.query(Feedback).filter(Feedback.user_id == uid).all()
        ],
    }


def _safe_remove_dir(path: Path) -> bool:
    if path.exists():
        shutil.rmtree(path, ignore_errors=True)
        return True
    return False


def delete_user_account(db: Session, user: User) -> DeleteAccountResponse:
    """
    彻底删除用户账号及其全部关联资产：
    1. 数据库记录（users 及全部级联子表）
    2. 原始上传文件（storage/uploads/{user_id} 及批次记录中的文件）
    3. 缓存（内存 + storage/cache/{user_id}）
    4. 个人授权凭据（storage/credentials/{user_id}）
    """
    uid = user.id

    # 先收集批次记录里可能存在的上传文件路径，避免删库后丢失路径
    batch_paths = [
        Path(row.file_path)
        for row in db.query(DataImportBatch).filter(DataImportBatch.user_id == uid).all()
        if row.file_path
    ]

    # 1. 删除数据库记录（外键 ON DELETE CASCADE + ORM cascade）
    db.delete(user)
    db.commit()
    cleared_database = True

    # 2. 删除原始上传文件
    cleared_uploads = _safe_remove_dir(settings.uploads_path / uid)
    for file_path in batch_paths:
        if file_path.exists() and file_path.is_file():
            file_path.unlink(missing_ok=True)
            cleared_uploads = True

    # 3. 删除缓存
    cleared_cache = user_cache.clear_user(uid)

    # 4. 删除个人授权凭据目录
    cleared_credentials = _safe_remove_dir(settings.credentials_path / uid)

    return DeleteAccountResponse(
        deleted=True,
        user_id=uid,
        cleared_database=cleared_database,
        cleared_uploads=cleared_uploads,
        cleared_cache=cleared_cache,
        cleared_credentials=cleared_credentials,
    )
