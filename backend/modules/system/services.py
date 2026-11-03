"""Kiểm tra sức khỏe hệ thống: LLM và các bảng kết quả của pipeline."""
from __future__ import annotations

from core.base import BaseService
from core.database.repository import DataRepository
from core.llm import LLMClient


class HealthService(BaseService):
    def __init__(self, kho: DataRepository, llm: LLMClient) -> None:
        super().__init__()
        self._kho, self._llm = kho, llm

    def kiem_tra(self) -> dict:
        llm = self._llm.kiem_tra()
        du_lieu = {"items": self._kho.co_tep("financial_items.csv"), "ratios": self._kho.co_tep("ratios.csv"),
                   "can_doi": self._kho.co_tep("co_can_doi.csv")}
        ok = llm["san_sang"] and llm["co_mo_hinh"] and all(du_lieu.values())
        return {"trang_thai": "ok" if ok else "suy_giam", "llm": llm, "du_lieu": du_lieu}
