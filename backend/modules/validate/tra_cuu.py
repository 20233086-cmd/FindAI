"""Đọc financial_items.csv và dựng từ điển tra cứu giá trị."""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from core.config import DUNG_SAI_CO_SO
from modules.extract.extractor import nam_bao_cao

# ---- C1. Tra cứu giá trị từ financial_items ----------------------------------

def doc_items(duong_dan: Path) -> pd.DataFrame:
    """Đọc financial_items.csv và ép kiểu: mã số là chuỗi, giá trị chuẩn là số, cờ lỗi là True/False."""
    df = pd.read_csv(duong_dan, dtype={"ma_so": str, "ky": str, "ma_dn": str})
    df["gia_tri_chuan"] = pd.to_numeric(df["gia_tri_chuan"], errors="coerce")
    df["co_loi"] = df["co_loi"].astype(str).str.lower().isin(["true", "1"])
    df["ly_do_sua"] = df["ly_do_sua"].fillna("")
    return df


def _khoa_ma_so(gia_tri) -> str:
    """Chuẩn hóa mã số đọc từ file/Excel về dạng chuỗi không có đuôi .0"""
    if pd.isna(gia_tri):
        return ""
    s = str(gia_tri).strip()
    if s.endswith('.0'):
        s = s[:-2]
    # Chuẩn hóa về dạng không có 0 thừa ở đầu nếu cần tra cứu tương đương
    return str(int(s)) if s.isdigit() else s


def _chuand_hoa_ten(ten: str) -> str:
    """Chuẩn hóa tên chỉ tiêu về dạng viết thường, loại bỏ khoảng trắng thừa để so sánh chính xác."""
    if pd.isna(ten):
        return ""
    return " ".join(str(ten).strip().lower().split())


def tao_chi_muc(items: pd.DataFrame) -> dict[tuple, dict]:
    """Dựng từ điển tra cứu.
    
    Khóa tra cứu mới (6 phần tử):
    {(ma_dn, ky, pham_vi, bao_cao, ma_so, ten_chi_tieu): {gia_tri, don_vi, tep, trang}}
    """
    chi_muc: dict[tuple, dict] = {}
    uu_tien: dict[tuple, int] = {}
    for r in items.itertuples(index=False):
        if r.co_loi or pd.isna(r.gia_tri_chuan):
            continue
        
        ma_dn_str = str(r.ma_dn).upper().strip()
        ky_str = str(int(r.ky)) if isinstance(r.ky, (int, float)) else str(r.ky).replace('.0', '').strip()
        pham_vi_str = str(r.pham_vi).strip()
        bao_cao_str = str(r.bao_cao).strip()
        ma_so_str = _khoa_ma_so(r.ma_so)
        ten_chi_tieu_str = _chuand_hoa_ten(getattr(r, "ten_chi_tieu", ""))

        # Dòng trùng mã số trong cùng báo cáo (VNM: CF 02, 05, 36) được clean đánh dấu ' #n' ở tên chỉ tiêu:
        # lưu riêng theo thứ tự, không ghi đè khóa 5 thành phần của dòng đầu tiên.
        m_trung = re.search(r" #(\d+)$", ten_chi_tieu_str)
        if m_trung:
            khoa_n = (ma_dn_str, ky_str, pham_vi_str, bao_cao_str, ma_so_str, f"#{m_trung.group(1)}")
            nam_n = nam_bao_cao(str(r.tep))
            uu_n = 0 if nam_n is not None and str(nam_n) == ky_str else 1
            if khoa_n not in chi_muc or uu_n < uu_tien[khoa_n]:
                chi_muc[khoa_n] = {"gia_tri": float(r.gia_tri_chuan), "don_vi": str(r.don_vi), "tep": str(r.tep), "trang": r.trang}
                uu_tien[khoa_n] = uu_n
            continue

        # 1. Khóa chính 6 thành phần
        khoa_chinh = (ma_dn_str, ky_str, pham_vi_str, bao_cao_str, ma_so_str, ten_chi_tieu_str)
        # 2. Khóa phụ 5 thành phần (bỏ tên chỉ tiêu)
        khoa_phu = (ma_dn_str, ky_str, pham_vi_str, bao_cao_str, ma_so_str)

        nam = nam_bao_cao(str(r.tep))
        do_uu_tien = 0 if nam is not None and str(nam) == ky_str else 1

        val = {
            "gia_tri": float(r.gia_tri_chuan), 
            "don_vi": str(r.don_vi), 
            "tep": str(r.tep),
            "trang": r.trang
        }

        if khoa_chinh not in chi_muc or do_uu_tien < uu_tien[khoa_chinh]:
            chi_muc[khoa_chinh] = val
            uu_tien[khoa_chinh] = do_uu_tien

        if khoa_phu not in chi_muc or do_uu_tien < uu_tien.get(khoa_phu, 999):
            chi_muc[khoa_phu] = val
            uu_tien[khoa_phu] = do_uu_tien

    return chi_muc


def tinh_dung_sai(don_vi: str, so_thanh_phan: int) -> float:
    """Dung sai cho phép khi đối chiếu cân đối: cơ sở theo đơn vị x max(1, số thành phần / 2)."""
    co_so = DUNG_SAI_CO_SO.get(don_vi, DUNG_SAI_CO_SO["khong_ro"])
    return co_so * max(1.0, so_thanh_phan / 2)
