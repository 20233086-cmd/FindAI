"""Hệ thống lỗi nghiệp vụ dùng chung (kế thừa từ một gốc để API bắt gọn một chỗ)."""
from __future__ import annotations


class FinAIError(Exception):
    """Lỗi gốc của ứng dụng; mọi lỗi nghiệp vụ kế thừa lớp này."""
    status_code = 400

    def __init__(self, thong_bao: str, chi_tiet=None):
        super().__init__(thong_bao)
        self.thong_bao = thong_bao
        self.chi_tiet = chi_tiet if chi_tiet is not None else thong_bao


class DataNotReadyError(FinAIError, FileNotFoundError):
    """Chưa có bảng kết quả của pipeline (chưa chạy extract/clean/validate)."""
    status_code = 404


class InvalidInputError(FinAIError):
    """Tham số đầu vào không hợp lệ."""
    status_code = 422


class MissingBaseDataError(InvalidInputError):
    """Thiếu dữ liệu cơ sở để mô phỏng; chi_tiet mang danh sách chỉ tiêu thiếu."""


class ConflictError(FinAIError):
    """Thao tác xung đột trạng thái hiện tại (vd pipeline đang chạy)."""
    status_code = 409


class LLMError(FinAIError):
    """Không gọi được LLM hoặc LLM trả lỗi."""
    status_code = 502
