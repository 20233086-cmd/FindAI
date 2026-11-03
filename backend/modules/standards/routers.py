from __future__ import annotations

from fastapi import APIRouter

from modules.standards.schemas import NormalizeRequest, NormalizeResponse, StandardInfo
from modules.standards.services import StandardRegistry

router = APIRouter(prefix="/standards", tags=["standards"])
_registry = StandardRegistry()


@router.get("", response_model=list[StandardInfo])
def danh_sach() -> list[dict]:
    """Các chuẩn mực kế toán: VAS (đầy đủ), IFRS và US GAAP (khung)."""
    return _registry.danh_sach()


@router.post("/normalize", response_model=NormalizeResponse)
def chuan_hoa(body: NormalizeRequest) -> dict:
    """Đưa nhãn chỉ tiêu về mã chuẩn nội bộ."""
    return _registry.chuan_hoa(body.chuan_muc, body.bao_cao, body.nhan, body.ma_so)
