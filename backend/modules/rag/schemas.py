from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    cau_hoi: str
    ma_dn: str | None = None
    ky: int | None = None
    k: int | None = Field(5, ge=1, le=20)


class Citation(BaseModel):
    chunk_id: str
    ma_dn: str
    ky: int
    trang_bat_dau: int
    trang_ket_thuc: int
    muc: str
    cac_muc: str = ""
    tep: str
    diem_tin_cay: float


class ChatResponse(BaseModel):
    cau_hoi: str
    tra_loi: str
    trich_dan: list[Citation]
    so_lieu_su_dung: list[dict[str, Any]]
    gia_dinh: list[str]
    da_kiem_so: bool | None = None
    canh_bao_so: list[str]
    llm_ok: bool | None = None
    can_lam_ro: str | None = None


class VectorStats(BaseModel):
    ton_tai: bool
    tong: int | None = None
    mo_hinh: str | None = None
    theo_dn_ky: dict[str, int] = {}
    theo_loai: dict[str, int] = {}
