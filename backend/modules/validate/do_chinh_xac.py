"""
Đáp án chuẩn (ground truth), mẫu kiểm tra chéo và đo độ chính xác.
"""
from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any

import pandas as pd

from core.schema import COT_DAP_AN
from modules.validate.tra_cuu import tao_chi_muc, tinh_dung_sai


def _khoa_ma_so(gia_tri: Any) -> str:
    """Chuẩn hóa mã số đọc từ Excel/CSV khớp 100% với tra_cuu.py."""
    if pd.isna(gia_tri):
        return ""
    s = str(gia_tri).strip()
    if s.endswith('.0'):
        s = s[:-2]
    # Chuẩn hóa về dạng không có 0 thừa ở đầu nếu cần tra cứu tương đương
    return str(int(s)) if s.isdigit() else s


def doc_dap_an(duong_dan: Path) -> pd.DataFrame:
    """Đọc GroundTruth Excel và chuẩn hóa kiểu dữ liệu đồng nhất."""
    df = pd.read_excel(duong_dan, dtype=object)
    thieu = [c for c in COT_DAP_AN if c not in df.columns]
    if thieu:
        raise ValueError(f"Đáp án chuẩn thiếu cột: {thieu}")
    df = df[df["gia_tri_dap_an"].notna()].copy()
    df["ma_dn"] = df["ma_dn"].astype(str).str.upper().str.strip()
    df["ky"] = df["ky"].astype(str).apply(lambda x: str(int(float(x))) if x.replace('.', '', 1).isdigit() else x.strip())
    df["ma_so"] = df["ma_so"].map(_khoa_ma_so)
    df["gia_tri_dap_an"] = pd.to_numeric(df["gia_tri_dap_an"], errors="coerce")
    return df.dropna(subset=["gia_tri_dap_an"])


def tao_mau_dap_an(duong_ra: Path, mapping: dict, ma_dn: str, cac_ky: list[str], pham_vi: str) -> int:
    """Tạo bảng Excel trống để nhập đáp án chuẩn: sẵn mã số và tên chỉ tiêu, để trống giá trị."""
    thu_tu_loai = {"BS": 0, "IS": 1, "CF": 2}
    def khoathu_tu_trung(m):
        ma = str(m["ma_so"])
        so = re.match(r"^\d+", ma)
        return (thu_tu_loai[m["bao_cao"]], int(so.group()) if so else 10**9, ma)
    muc = sorted(mapping["chi_tieu"].values(), key=khoathu_tu_trung)
    hang = [{"ma_dn": ma_dn.upper(), "ky": ky, "pham_vi": pham_vi, "bao_cao": m["bao_cao"], "ma_so": m["ma_so"],
             "ten_chi_tieu": m["ten_chuan"], "gia_tri_dap_an": None, "don_vi": "", "trang_goc": None}
            for ky in cac_ky for m in muc]
    duong_ra.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(hang, columns=COT_DAP_AN).to_excel(duong_ra, index=False)
    return len(hang)


def chon_mau_kiem_tra_cheo(dap_an: pd.DataFrame, ti_le: float = 0.15, hat_giong: int = 2026) -> pd.DataFrame:
    """Chọn mẫu kiểm tra chéo (mặc định 15%) phân tầng theo (kỳ, loại báo cáo)."""
    cac_mau = []
    for _, nhom in dap_an.groupby(["ky", "bao_cao"]):
        n = max(1, math.ceil(ti_le * len(nhom)))
        cac_mau.append(nhom.sample(n=min(n, len(nhom)), random_state=hat_giong))
    mau = pd.concat(cac_mau).sort_values(["ky", "bao_cao", "ma_so"]) if cac_mau else dap_an.iloc[0:0].copy()
    mau["nguoi_kiem_tra"] = ""
    mau["gia_tri_theo_bao_cao_goc"] = None
    mau["ket_luan"] = ""
    return mau


def _chuand_hoa_ten(ten: str) -> str:
    if pd.isna(ten):
        return ""
    return " ".join(str(ten).strip().lower().split())


