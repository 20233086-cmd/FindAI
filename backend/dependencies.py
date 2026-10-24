"""Các hàm phụ thuộc dùng chung cho API (thư mục dữ liệu, đọc bảng kết quả, lọc, đổi sang JSON)."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
from fastapi import HTTPException

from core.config import PROCESSED_DIR


def lay_thu_muc_xu_ly() -> Path:
    """Thư mục chứa kết quả đã xử lý (data/processed). Có thể ghi đè khi kiểm thử bằng dependency_overrides."""
    return PROCESSED_DIR


def doc_bang_csv(thu_muc: Path, ten_tep: str) -> pd.DataFrame:
    """Đọc một bảng kết quả CSV; chưa có tệp thì trả về lỗi 404 kèm hướng dẫn chạy pipeline."""
    duong = Path(thu_muc) / ten_tep
    if not duong.exists():
        raise HTTPException(status_code=404, detail=f"Chưa có {ten_tep}. Hãy chạy pipeline trước: python cli.py chay-het")
    return pd.read_csv(duong, dtype={"ma_dn": str, "ky": str, "ma_so": str})


def loc_bang(df: pd.DataFrame, **dieu_kien: str | None) -> pd.DataFrame:
    """Lọc bảng theo các cột có giá trị (bỏ qua điều kiện None)."""
    for cot, gia_tri in dieu_kien.items():
        if gia_tri:
            df = df[df[cot].astype(str) == gia_tri]
    return df


def sang_json(df: pd.DataFrame) -> list[dict]:
    """Đổi DataFrame thành danh sách dict để trả về JSON (NaN thành null)."""
    return json.loads(df.to_json(orient="records", force_ascii=False))

