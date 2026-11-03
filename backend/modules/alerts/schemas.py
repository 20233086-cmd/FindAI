from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel


class AlertItem(BaseModel):
    quy_tac: str
    muc_do: Literal["HIGH", "MEDIUM", "INFO"]
    gia_tri: str
    nguon: str
    mo_ta: str


class AlertsResponse(BaseModel):
    ma_dn: str
    ky: int
    canh_bao: list[AlertItem]
    dau_vao: dict[str, Any]
