"""Hàm tiện ích dùng chung: bỏ dấu tiếng Việt, đọc/ghi jsonl và csv."""
from __future__ import annotations

import json
import logging
import unicodedata
from pathlib import Path
from typing import Iterable

import pandas as pd

log = logging.getLogger("finai")


def bo_dau(chuoi: str) -> str:
    """Bỏ dấu tiếng Việt và đưa về chữ thường (dùng để so khớp tiêu đề, từ khóa)."""
    chuoi = (chuoi or "").replace("đ", "d").replace("Đ", "D")
    chuoi = unicodedata.normalize("NFD", chuoi)
    chuoi = "".join(c for c in chuoi if unicodedata.category(c) != "Mn")
    return chuoi.lower()


def ghi_jsonl(duong_dan: Path, cac_dong: Iterable[dict]) -> int:
    """Ghi danh sách dict ra tệp .jsonl (mỗi dòng một đối tượng JSON). Trả về số dòng đã ghi."""
    duong_dan.parent.mkdir(parents=True, exist_ok=True)
    so_dong = 0
    with duong_dan.open("w", encoding="utf-8") as f:
        for dong in cac_dong:
            f.write(json.dumps(dong, ensure_ascii=False) + "\n")
            so_dong += 1
    return so_dong


def doc_jsonl(duong_dan: Path) -> list[dict]:
    """Đọc tệp .jsonl thành danh sách dict (bỏ qua dòng trống)."""
    ket_qua = []
    with Path(duong_dan).open("r", encoding="utf-8") as f:
        for dong in f:
            dong = dong.strip()
            if dong:
                ket_qua.append(json.loads(dong))
    return ket_qua


def ghi_csv(duong_dan: Path, df: pd.DataFrame, cot: list[str] | None = None) -> None:
    """Ghi DataFrame ra CSV (UTF-8 có BOM để Excel mở không lỗi font tiếng Việt)."""
    duong_dan.parent.mkdir(parents=True, exist_ok=True)
    if cot is not None:
        df = df.reindex(columns=cot)
    df.to_csv(duong_dan, index=False, encoding="utf-8-sig")

