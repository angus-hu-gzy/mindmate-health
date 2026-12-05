import logging

from fastapi import HTTPException, status
import httpx

from app.config import settings

logger = logging.getLogger(__name__)


def fetch_personal_bearer_token() -> dict:
    """
    仅限项目开发者本人的 Garmin Connect Personal API 令牌交换。
    依据 Garmin Connect Personal API 文档：
    POST {base_url}/personalapitoken-service/personal-api/personal-api-key/token
    Header: Authorization: ApiKey <key>
    """
    if not settings.garmin_personal_api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="未配置开发者 GARMIN_PERSONAL_API_KEY，请先使用 Garmin 文件导入",
        )

    url = (
        settings.garmin_personal_api_base_url.rstrip("/")
        + "/personalapitoken-service/personal-api/personal-api-key/token"
    )
    try:
        resp = httpx.post(
            url,
            headers={"Authorization": f"ApiKey {settings.garmin_personal_api_key}"},
            timeout=15.0,
        )
        resp.raise_for_status()
        return resp.json()
    except httpx.HTTPError as exc:
        # Do not log the request object or exception text: both may carry
        # authentication context depending on the HTTP client/version.
        logger.warning("Garmin Personal API token request failed (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Garmin Personal API 令牌请求失败，请稍后重试",
        ) from exc