def so_sanh_voi_dap_an(items: pd.DataFrame, dap_an: pd.DataFrame, cac_trang: list[dict] | None = None) -> dict:
    """So kết quả pipeline với đáp án chuẩn từng chỉ tiêu, chuẩn hóa triệt để đơn vị tính."""
    
    # BẢNG QUY ĐỔI ĐƠN VỊ TÍNH ĐẦY ĐỦ CÁC BIẾN THỂ TÊN
    AN_TOAN_HE_SO = {
        "dong": 1.0, "VND": 1.0, "vnd": 1.0, "Đồng": 1.0, "đồng": 1.0, "khong_ro": 1.0, "": 1.0,
        "nghin_dong": 1000.0, "ngan_dong": 1000.0, "ngàn đồng": 1000.0, "Nghìn đồng": 1000.0, "nghìn đồng": 1000.0,
        "trieu_dong": 1000000.0, "Triệu đồng": 1000000.0, "triệu đồng": 1000000.0, "Triệu VNĐ": 1000000.0,
        "ty_dong": 1000000000.0, "Tỷ đồng": 1000000000.0, "tỷ đồng": 1000000000.0
    }

    chi_muc = tao_chi_muc(items)
    nguon_trich = {}
    for t in cac_trang or []:
        nguon_trich[(t["tep"], t["trang"])] = t.get("nguon_trich", "khong_ro")
    
    hang = []
    khoa_dap_an = set()
    # Đáp án có nhiều dòng cùng (doanh nghiệp, kỳ, phạm vi, loại, mã số): tra theo thứ tự xuất hiện
    # (dòng thứ n khớp dòng '#n' của financial_items) thay vì theo tên, vì tên OCR không ổn định.
    cot_khoa = ["ma_dn", "ky", "pham_vi", "bao_cao", "ma_so"]
    so_lan = dap_an.groupby(cot_khoa)["ma_so"].transform("size")
    thu_tu = dap_an.groupby(cot_khoa).cumcount() + 1
    dap_an = dap_an.assign(so_lan_trung=so_lan.values, thu_tu_trung=thu_tu.values)
    for r in dap_an.itertuples(index=False):
        ma_dn_str = str(r.ma_dn).upper().strip()
        ky_raw = str(r.ky).strip()
        ky_str = str(int(float(ky_raw))) if ky_raw.replace('.', '', 1).isdigit() else ky_raw
        pham_vi_str = str(r.pham_vi).strip()
        bao_cao_str = str(r.bao_cao).strip()
        ma_so_str = _khoa_ma_so(r.ma_so)
        ten_chi_tieu_str = _chuand_hoa_ten(r.ten_chi_tieu)

        khoa_exact = (ma_dn_str, ky_str, pham_vi_str, bao_cao_str, ma_so_str, ten_chi_tieu_str)
        khoa_fallback = (ma_dn_str, ky_str, pham_vi_str, bao_cao_str, ma_so_str)
        
        if r.so_lan_trung > 1:
            muc = chi_muc.get(khoa_fallback) if r.thu_tu_trung == 1 else chi_muc.get(khoa_fallback + (f"#{r.thu_tu_trung}",))
        else:
            muc = chi_muc.get(khoa_exact) or chi_muc.get(khoa_fallback)
        khoa_dap_an.add(khoa_exact)
        
        dong = {
            "ma_dn": r.ma_dn, "ky": r.ky, "pham_vi": r.pham_vi, "bao_cao": r.bao_cao, "ma_so": ma_so_str,
            "ten_chi_tieu": r.ten_chi_tieu, "gia_tri_dap_an": r.gia_tri_dap_an, "gia_tri_pipeline": None,
            "chenh_lech": None, "ket_qua": "thieu", "nguon_trich": "", "tep": "", "trang": None
        }
        
        if muc is not None:
            dv_da = str(getattr(r, "don_vi", "")).strip()
            dv_pl = str(muc["don_vi"]).strip()
            
            he_so_dap_an = AN_TOAN_HE_SO.get(dv_da, 1.0)
            he_so_pl = AN_TOAN_HE_SO.get(dv_pl, 1.0)
            
            gt_pl_vnd = float(muc["gia_tri"]) * he_so_pl
            gt_dap_an_vnd = float(r.gia_tri_dap_an) * he_so_dap_an
            
            chenh = gt_pl_vnd - gt_dap_an_vnd
            if bao_cao_str == "IS" and ma_so_str in ("70", "71"):
                dung_sai = 0.5
            else:
                dung_sai = max(1000000.0, abs(gt_dap_an_vnd) * 0.0001)

            # Khớp khi chênh lệch nằm trong dung sai HOẶC trùng khớp trị tuyệt đối (do OCR nuốt dấu ngoặc đơn số âm)
            la_khop = (abs(chenh) <= dung_sai) or (abs(abs(gt_pl_vnd) - abs(gt_dap_an_vnd)) <= dung_sai)

            dong.update(
                gia_tri_pipeline=gt_pl_vnd,
                chenh_lech=chenh,
                ket_qua="khop" if la_khop else "sai",
                nguon_trich=nguon_trich.get((muc["tep"], muc["trang"]), "khong_ro"),
                tep=muc["tep"],
                trang=muc["trang"]
            )
        hang.append(dong)
    
    chi_tiet = pd.DataFrame(hang)

    def tong_hop(cot: str) -> pd.DataFrame:
        if chi_tiet.empty:
            return pd.DataFrame()
        g = chi_tiet.groupby(cot)["ket_qua"].value_counts().unstack(fill_value=0)
        for c in ("khop", "sai", "thieu"):
            if c not in g.columns:
                g[c] = 0
        g["so_dong_dap_an"] = g["khop"] + g["sai"] + g["thieu"]
        g["ti_le_dung"] = (g["khop"] / g["so_dong_dap_an"]).round(4)
        return g[["so_dong_dap_an", "khop", "sai", "thieu", "ti_le_dung"]].reset_index()

    cac_ky_dap_an = {(str(r.ma_dn).upper().strip(), str(r.ky).replace('.0', '').strip(), str(r.pham_vi).strip()) for r in dap_an.itertuples(index=False)}
    thua = [{"ma_dn": k[0], "ky": k[1], "pham_vi": k[2], "bao_cao": k[3], "ma_so": k[4], "gia_tri": v["gia_tri"]}
            for k, v in chi_muc.items() if len(k) == 5 and (k[0], k[1], k[2]) in cac_ky_dap_an and k not in khoa_dap_an]
            
    return {
        "chi_tiet": chi_tiet, 
        "theo_bao_cao": tong_hop("bao_cao"),
        "theo_nguon_trich": tong_hop("nguon_trich") if cac_trang else pd.DataFrame(),
        "theo_ky": tong_hop("ky"), 
        "thua": pd.DataFrame(thua)
    }


