from __future__ import annotations

from pydantic import BaseModel


class LlmStatus(BaseModel):
    san_sang: bool
    co_mo_hinh: bool
    mo_hinh: str
    loi: str = ""


class DataStatus(BaseModel):
    items: bool
    ratios: bool
    can_doi: bool


class HealthResponse(BaseModel):
    trang_thai: str
    llm: LlmStatus
    du_lieu: DataStatus
