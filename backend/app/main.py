from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import auth, coaching, demo, garmin, healthz, interests, me, reports, status
from app.config import settings


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.app_name,
        version="0.2.0",
        description="MindMate — 面向大学生的 AI 身心健康与生活成长伙伴",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    api_prefix = "/api/v1"
    app.include_router(healthz.router, prefix=api_prefix)
    app.include_router(auth.router, prefix=api_prefix)
    app.include_router(me.router, prefix=api_prefix)
    app.include_router(garmin.router, prefix=api_prefix)
    app.include_router(status.router, prefix=api_prefix)
    app.include_router(coaching.router, prefix=api_prefix)
    app.include_router(interests.router, prefix=api_prefix)
    app.include_router(reports.router, prefix=api_prefix)
    app.include_router(demo.router, prefix=api_prefix)

    return app


app = create_app()
