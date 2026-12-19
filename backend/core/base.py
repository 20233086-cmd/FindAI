"""Lớp cơ sở trừu tượng cho toàn bộ backend (kế thừa + đa hình).

  BaseService      : mọi service có logger riêng theo tên lớp.
  PipelineStep     : một bước của pipeline dữ liệu (extract, clean, validate); lớp con chỉ cài đặt execute().
  Analyzer         : bộ phân tích đọc số liệu từ repository; lớp con cài đặt analyze().
"""
from __future__ import annotations

import logging
import time
from abc import ABC, abstractmethod
from typing import Any, ClassVar

from core.database.repository import DataRepository


class BaseService(ABC):
    """Gốc của mọi service. Giữ logger ở thuộc tính được bảo vệ, bên ngoài truy cập qua thuộc tính chỉ đọc."""

    def __init__(self) -> None:
        self._log = logging.getLogger(f"finai.{type(self).__name__}")

    @property
    def log(self) -> logging.Logger:
        return self._log


class PipelineStep(BaseService):
    """Template Method: run() lo ghi log + đo thời gian, execute() là phần riêng của từng bước."""

    ten_buoc: ClassVar[str] = "buoc"

    @abstractmethod
    def execute(self, **tham_so: Any) -> dict:
        """Thực hiện bước và trả về thống kê ngắn (dict)."""

    def run(self, **tham_so: Any) -> dict:
        bat_dau = time.perf_counter()
        self.log.info("Bắt đầu bước %s", self.ten_buoc)
        ket_qua = self.execute(**tham_so)
        self.log.info("Xong bước %s sau %.1fs", self.ten_buoc, time.perf_counter() - bat_dau)
        return ket_qua


class Analyzer(BaseService):
    """Bộ phân tích dùng chung một repository; mỗi lớp con trả về kết quả phân tích của riêng nó (đa hình)."""

    def __init__(self, kho: DataRepository) -> None:
        super().__init__()
        self._kho = kho

    @property
    def kho(self) -> DataRepository:
        return self._kho

    @abstractmethod
    def analyze(self, ma_dn: str, ky: int, **tuy_chon: Any) -> Any:
        """Phân tích một doanh nghiệp ở một kỳ."""
