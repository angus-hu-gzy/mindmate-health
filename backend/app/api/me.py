from dataclasses import asdict
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.completeness import evaluate_data_completeness
from app.core.deps import get_current_user
from app.database import get_db
from app.models.user import User
from app.schemas.user import (
    CompletenessResponse,
    DeleteAccountResponse,
    UserPreferenceResponse,
    UserPreferenceUpdateRequest,
    UserResponse,
)
from app.services.user_service import (
    delete_user_account,
    export_user_data,
    get_or_create_preferences,
    update_preferences,
)

router = APIRouter(prefix="/me", tags=["me"])


@router.get("", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)):
    """获取当前登录用户信息（仅限本人）。"""
    return current_user


@router.get("/preferences", response_model=UserPreferenceResponse)
def get_my_preferences(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """获取当前用户的偏好与分析授权配置。"""
    return get_or_create_preferences(db, current_user.id)


@router.put("/preferences", response_model=UserPreferenceResponse)
def put_my_preferences(
    payload: UserPreferenceUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """更新当前用户的陪伴风格、屏蔽类别与数据授权。"""
    return update_preferences(db, current_user.id, payload)


@router.get("/completeness", response_model=CompletenessResponse)
def get_my_completeness(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """查询当前用户真实数据完整度与基线可用状态。"""
    report = evaluate_data_completeness(db, current_user.id)
    return CompletenessResponse(**asdict(report))


@router.get("/export")
def export_my_data(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """导出当前用户全部 11 张表的个人数据（JSON）。"""
    return export_user_data(db, current_user)


@router.delete("", response_model=DeleteAccountResponse)
def delete_my_account(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """彻底注销当前账号并清除数据库记录、原始上传文件、缓存和个人授权凭据。"""
    return delete_user_account(db, current_user)