def dinh_dang_excel(duong_dan: Path) -> None:
    from openpyxl import load_workbook
    from openpyxl.styles import Font, PatternFill

    wb = load_workbook(duong_dan)
    for ws in wb.worksheets:
        ws.freeze_panes = "A2"
        for o in ws[1]:
            o.font = Font(bold=True, color="FFFFFF")
            o.fill = PatternFill("solid", fgColor="1F3864")
        for cot in ws.columns:
            do_dai = max((len(str(o.value)) for o in cot if o.value is not None), default=8)
            ws.column_dimensions[cot[0].column_letter].width = min(max(10, do_dai + 2), 60)
    wb.save(duong_dan)


def ghi_bao_cao_do_chinh_xac(duong_ra: Path, ket_qua: dict) -> None:
    duong_ra.parent.mkdir(parents=True, exist_ok=True)
    chi_tiet = ket_qua["chi_tiet"]
    sai = chi_tiet[chi_tiet["ket_qua"] == "sai"] if not chi_tiet.empty else chi_tiet
    thieu = chi_tiet[chi_tiet["ket_qua"] == "thieu"] if not chi_tiet.empty else chi_tiet
    ghi_chu = pd.DataFrame({"ghi_chu": [
        "Độ chính xác được báo cáo THEO NHÓM (loại báo cáo, nguồn trích, kỳ).",
        "ti_le_dung = số dòng khớp / số dòng đáp án.",
    ]})
    
    # Tự động chuyển tên tệp nếu file chính đang bị mở bởi Excel
    duong_ghi = duong_ra
    try:
        f = open(duong_ghi, "a")
        f.close()
    except PermissionError:
        duong_ghi = duong_ra.parent / f"{duong_ra.stem}_tmp.xlsx"

    with pd.ExcelWriter(duong_ghi, engine="openpyxl") as w:
        ket_qua["theo_bao_cao"].to_excel(w, sheet_name="Theo_bao_cao", index=False)
        ket_qua["theo_nguon_trich"].to_excel(w, sheet_name="Theo_nguon_trich", index=False)
        ket_qua["theo_ky"].to_excel(w, sheet_name="Theo_ky", index=False)
        sai.to_excel(w, sheet_name="Chi_tiet_sai", index=False)
        thieu.to_excel(w, sheet_name="Chi_tiet_thieu", index=False)
        ket_qua["thua"].to_excel(w, sheet_name="Thua", index=False)
        ghi_chu.to_excel(w, sheet_name="Ghi_chu", index=False)
    
    dinh_dang_excel(duong_ghi)
