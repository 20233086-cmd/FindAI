from __future__ import annotations

from fastapi import APIRouter, Depends

from core.database.repository import DataRepository
from core.dependencies import Dependencies
from modules.scenario.schemas import BaseDataResponse, ScenarioRequest, ScenarioResponse
from modules.scenario.services import ScenarioInput, ScenarioService

router = APIRouter(prefix="/scenario", tags=["scenario"])


@router.get("/base", response_model=BaseDataResponse)
def co_so(ma_dn: str, ky: int, kho: DataRepository = Depends(Dependencies.kho_du_lieu)) -> dict:
    """Dữ liệu cơ sở (tỷ đồng) dùng cho mô phỏng."""
    return ScenarioService(kho).co_so(ma_dn, ky)


@router.post("", response_model=ScenarioResponse)
def mo_phong(req: ScenarioRequest, kho: DataRepository = Depends(Dependencies.kho_du_lieu)) -> dict:
    """Mô phỏng độ nhạy 3 biến. Thiếu dữ liệu cơ sở -> 422 kèm danh sách chỉ tiêu thiếu."""
    p = ScenarioInput(req.delta_interest, req.delta_material, req.delta_fx, req.ty_trong_nvl, req.vi_the_ngoai_te_rong)
    return ScenarioService(kho).mo_phong(req.ma_dn, req.ky, p, req.tax_rate, req.ghi_de)
