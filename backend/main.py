"""
Khởi tạo ứng dụng FastAPI. CHỈ gắn router; KHÔNG khai báo API tại đây (mỗi API nằm trong modules/<tên>/routers.py).

Chạy:  uvicorn main:app --reload --port 8000
"""
from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from core.config import CORS_ORIGINS
from core.exceptions import FinAIError
from modules.alerts.routers import router as alerts_router
from modules.analysis.routers import router as analysis_router
from modules.catalog.routers import router as catalog_router
from modules.extract.routers import router as extract_router
from modules.pipeline.routers import router as pipeline_router
from modules.rag.routers import router as rag_router
from modules.risk.routers import router as risk_router
from modules.scenario.routers import router as scenario_router
from modules.standards.routers import router as standards_router
from modules.summary.routers import router as summary_router
from modules.system.routers import router as system_router
from modules.validate.routers import router as validate_router

API_PREFIX = "/api/v1"


class AppFactory:
    """Dựng ứng dụng: middleware, bộ xử lý lỗi thống nhất, danh sách router."""

    ROUTERS = (system_router, catalog_router, standards_router, extract_router, pipeline_router, validate_router,
               analysis_router, risk_router, alerts_router, scenario_router, summary_router, rag_router)

    @classmethod
    def create(cls) -> FastAPI:
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
        app = FastAPI(title="FinAI - Trợ lý phân tích tài chính", version="1.0.0")
        app.add_middleware(CORSMiddleware, allow_origins=CORS_ORIGINS, allow_methods=["*"], allow_headers=["*"])
        app.add_exception_handler(FinAIError, cls._xu_ly_loi)
        for r in cls.ROUTERS:
            app.include_router(r, prefix=API_PREFIX)
        return app

    @staticmethod
    async def _xu_ly_loi(_: Request, loi: FinAIError) -> JSONResponse:
        return JSONResponse(status_code=loi.status_code, content={"detail": loi.chi_tiet})


app = AppFactory.create()
