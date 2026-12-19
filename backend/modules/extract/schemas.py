"""Kiểu dữ liệu vào/ra của module extract."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, Field


@dataclass
class FileInfo:
    """Thông tin định danh của một tệp báo cáo."""
    ma_dn: str
    ky: str
    pham_vi: str
    loai: str = "bctc"

    def as_dict(self) -> dict:
        return {"ma_dn": self.ma_dn, "ky": self.ky, "pham_vi": self.pham_vi, "loai": self.loai}


@dataclass
class PageResult:
    """Kết quả đọc của một tệp: các trang và các lỗi."""
    trang: list[dict] = field(default_factory=list)
    loi: list[dict] = field(default_factory=list)


class UploadResponse(BaseModel):
    ten_tep: str
    dinh_dang: Literal["pdf", "excel"]
    kich_thuoc: int
    ma_dn: str
    ky: str
    pham_vi: str


class FileItem(BaseModel):
    ten_tep: str
    ma_dn: str
    ky: str
    pham_vi: str
    dinh_dang: str
    kich_thuoc: int = Field(0, description="byte")
