"""API kiểm tra cân đối / mâu thuẫn dữ liệu."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from core.database.repository import DataRepository
from core.dependencies import Dependencies
from modules.validate.schemas import ConsistencyRow
from modules.validate.services import ConsistencyQuery

router = APIRouter(prefix="/validate", tags=["validate"])


@router.get("/can-doi", response_model=list[ConsistencyRow])
def can_doi(ma_dn: str | None = Query(None), ky: str | None = Query(None), ket_qua: str | None = Query(None),
            kho: DataRepository = Depends(Dependencies.kho_du_lieu)) -> list[dict]:
    """Kết quả kiểm tra cân đối giữa BCĐKT, KQKD và lưu chuyển tiền tệ (lọc theo doanh nghiệp, kỳ, kết quả)."""
    return ConsistencyQuery(kho).liet_ke(ma_dn, ky, ket_qua)
