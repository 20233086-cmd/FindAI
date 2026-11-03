from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ScenarioRequest(BaseModel):
    ma_dn: str
    ky: int
    delta_interest: float = Field(0.0, ge=-20, le=20, description="điểm % thay đổi lãi suất")
    delta_material: float = Field(0.0, ge=-100, le=100, description="% biến động giá nguyên vật liệu")
    delta_fx: float = Field(0.0, ge=-100, le=100, description="% biến động tỷ giá USD/VND")
    ty_trong_nvl: float = Field(1.0, ge=0.0, le=1.0, description="tỷ trọng nguyên vật liệu trong giá vốn")
    vi_the_ngoai_te_rong: float = Field(0.0, description="nợ ngoại tệ ròng, tỷ VND (dương = nợ ròng)")
    tax_rate: float | None = Field(None, ge=0.0, le=0.5)
    ghi_de: dict[str, float] = Field(default_factory=dict, description="nhập tay các giá trị cơ sở còn thiếu (tỷ VND)")


class BaseDataResponse(BaseModel):
    base_data: dict[str, float | None]
    thieu: list[str]
    suy_ra: list[str]
    nguon: str


class ScenarioResponse(BaseModel):
    ma_dn: str
    ky: int
    base_data: dict[str, float | None]
    suy_ra: list[str]
    nhap_tay: list[str]
    ket_qua: dict[str, Any]
