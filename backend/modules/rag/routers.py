from __future__ import annotations

from fastapi import APIRouter, Depends

from core.database.repository import DataRepository
from core.dependencies import Dependencies
from core.exceptions import InvalidInputError
from core.llm import LLMClient
from modules.rag.schemas import ChatRequest, ChatResponse, VectorStats
from modules.rag.services import RagChatbot, VectorStore

router = APIRouter(prefix="/rag", tags=["rag"])


@router.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest, kho: DataRepository = Depends(Dependencies.kho_du_lieu),
         llm: LLMClient = Depends(Dependencies.llm)) -> dict:
    """Hỏi đáp tiếng Việt: số liệu có cấu trúc + thuyết minh, có trích dẫn và kiểm tra số."""
    if not req.cau_hoi.strip():
        raise InvalidInputError("Câu hỏi không được để trống")
    return RagChatbot(kho, llm).hoi_dap(req.cau_hoi, req.ma_dn, req.ky, req.k or 5)


@router.get("/stats", response_model=VectorStats)
def stats() -> dict:
    """Thống kê kho vector thuyết minh."""
    return VectorStore().thong_ke()
