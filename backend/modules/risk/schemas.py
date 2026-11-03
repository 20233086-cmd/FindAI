from __future__ import annotations

from pydantic import BaseModel


class ScoreComponent(BaseModel):
    ma: str
    ten: str | None = None
    gia_tri: float | None = None
    he_so: float | None = None


class AltmanResult(BaseModel):
    mo_hinh: str
    z: float | None = None
    vung: str | None = None
    thanh_phan: list[ScoreComponent] = []
    thieu: list[str] = []
    ghi_chu: str = ""


class BeneishIndex(BaseModel):
    ma: str
    gia_tri: float | None = None


class BeneishResult(BaseModel):
    m: float | None = None
    nguong: float = -1.78
    ket_luan: str | None = None
    chi_so: list[BeneishIndex] = []
    thieu: list[str] = []
    ghi_chu: str = ""


class RiskScoresResponse(BaseModel):
    ma_dn: str
    ky: int
    altman: AltmanResult
    beneish: BeneishResult
