"""Phụ thuộc dùng chung cho các router (thư mục dữ liệu, kho dữ liệu, LLM)."""
from __future__ import annotations

from pathlib import Path

from fastapi import Depends

from core.config import PROCESSED_DIR
from core.database.repository import DataRepository, RepositoryFactory
from core.llm import LLMClient, OllamaLLM


def _thu_muc_xu_ly() -> Path:
    """Thư mục chứa kết quả đã xử lý (data/processed)."""
    return PROCESSED_DIR


class Dependencies:
    """Gom các hàm dependency; kiểm thử ghi đè bằng app.dependency_overrides[Dependencies.thu_muc_xu_ly]."""

    _llm: LLMClient | None = None

    thu_muc_xu_ly = staticmethod(_thu_muc_xu_ly)

    @staticmethod
    def kho_du_lieu(thu_muc: Path = Depends(_thu_muc_xu_ly)) -> DataRepository:
        return RepositoryFactory.create(thu_muc)

    @classmethod
    def llm(cls) -> LLMClient:
        if cls._llm is None:
            cls._llm = OllamaLLM()
        return cls._llm
