from __future__ import annotations

from fastapi import APIRouter, Depends

from core.database.repository import DataRepository
from core.dependencies import Dependencies
from core.llm import LLMClient
from modules.system.schemas import HealthResponse
from modules.system.services import HealthService

router = APIRouter(tags=["system"])


@router.get("/health", response_model=HealthResponse)
def health(kho: DataRepository = Depends(Dependencies.kho_du_lieu), llm: LLMClient = Depends(Dependencies.llm)) -> dict:
    """Trạng thái API, LLM và dữ liệu."""
    return HealthService(kho, llm).kiem_tra()
