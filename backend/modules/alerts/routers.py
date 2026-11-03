from __future__ import annotations

from fastapi import APIRouter, Depends

from core.database.repository import DataRepository
from core.dependencies import Dependencies
from modules.alerts.schemas import AlertsResponse
from modules.alerts.services import AlertService

router = APIRouter(prefix="/alerts", tags=["alerts"])


@router.get("", response_model=AlertsResponse)
def canh_bao(ma_dn: str, ky: int, kho: DataRepository = Depends(Dependencies.kho_du_lieu)) -> dict:
    """Cảnh báo sớm: dòng tiền, phải thu/tồn kho, thanh khoản, đòn bẩy, chất lượng lợi nhuận và dữ liệu."""
    return AlertService(kho).canh_bao_cho(ma_dn, ky)
