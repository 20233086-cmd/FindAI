from __future__ import annotations

from fastapi import APIRouter, Depends

from core.database.repository import DataRepository
from core.dependencies import Dependencies
from modules.risk.schemas import RiskScoresResponse
from modules.risk.services import RiskScoringService

router = APIRouter(prefix="/risk", tags=["risk"])


@router.get("/scores", response_model=RiskScoresResponse)
def scores(ma_dn: str, ky: int, kho: DataRepository = Depends(Dependencies.kho_du_lieu)) -> dict:
    """Altman Z''-Score (nguy cơ phá sản) và Beneish M-Score (nguy cơ thao túng kế toán)."""
    return RiskScoringService(kho).cham_diem(ma_dn, ky)
