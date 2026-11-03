from __future__ import annotations

from pydantic import BaseModel


class RunRequest(BaseModel):
    dap_an: str | None = None


class RunResponse(BaseModel):
    trang_thai: str
    bat_dau: str


class StatusResponse(BaseModel):
    trang_thai: str
    buoc_hien_tai: str | None = None
    bat_dau: str | None = None
    ket_thuc: str | None = None
    thong_ke: dict = {}
    loi: str | None = None
