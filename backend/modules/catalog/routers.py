"""API danh mục, chỉ tiêu, chỉ số."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from core.database.repository import DataRepository
from core.dependencies import Dependencies
from modules.catalog.schemas import ItemRow, RatioRow
from modules.catalog.services import CatalogService

router = APIRouter(tags=["catalog"])


def _dich_vu(kho: DataRepository = Depends(Dependencies.kho_du_lieu)) -> CatalogService:
    return CatalogService(kho)


@router.get("/danh-muc")
def danh_muc(dv: CatalogService = Depends(_dich_vu)) -> dict[str, list[int]]:
    """{ma_dn: [các năm có dữ liệu]} để giao diện dựng ô chọn doanh nghiệp/năm."""
    return dv.danh_muc()


@router.get("/items", response_model=list[ItemRow])
def items(ma_dn: str | None = Query(None), ky: str | None = Query(None), bao_cao: str | None = Query(None),
          dv: CatalogService = Depends(_dich_vu)) -> list[dict]:
    """Chỉ tiêu BCTC đã chuẩn hóa (BS | IS | CF)."""
    return dv.items(ma_dn, ky, bao_cao)


@router.get("/ratios", response_model=list[RatioRow])
def ratios(ma_dn: str | None = Query(None), ky: str | None = Query(None), pham_vi: str | None = Query(None),
           dv: CatalogService = Depends(_dich_vu)) -> list[dict]:
    """Bộ chỉ số tài chính (dạng dài)."""
    return dv.ratios(ma_dn, ky, pham_vi)
