"""API DuPont, phân tích ngang/dọc và đối sánh ngành."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from core.database.repository import DataRepository
from core.dependencies import Dependencies
from modules.analysis.schemas import BenchmarkResponse, DuPontResponse, StructureResponse, TrendRow
from modules.analysis.services import BenchmarkAnalyzer, DuPontAnalyzer, StructureAnalyzer, TrendAnalyzer

router = APIRouter(prefix="/analysis", tags=["analysis"])


@router.get("/dupont", response_model=DuPontResponse)
def dupont(ma_dn: str, ky: int, kho: DataRepository = Depends(Dependencies.kho_du_lieu)) -> dict:
    """Phân rã ROE và nhân tố chi phối thay đổi so với năm trước."""
    return DuPontAnalyzer(kho).analyze(ma_dn, ky)


@router.get("/trend", response_model=list[TrendRow])
def trend(ma_dn: str, ky: int, bao_cao: str = Query("BS"), kho: DataRepository = Depends(Dependencies.kho_du_lieu)) -> list[dict]:
    """Phân tích ngang: biến động từng chỉ tiêu so với năm trước."""
    return TrendAnalyzer(kho).analyze(ma_dn, ky, bao_cao=bao_cao)


@router.get("/structure", response_model=StructureResponse)
def structure(ma_dn: str, ky: int, bao_cao: str = Query("BS"),
              kho: DataRepository = Depends(Dependencies.kho_du_lieu)) -> dict:
    """Phân tích dọc: tỷ trọng từng khoản mục."""
    return StructureAnalyzer(kho).analyze(ma_dn, ky, bao_cao=bao_cao)


@router.get("/benchmark", response_model=BenchmarkResponse)
def benchmark(ma_dn: str, ky: int, peers: str | None = Query(None, description="VNM,FPT"),
              kho: DataRepository = Depends(Dependencies.kho_du_lieu)) -> dict:
    """Đối sánh chỉ số với đối thủ do người dùng chọn (bỏ trống = mọi doanh nghiệp còn lại)."""
    return BenchmarkAnalyzer(kho).analyze(ma_dn, ky, peers=[p for p in (peers or "").split(",") if p.strip()])
