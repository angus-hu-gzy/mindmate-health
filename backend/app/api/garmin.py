from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy.orm import Session

from app.connectors.garmin_file import import_garmin_upload
from app.connectors.garmin_personal_api import fetch_personal_bearer_token
from app.core.deps import get_current_user, require_developer_user
from app.database import get_db
from app.models.health import DataImportBatch
from app.models.user import User
from app.schemas.health import ImportBatchResponse

router = APIRouter(prefix="/garmin", tags=["garmin"])


@router.post("/import-file", response_model=ImportBatchResponse)
async def import_garmin_file(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """上传并解析 Garmin Connect 导出文件（.json / .csv / .zip），执行校验与去重合并。"""
    return await import_garmin_upload(
        db,
        user_id=current_user.id,
        timezone_name=current_user.timezone,
        upload=file,
    )


@router.get("/batches", response_model=list[ImportBatchResponse])
def list_import_batches(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """查看当前用户的历史导入批次与校验统计。"""
    return (
        db.query(DataImportBatch)
        .filter(DataImportBatch.user_id == current_user.id)
        .order_by(DataImportBatch.started_at.desc())
        .limit(20)
        .all()
    )


@router.post("/sync-personal")
def sync_developer_personal_garmin(
    developer_user: User = Depends(require_developer_user),
):
    """
    受限入口：Garmin Personal API 仅限项目开发者个人数据测试，不向多用户开放。
    """
    token_info = fetch_personal_bearer_token()
    return {
        "status": "token_verified",
        "developer_user_id": developer_user.id,
        "token_keys": list(token_info.keys()),
    }
