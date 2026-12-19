from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class StandardInfo(BaseModel):
    ma: str
    ten: str
    muc_do_ho_tro: Literal["day_du", "khung"]
    ghi_chu: str


class NormalizeRequest(BaseModel):
    chuan_muc: Literal["VAS", "IFRS", "US_GAAP"] = "VAS"
    bao_cao: Literal["BS", "IS", "CF"]
    nhan: str
    ma_so: str | None = None


class NormalizeResponse(BaseModel):
    chuan_muc: str
    nhan: str
    ma_chuan: str | None = None
    ten_chuan: str | None = None
    do_tin_cay: float
    cach_khop: str
    ghi_chu: str = ""
