"""Tiện ích dùng chung, gom thành lớp: xử lý chữ tiếng Việt, mã chỉ tiêu, đọc/ghi tệp bảng."""
from __future__ import annotations

import json
import logging
import unicodedata
from pathlib import Path
from typing import Iterable

import pandas as pd

log = logging.getLogger("finai")


class VietnameseText:
    """Xử lý chữ tiếng Việt: bỏ dấu, chuẩn hóa để so khớp."""

    @staticmethod
    def bo_dau(chuoi: str | None) -> str:
        """Bỏ dấu tiếng Việt và đưa về chữ thường (dùng để so khớp tiêu đề, từ khóa)."""
        chuoi = (chuoi or "").replace("đ", "d").replace("Đ", "D")
        chuoi = unicodedata.normalize("NFD", chuoi)
        chuoi = "".join(c for c in chuoi if unicodedata.category(c) != "Mn")
        return chuoi.lower()

    @classmethod
    def bo_dau_an_toan(cls, gia_tri) -> str:
        """Như bo_dau nhưng chịu được None/NaN/số (dữ liệu từ DataFrame)."""
        if gia_tri is None or (not isinstance(gia_tri, str) and pd.isna(gia_tri)):
            return ""
        return cls.bo_dau(str(gia_tri))


class AccountCode:
    """Mã số chỉ tiêu BCTC: chuẩn hóa MỘT cách cho mọi nơi ('01' -> '1', '421a' giữ nguyên)."""

    @staticmethod
    def chuan(ma) -> str:
        s = str(ma).strip()
        if s.endswith(".0"):
            s = s[:-2]
        return (s.lstrip("0") or "0") if s.isdigit() else s


class TableIO:
    """Đọc/ghi tệp trung gian: .jsonl (từng dòng một đối tượng) và .csv UTF-8 có BOM (Excel mở không lỗi font)."""

    @staticmethod
    def ghi_jsonl(duong_dan: Path, cac_dong: Iterable[dict]) -> int:
        """Ghi danh sách dict ra tệp .jsonl. Trả về số dòng đã ghi."""
        duong_dan = Path(duong_dan)
        duong_dan.parent.mkdir(parents=True, exist_ok=True)
        so_dong = 0
        with duong_dan.open("w", encoding="utf-8") as f:
            for dong in cac_dong:
                f.write(json.dumps(dong, ensure_ascii=False) + "\n")
                so_dong += 1
        return so_dong

    @staticmethod
    def doc_jsonl(duong_dan: Path) -> list[dict]:
        """Đọc tệp .jsonl thành danh sách dict (bỏ qua dòng trống)."""
        ket_qua = []
        with Path(duong_dan).open("r", encoding="utf-8") as f:
            for dong in f:
                dong = dong.strip()
                if dong:
                    ket_qua.append(json.loads(dong))
        return ket_qua

    @staticmethod
    def ghi_csv(duong_dan: Path, df: pd.DataFrame, cot: list[str] | None = None) -> None:
        """Ghi DataFrame ra CSV (UTF-8 có BOM)."""
        duong_dan = Path(duong_dan)
        duong_dan.parent.mkdir(parents=True, exist_ok=True)
        if cot is not None:
            df = df.reindex(columns=cot)
        df.to_csv(duong_dan, index=False, encoding="utf-8-sig")
