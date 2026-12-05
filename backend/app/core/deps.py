from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlalchemy.orm import Session

from app.config import settings
from app.core.security import decode_access_token
from app.database import get_db
from app.models.user import User

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """
    强制身份认证与数据所有权入口：
    所有个人数据接口必须通过 JWT 获取 current_user，禁止仅凭前端传入的 user_id 操作。
    """
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="缺少身份认证凭据，请先登录",
        )

    try:
        payload = decode_access_token(credentials.credentials)
        user_id = payload.get("sub")
        if not user_id:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="无效的身份令牌",
            )
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="身份令牌已过期或无效",
        ) from exc

    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="用户不存在或已注销",
        )
    return user


def require_developer_user(current_user: User = Depends(get_current_user)) -> User:
    """
    Garmin Personal API 仅限项目开发者本人数据使用，严禁对普通多用户开放。
    """
    developer_id = settings.garmin_personal_developer_user_id
    if (
        not developer_id
        or current_user.id != developer_id
        or not current_user.is_developer
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="该接口仅限项目开发者本人授权使用",
        )
    return current_user
