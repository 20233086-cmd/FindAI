"""Kiểu dữ liệu API của module validate."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class ConsistencyRow(BaseModel):
    ma_dn: str
    ky: str
    pham_vi: str
    quy_tac: str
    chi_tieu: str
    gia_tri_a: float | None = None
    gia_tri_b: float | None = None
    chenh_lech: float | None = None
    dung_sai: float | None = None
    ket_qua: Literal["dat", "lech", "thieu_du_lieu"]
