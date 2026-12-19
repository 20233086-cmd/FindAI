"""Kiểu dữ liệu của module clean (bước xử lý nội bộ, không có API riêng)."""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass
class CleanResult:
    """Kết quả dựng financial_items: bảng chính, nhật ký sửa và các dòng chưa ánh xạ được."""
    items: pd.DataFrame
    nhat_ky: pd.DataFrame
    chua_anh_xa: pd.DataFrame
