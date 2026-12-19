"""Định dạng số kiểu Việt Nam (1.234.567,89) dùng cho câu trả lời, tóm tắt, cảnh báo."""
from __future__ import annotations


class VnFormatter:
    """Định dạng số/tiền/tỷ lệ kiểu Việt Nam; LLM chỉ việc chép, không phải tự quy đổi."""

    @staticmethod
    def so(v: float, so_le: int = 0) -> str:
        return f"{v:,.{so_le}f}".replace(",", "§").replace(".", ",").replace("§", ".")

    @classmethod
    def tien(cls, v: float) -> str:
        """'62.848.794.351.367 đồng (62.848,79 tỷ đồng)'."""
        return f"{cls.so(v)} đồng ({cls.so(v / 1e9, 2)} tỷ đồng)"

    @classmethod
    def ty_dong(cls, v: float, so_le: int = 1) -> str:
        return f"{cls.so(v / 1e9, so_le)} tỷ VND"
