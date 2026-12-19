"""Danh mục doanh nghiệp/năm, chỉ tiêu BCTC và bộ chỉ số đã tính."""
from __future__ import annotations

import json

import pandas as pd

from core.base import BaseService
from core.database.repository import DataRepository


class CatalogService(BaseService):
    """Truy vấn chỉ-đọc kết quả pipeline cho giao diện."""

    def __init__(self, kho: DataRepository) -> None:
        super().__init__()
        self._kho = kho

    @staticmethod
    def _sang_json(df: pd.DataFrame) -> list[dict]:
        return json.loads(df.to_json(orient="records", force_ascii=False))

    @staticmethod
    def _loc(df: pd.DataFrame, **dieu_kien: str | None) -> pd.DataFrame:
        for cot, gia_tri in dieu_kien.items():
            if gia_tri:
                df = df[df[cot].astype(str) == str(gia_tri)]
        return df

    def danh_muc(self) -> dict[str, list[int]]:
        return self._kho.danh_muc()

    def items(self, ma_dn: str | None, ky: str | None, bao_cao: str | None) -> list[dict]:
        df = self._kho.items_tho()
        df["ma_dn"] = df["ma_dn"].astype(str).str.upper()
        df["ky"] = df["ky"].astype(str).str.replace(r"\.0$", "", regex=True)
        return self._sang_json(self._loc(df, ma_dn=ma_dn.upper() if ma_dn else None, ky=ky, bao_cao=bao_cao))

    def ratios(self, ma_dn: str | None, ky: str | None, pham_vi: str | None) -> list[dict]:
        return self._sang_json(self._loc(self._kho.ratios(), ma_dn=ma_dn.upper() if ma_dn else None, ky=ky,
                                         pham_vi=pham_vi))
