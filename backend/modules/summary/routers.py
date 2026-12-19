from __future__ import annotations

from fastapi import APIRouter, Depends

from core.database.repository import DataRepository
from core.dependencies import Dependencies
from core.llm import LLMClient
from modules.alerts.services import AlertService
from modules.summary.schemas import SummaryResponse
from modules.summary.services import ExecutiveSummaryService, LlmRewriter

router = APIRouter(prefix="/summary", tags=["summary"])


@router.get("", response_model=SummaryResponse)
def tom_tat(ma_dn: str, ky: int, dung_llm: bool = False, kho: DataRepository = Depends(Dependencies.kho_du_lieu),
            llm: LLMClient = Depends(Dependencies.llm)) -> dict:
    """Tóm tắt điều hành một trang; mọi con số được kiểm với dữ liệu nguồn (audit gate)."""
    canh_bao = AlertService(kho).canh_bao_cho(ma_dn, ky)["canh_bao"]
    return ExecutiveSummaryService(kho).tom_tat(ma_dn, ky, alerts=canh_bao, viet_lai=LlmRewriter(llm) if dung_llm else None)
