from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db

router = APIRouter(tags=["system"])


@router.get("/healthz")
def healthz(db: Session = Depends(get_db)):
    """系统健康检查：验证数据库连接，只暴露布尔配置状态，不泄露任何密钥。"""
    db.execute(text("SELECT 1"))
    return {
        "status": "ok",
        "app": settings.app_name,
        "database": "connected",
        "llm_configured": bool(settings.llm_api_key),
        "garmin_personal_api_configured": bool(settings.garmin_personal_api_key),
    }
