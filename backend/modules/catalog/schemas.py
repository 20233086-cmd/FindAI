"""Kiểu dữ liệu API danh mục / chỉ tiêu / chỉ số."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class ItemRow(BaseModel):
    ma_dn: str
    ky: str
    pham_vi: str | None = None
    bao_cao: str
    ma_so: str
    ten_chi_tieu: str | None = None
    gia_tri_goc: Any = None
    gia_tri_chuan: float | None = None
    don_vi: str | None = None
    tep: str | None = None
    trang: float | None = None
    do_tin_cay: float | None = None
    co_loi: bool | None = None
    ly_do_sua: str | None = None


class RatioRow(BaseModel):
    ma_dn: str
    ky: str
    pham_vi: str | None = None
    ten_chi_so: str
    gia_tri: float | None = None
    don_vi: str | None = None
    trang_thai: str | None = None
    ma_cong_thuc: str | None = None
    nguon_dau_vao: str | None = None
    ghi_chu: str | None = None
