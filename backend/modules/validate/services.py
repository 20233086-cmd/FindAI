"""
Bước 3 của pipeline: kiểm tra cân đối, tính chỉ số tài chính, đánh giá độ chính xác.

  Input : data/processed/financial_items.csv (+ Ground Truth nhập tay từ PDF gốc, nếu có)
  Output: co_can_doi.csv, ratios.csv, ratios_wide.csv, bao_cao_do_chinh_xac.xlsx

Các lớp
  ItemIndex                  : chỉ mục tra cứu financial_items.
  ConsistencyCheck (ABC)     : BalanceRulesCheck, OpeningClosingCheck - mỗi loại kiểm tra một lớp (đa hình).
  BalanceRule / ScopedBalanceRule : một đẳng thức kế toán; luật giới hạn phạm vi kế thừa luật cơ sở.
  RatioGroup (ABC)           : ProfitabilityRatios, LiquidityRatios, LeverageRatios, EfficiencyRatios, DuPontRatios,
                               EbitdaDebtRatios, GrowthRatios, CashflowRatios - mỗi nhóm chỉ số một lớp.
  RatioEngine                : ghép các nhóm, tính cho mọi (doanh nghiệp, kỳ, phạm vi).
  AccuracyEvaluator          : so với Ground Truth.   ValidateStep : PipelineStep.
LLM không tự tính: mọi chỉ số là công thức xác định; thiếu đầu vào thì 'khong_xac_dinh' kèm lý do, không bịa số.
"""
from __future__ import annotations

import math
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

from core.base import PipelineStep
from core.config import CAU_HINH_CHI_SO, DUNG_SAI_CO_SO, HE_SO_DON_VI, PROCESSED_DIR, SO_NGAY_NAM
from core.schema import COT_CO_CAN_DOI, COT_DAP_AN, COT_RATIOS
from core.utils import AccountCode, TableIO, log
from modules.extract.services import FileNameParser

RULE_SPECS: list[dict] = [
    {"ma": "BS01", "mo_ta": "Tổng tài sản (270) = Tổng nguồn vốn (440)",
     "trai": [("BS", "270", 1, False)], "phai": [("BS", "440", 1, False)]},
    {"ma": "BS02", "mo_ta": "Tổng tài sản (270) = Tài sản ngắn hạn (100) + Tài sản dài hạn (200)",
     "trai": [("BS", "270", 1, False)], "phai": [("BS", "100", 1, False), ("BS", "200", 1, False)]},
    {"ma": "BS03", "mo_ta": "Tổng nguồn vốn (440) = Nợ phải trả (300) + Vốn chủ sở hữu (400)",
     "trai": [("BS", "440", 1, False)], "phai": [("BS", "300", 1, False), ("BS", "400", 1, False)]},
    {"ma": "BS04", "mo_ta": "Tài sản ngắn hạn (100) = 110+120+130+140+150",
     "trai": [("BS", "100", 1, False)],
     "phai": [("BS", m, 1, False) for m in ("110", "120", "130", "140", "150")]},
    {"ma": "BS05", "mo_ta": "Tài sản dài hạn (200) = 210+220+230+240+250+260",
     "trai": [("BS", "200", 1, False)],
     "phai": [("BS", m, 1, m == "210") for m in ("210", "220", "230", "240", "250", "260")]},
    {"ma": "BS06", "mo_ta": "Nợ phải trả (300) = Nợ ngắn hạn (310) + Nợ dài hạn (330)",
     "trai": [("BS", "300", 1, False)], "phai": [("BS", "310", 1, False), ("BS", "330", 1, False)]},
    {"ma": "BS07", "mo_ta": "Vốn chủ sở hữu (400) = Vốn góp (410) + Nguồn kinh phí (430)",
     "trai": [("BS", "400", 1, False)], "phai": [("BS", "410", 1, False), ("BS", "430", 1, True)]},
    {"ma": "IS01", "mo_ta": "Doanh thu thuần (10) = Doanh thu (01) - Giảm trừ (02)",
     "trai": [("IS", "10", 1, False)], "phai": [("IS", "01", 1, False), ("IS", "02", -1, True)]},
    {"ma": "IS02", "mo_ta": "Lợi nhuận gộp (20) = Doanh thu thuần (10) - Giá vốn (11)",
     "trai": [("IS", "20", 1, False)], "phai": [("IS", "10", 1, False), ("IS", "11", -1, False)]},
    {"ma": "IS03", "mo_ta": "LN thuần HĐKD (30) = 20 + 21 - 22 + 24 - 25 - 26",
     "trai": [("IS", "30", 1, False)],
     "phai": [("IS", "20", 1, False), ("IS", "21", 1, False), ("IS", "22", -1, False),
              ("IS", "24", 1, True), ("IS", "25", -1, False), ("IS", "26", -1, False)]},
    {"ma": "IS04", "mo_ta": "Lợi nhuận khác (40) = Thu nhập khác (31) - Chi phí khác (32)",
     "trai": [("IS", "40", 1, False)], "phai": [("IS", "31", 1, False), ("IS", "32", -1, False)]},
    {"ma": "IS05", "mo_ta": "LN trước thuế (50) = LN thuần HĐKD (30) + LN khác (40)",
     "trai": [("IS", "50", 1, False)], "phai": [("IS", "30", 1, False), ("IS", "40", 1, False)]},
    {"ma": "IS06", "mo_ta": "LN sau thuế (60) = LN trước thuế (50) - thuế hiện hành (51) - thuế hoãn lại (52)",
     "trai": [("IS", "60", 1, False)],
     "phai": [("IS", "50", 1, False), ("IS", "51", -1, False), ("IS", "52", -1, True)]},
    {"ma": "IS07", "mo_ta": "LN sau thuế (60) = LN của công ty mẹ (61) + LN cổ đông không kiểm soát (62)",
     "trai": [("IS", "60", 1, False)], "phai": [("IS", "61", 1, False), ("IS", "62", 1, True)],
     "ap_dung": "hop_nhat"},
    {"ma": "CF01", "mo_ta": "Lưu chuyển tiền thuần trong kỳ (50) = 20 + 30 + 40",
     "trai": [("CF", "50", 1, False)],
     "phai": [("CF", "20", 1, False), ("CF", "30", 1, False), ("CF", "40", 1, False)]},
    {"ma": "CF02", "mo_ta": "Tiền cuối kỳ (70) = Tiền đầu kỳ (60) + Lưu chuyển thuần (50) + Ảnh hưởng tỷ giá (61)",
     "trai": [("CF", "70", 1, False)],
     "phai": [("CF", "60", 1, False), ("CF", "50", 1, False), ("CF", "61", 1, True)]},
    {"ma": "CF03", "mo_ta": "Lưu chuyển tiền từ HĐKD (20) = 08 + 09 + 10 + 11 + 12 + 14 + 15 + 17",
     "trai": [("CF", "20", 1, False)],
     "phai": [("CF", m, 1, True) for m in ("08", "09", "10", "11", "12", "14", "15", "17")]},
    {"ma": "X01", "mo_ta": "Tiền cuối kỳ trên CF (70) = Tiền và tương đương tiền trên BS (110)",
     "trai": [("CF", "70", 1, False)], "phai": [("BS", "110", 1, False)]},
    {"ma": "X02", "mo_ta": "LN trước thuế trên CF (01) = LN trước thuế trên IS (50)",
     "trai": [("CF", "01", 1, False)], "phai": [("IS", "50", 1, False)]},
]


class ItemIndex:
    """Chỉ mục tra cứu financial_items: khóa (ma_dn, ky, pham_vi, bao_cao, ma_so[, tên]) -> giá trị, và dung sai đối chiếu."""

    @classmethod
    def doc_items(cls, duong_dan: Path) -> pd.DataFrame:
        """Đọc financial_items.csv và ép kiểu: mã số là chuỗi, giá trị chuẩn là số, cờ lỗi là True/False."""
        df = pd.read_csv(duong_dan, dtype={"ma_so": str, "ky": str, "ma_dn": str})
        df["gia_tri_chuan"] = pd.to_numeric(df["gia_tri_chuan"], errors="coerce")
        df["co_loi"] = df["co_loi"].astype(str).str.lower().isin(["true", "1"])
        df["ly_do_sua"] = df["ly_do_sua"].fillna("")
        return df

    @classmethod
    def _khoa_ma_so(cls, gia_tri) -> str:
        """Chuẩn hóa mã số đọc từ file/Excel về dạng chuỗi không có đuôi .0"""
        if pd.isna(gia_tri):
            return ""
        s = str(gia_tri).strip()
        if s.endswith('.0'):
            s = s[:-2]
        # Chuẩn hóa về dạng không có 0 thừa ở đầu nếu cần tra cứu tương đương
        return str(int(s)) if s.isdigit() else s

    @classmethod
    def _chuand_hoa_ten(cls, ten: str) -> str:
        """Chuẩn hóa tên chỉ tiêu về dạng viết thường, loại bỏ khoảng trắng thừa để so sánh chính xác."""
        if pd.isna(ten):
            return ""
        return " ".join(str(ten).strip().lower().split())

    @classmethod
    def tao_chi_muc(cls, items: pd.DataFrame) -> dict[tuple, dict]:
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
            ma_so_str = cls._khoa_ma_so(r.ma_so)
            ten_chi_tieu_str = cls._chuand_hoa_ten(getattr(r, "ten_chi_tieu", ""))

            # Dòng trùng mã số trong cùng báo cáo (VNM: CF 02, 05, 36) được clean đánh dấu ' #n' ở tên chỉ tiêu:
            # lưu riêng theo thứ tự, không ghi đè khóa 5 thành phần của dòng đầu tiên.
            m_trung = re.search(r" #(\d+)$", ten_chi_tieu_str)
            if m_trung:
                khoa_n = (ma_dn_str, ky_str, pham_vi_str, bao_cao_str, ma_so_str, f"#{m_trung.group(1)}")
                nam_n = FileNameParser.nam_bao_cao(str(r.tep))
                uu_n = 0 if nam_n is not None and str(nam_n) == ky_str else 1
                if khoa_n not in chi_muc or uu_n < uu_tien[khoa_n]:
                    chi_muc[khoa_n] = {"gia_tri": float(r.gia_tri_chuan), "don_vi": str(r.don_vi), "tep": str(r.tep), "trang": r.trang}
                    uu_tien[khoa_n] = uu_n
                continue

            # 1. Khóa chính 6 thành phần
            khoa_chinh = (ma_dn_str, ky_str, pham_vi_str, bao_cao_str, ma_so_str, ten_chi_tieu_str)
            # 2. Khóa phụ 5 thành phần (bỏ tên chỉ tiêu)
            khoa_phu = (ma_dn_str, ky_str, pham_vi_str, bao_cao_str, ma_so_str)

            nam = FileNameParser.nam_bao_cao(str(r.tep))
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

    @classmethod
    def tinh_dung_sai(cls, don_vi: str, so_thanh_phan: int) -> float:
        """Dung sai cho phép khi đối chiếu cân đối: cơ sở theo đơn vị x max(1, số thành phần / 2)."""
        co_so = DUNG_SAI_CO_SO.get(don_vi, DUNG_SAI_CO_SO["khong_ro"])
        return co_so * max(1.0, so_thanh_phan / 2)

class AccuracyEvaluator:
    """So sánh pipeline với Ground Truth nhập tay từ PDF gốc; chọn mẫu kiểm tra chéo; ghi báo cáo Excel."""

    @classmethod
    def _khoa_ma_so(cls, gia_tri: Any) -> str:
        """Chuẩn hóa mã số đọc từ Excel/CSV khớp 100% với tra_cuu.py."""
        if pd.isna(gia_tri):
            return ""
        s = str(gia_tri).strip()
        if s.endswith('.0'):
            s = s[:-2]
        # Chuẩn hóa về dạng không có 0 thừa ở đầu nếu cần tra cứu tương đương
        return str(int(s)) if s.isdigit() else s

    @classmethod
    def doc_dap_an(cls, duong_dan: Path) -> pd.DataFrame:
        """Đọc GroundTruth Excel và chuẩn hóa kiểu dữ liệu đồng nhất."""
        df = pd.read_excel(duong_dan, dtype=object)
        thieu = [c for c in COT_DAP_AN if c not in df.columns]
        if thieu:
            raise ValueError(f"Đáp án chuẩn thiếu cột: {thieu}")
        df = df[df["gia_tri_dap_an"].notna()].copy()
        df["ma_dn"] = df["ma_dn"].astype(str).str.upper().str.strip()
        df["ky"] = df["ky"].astype(str).apply(lambda x: str(int(float(x))) if x.replace('.', '', 1).isdigit() else x.strip())
        df["ma_so"] = df["ma_so"].map(cls._khoa_ma_so)
        df["gia_tri_dap_an"] = pd.to_numeric(df["gia_tri_dap_an"], errors="coerce")
        return df.dropna(subset=["gia_tri_dap_an"])

    @classmethod
    def tao_mau_dap_an(cls, duong_ra: Path, mapping: dict, ma_dn: str, cac_ky: list[str], pham_vi: str) -> int:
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

    @classmethod
    def chon_mau_kiem_tra_cheo(cls, dap_an: pd.DataFrame, ti_le: float = 0.15, hat_giong: int = 2026) -> pd.DataFrame:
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

    @classmethod
    def _chuand_hoa_ten(cls, ten: str) -> str:
        if pd.isna(ten):
            return ""
        return " ".join(str(ten).strip().lower().split())

    @classmethod
    def so_sanh_voi_dap_an(cls, items: pd.DataFrame, dap_an: pd.DataFrame, cac_trang: list[dict] | None = None) -> dict:
        """So kết quả pipeline với đáp án chuẩn từng chỉ tiêu, chuẩn hóa triệt để đơn vị tính."""
    
        # BẢNG QUY ĐỔI ĐƠN VỊ TÍNH ĐẦY ĐỦ CÁC BIẾN THỂ TÊN
        AN_TOAN_HE_SO = {
            "dong": 1.0, "VND": 1.0, "vnd": 1.0, "Đồng": 1.0, "đồng": 1.0, "khong_ro": 1.0, "": 1.0,
            "nghin_dong": 1000.0, "ngan_dong": 1000.0, "ngàn đồng": 1000.0, "Nghìn đồng": 1000.0, "nghìn đồng": 1000.0,
            "trieu_dong": 1000000.0, "Triệu đồng": 1000000.0, "triệu đồng": 1000000.0, "Triệu VNĐ": 1000000.0,
            "ty_dong": 1000000000.0, "Tỷ đồng": 1000000000.0, "tỷ đồng": 1000000000.0
        }

        chi_muc = ItemIndex.tao_chi_muc(items)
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
            ma_so_str = cls._khoa_ma_so(r.ma_so)
            ten_chi_tieu_str = cls._chuand_hoa_ten(r.ten_chi_tieu)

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

    @classmethod
    def dinh_dang_excel(cls, duong_dan: Path) -> None:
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

    @classmethod
    def ghi_bao_cao_do_chinh_xac(cls, duong_ra: Path, ket_qua: dict) -> None:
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
    
        cls.dinh_dang_excel(duong_ghi)


# ---------------------------------------------------------------------------------------------------------------
# Kiểm tra cân đối (đa hình theo loại kiểm tra)
# ---------------------------------------------------------------------------------------------------------------
class BalanceRule:
    """Một đẳng thức kế toán: tổng vế trái = tổng vế phải. Thành phần tùy chọn thiếu thì tính bằng 0."""

    def __init__(self, ma: str, mo_ta: str, trai: list[tuple], phai: list[tuple], ap_dung: str | None = None) -> None:
        self._ma, self._mo_ta, self._trai, self._phai, self._ap_dung = ma, mo_ta, trai, phai, ap_dung

    @property
    def ma(self) -> str:
        return self._ma

    def ap_dung_cho(self, pham_vi: str) -> bool:
        return True

    @staticmethod
    def _tinh_ve(ve: list[tuple], chi_muc: dict, ma_dn: str, ky: str, pham_vi: str) -> tuple[float | None, str, int]:
        """Cộng một vế. Trả (tổng hoặc None nếu thiếu dữ liệu bắt buộc, đơn vị, số thành phần)."""
        tong, don_vi, so_tp = 0.0, "khong_ro", 0
        for loai, ma, dau, tuy_chon in ve:
            muc = chi_muc.get((ma_dn, ky, pham_vi, loai, ma))
            if muc is None:                       # fallback: khóa 6 phần tử (có tên chỉ tiêu)
                for k, v in chi_muc.items():
                    if len(k) == 6 and k[:5] == (ma_dn, ky, pham_vi, loai, ma):
                        muc = v
                        break
            if muc is None:
                if tuy_chon:
                    continue
                return None, don_vi, so_tp
            tong += dau * muc["gia_tri"]
            so_tp += 1
            if muc["don_vi"] != "khong_ro":
                don_vi = muc["don_vi"]
        return tong, don_vi, so_tp

    def danh_gia(self, chi_muc: dict, ma_dn: str, ky: str, pham_vi: str) -> dict:
        a, dv_a, n_a = self._tinh_ve(self._trai, chi_muc, ma_dn, ky, pham_vi)
        b, dv_b, n_b = self._tinh_ve(self._phai, chi_muc, ma_dn, ky, pham_vi)
        dong = {"ma_dn": ma_dn, "ky": ky, "pham_vi": pham_vi, "quy_tac": self._ma, "chi_tieu": self._mo_ta,
                "gia_tri_a": a, "gia_tri_b": b, "chenh_lech": None, "dung_sai": None, "ket_qua": "thieu_du_lieu"}
        if a is not None and b is not None:
            don_vi = dv_a if dv_a != "khong_ro" else dv_b
            dung_sai = ItemIndex.tinh_dung_sai(don_vi, max(n_a, n_b))
            chenh = a - b
            dong.update(chenh_lech=chenh, dung_sai=dung_sai, ket_qua="dat" if abs(chenh) <= dung_sai else "lech")
        return dong


class ScopedBalanceRule(BalanceRule):
    """Luật chỉ áp dụng cho một phạm vi báo cáo (ví dụ chỉ báo cáo hợp nhất)."""

    def ap_dung_cho(self, pham_vi: str) -> bool:
        return self._ap_dung == pham_vi


class RuleCatalog:
    """Dựng danh sách luật từ bảng cấu hình RULE_SPECS."""

    @staticmethod
    def mac_dinh() -> list[BalanceRule]:
        ra: list[BalanceRule] = []
        for s in RULE_SPECS:
            lop = ScopedBalanceRule if s.get("ap_dung") else BalanceRule
            ra.append(lop(s["ma"], s["mo_ta"], s["trai"], s["phai"], s.get("ap_dung")))
        return ra


class ConsistencyCheck(ABC):
    """Một loại kiểm tra nhất quán dữ liệu; chỉ GHI NHẬN sai lệch, không tự sửa số liệu."""

    @abstractmethod
    def run(self, items: pd.DataFrame) -> pd.DataFrame:
        """Trả bảng theo cột COT_CO_CAN_DOI."""


class BalanceRulesCheck(ConsistencyCheck):
    """Chạy toàn bộ luật cân đối (BS/IS/CF và đối chiếu chéo) cho từng (doanh nghiệp, kỳ, phạm vi)."""

    def __init__(self, cac_luat: list[BalanceRule] | None = None) -> None:
        self._luat = cac_luat or RuleCatalog.mac_dinh()

    def run(self, items: pd.DataFrame) -> pd.DataFrame:
        chi_muc = ItemIndex.tao_chi_muc(items)
        hang = []
        for ma_dn, ky, pham_vi in sorted({(k[0], k[1], k[2]) for k in chi_muc}):
            for luat in self._luat:
                if luat.ap_dung_cho(pham_vi):
                    hang.append(luat.danh_gia(chi_muc, ma_dn, ky, pham_vi))
        return pd.DataFrame(hang, columns=COT_CO_CAN_DOI)


class OpeningClosingCheck(ConsistencyCheck):
    """So số cuối kỳ T-1 (báo cáo T-1) với số đầu kỳ ghi trong báo cáo T (quy tắc DK01). Lệch có thể do hồi tố."""

    def run(self, items: pd.DataFrame) -> pd.DataFrame:
        df = items[(~items["co_loi"]) & items["gia_tri_chuan"].notna() & (items["bao_cao"] == "BS")].copy()
        df["nam_bc"] = df["tep"].map(FileNameParser.nam_bao_cao)
        df = df.dropna(subset=["nam_bc"])
        df["nam_bc"] = df["nam_bc"].astype(int)
        hang = []
        for (ma_dn, pham_vi, ma_so), nhom in df.groupby(["ma_dn", "pham_vi", "ma_so"]):
            for nam_t in sorted({int(n) for n in nhom["nam_bc"]}):
                dau_ky = nhom[(nhom["nam_bc"] == nam_t) & (nhom["ky"].astype(int) == nam_t - 1)]
                cuoi_ky_truoc = nhom[(nhom["nam_bc"] == nam_t - 1) & (nhom["ky"].astype(int) == nam_t - 1)]
                if dau_ky.empty or cuoi_ky_truoc.empty:
                    continue
                a, b = float(cuoi_ky_truoc.iloc[0]["gia_tri_chuan"]), float(dau_ky.iloc[0]["gia_tri_chuan"])
                dung_sai = ItemIndex.tinh_dung_sai(str(cuoi_ky_truoc.iloc[0]["don_vi"]), 1)
                hang.append({"ma_dn": ma_dn, "ky": str(nam_t), "pham_vi": pham_vi, "quy_tac": "DK01",
                             "chi_tieu": f"BS {ma_so}: cuối kỳ {nam_t - 1} (báo cáo {nam_t - 1}) so với đầu kỳ trong báo cáo {nam_t}",
                             "gia_tri_a": a, "gia_tri_b": b, "chenh_lech": a - b, "dung_sai": dung_sai,
                             "ket_qua": "dat" if abs(a - b) <= dung_sai else "lech"})
        return pd.DataFrame(hang, columns=COT_CO_CAN_DOI)


class ConsistencyService:
    """Chạy lần lượt mọi ConsistencyCheck và gộp kết quả."""

    def __init__(self, cac_kiem_tra: list[ConsistencyCheck] | None = None) -> None:
        self._cac = cac_kiem_tra or [BalanceRulesCheck(), OpeningClosingCheck()]

    def chay(self, items: pd.DataFrame) -> pd.DataFrame:
        return pd.concat([c.run(items) for c in self._cac], ignore_index=True)


# ---------------------------------------------------------------------------------------------------------------
# Engine chỉ số tài chính
# ---------------------------------------------------------------------------------------------------------------
NGUONG_TIN_CAY = 0.7        # dưới ngưỡng này, chỉ số dùng đầu vào đó bị hạ xuống 'uoc_tinh'
DUNG_SAI_CAN_DOI = 1000.0   # đồng
KHONG_QUY_DOI = {("IS", "70"), ("IS", "71")}   # EPS tính bằng đồng/cổ phiếu, không nhân hệ số đơn vị


@dataclass
class Muc:
    gia_tri: float
    tin_cay: float
    uu_tien: int


@dataclass
class KetQuaTong:
    gia_tri: float | None
    nguon: list[str] = field(default_factory=list)
    thieu: list[str] = field(default_factory=list)          # thiếu thành phần bắt buộc
    thieu_tuy_chon: list[str] = field(default_factory=list)  # thiếu thành phần tùy chọn (coi như 0)
    tin_cay_thap: list[str] = field(default_factory=list)


class RatioIndex:
    """Chỉ mục {(ma_dn, ky, pham_vi, bao_cao, ma_so): Muc} với giá trị đã quy về đồng. Bỏ dòng lỗi/NaN."""

    @staticmethod
    def xay(items: pd.DataFrame) -> dict[tuple, Muc]:
        chi_muc: dict[tuple, Muc] = {}
        if items.empty:
            return chi_muc
        co_loi = items["co_loi"].astype(str).str.lower().isin(["true", "1"])
        df = items[(~co_loi) & pd.to_numeric(items["gia_tri_chuan"], errors="coerce").notna()]
        for r in df.itertuples(index=False):
            loai = str(r.bao_cao).strip()
            ma = AccountCode.chuan(r.ma_so)
            he_so = 1.0 if (loai, ma) in KHONG_QUY_DOI else HE_SO_DON_VI.get(str(r.don_vi).strip(), 1.0)
            trung = re.search(r" #(\d+)$", str(getattr(r, "ten_chi_tieu", "") or ""))
            if trung:
                ma = f"{ma}#{trung.group(1)}"
            ky = str(r.ky).replace(".0", "").strip()
            nam_tep = re.search(r"20\d{2}", str(getattr(r, "tep", "") or ""))
            uu_tien = 0 if nam_tep and nam_tep.group(0) == ky else 1
            tin = getattr(r, "do_tin_cay", None)
            tin = 1.0 if tin is None or (isinstance(tin, float) and math.isnan(tin)) else float(tin)
            khoa = (str(r.ma_dn).upper().strip(), ky, str(r.pham_vi).strip(), loai, ma)
            cu = chi_muc.get(khoa)
            if cu is None or (-tin, uu_tien) < (-cu.tin_cay, cu.uu_tien):
                chi_muc[khoa] = Muc(float(pd.to_numeric(r.gia_tri_chuan)) * he_so, tin, uu_tien)
        return chi_muc


class DuLieuKy:
    """Truy cập các số của một (doanh nghiệp, kỳ, phạm vi) và số kỳ trước để tính bình quân/tăng trưởng."""

    def __init__(self, chi_muc: dict, ma_dn: str, ky: str, pham_vi: str) -> None:
        self._chi_muc, self.ma_dn, self.ky, self.pham_vi = chi_muc, ma_dn, ky, pham_vi
        self.bs_lech: list[str] = self._kiem_tra_bang_can_doi()

    def muc(self, loai: str, ma: str, lui_nam: int = 0) -> Muc | None:
        ky = str(int(self.ky) - lui_nam)
        return self._chi_muc.get((self.ma_dn, ky, self.pham_vi, loai, AccountCode.chuan(ma)))

    def lay(self, loai: str, ma: str, lui_nam: int = 0) -> float | None:
        m = self.muc(loai, ma, lui_nam)
        return None if m is None else m.gia_tri

    def _kiem_tra_bang_can_doi(self) -> list[str]:
        """Đẳng thức BS của kỳ hiện tại; vi phạm thì mọi chỉ số dùng BS bị hạ xuống 'uoc_tinh'."""
        v = {m: self.lay("BS", m) for m in ("100", "200", "270", "440")}
        loi = []
        if v["270"] is not None and v["440"] is not None and abs(v["270"] - v["440"]) > DUNG_SAI_CAN_DOI:
            loi.append("BS270 != BS440")
        if None not in (v["100"], v["200"], v["270"]) and abs(v["100"] + v["200"] - v["270"]) > DUNG_SAI_CAN_DOI:
            loi.append("BS100 + BS200 != BS270")
        return loi

    def tong(self, thanh_phan: list[tuple]) -> KetQuaTong:
        """Cộng các thành phần (he_so, loai, ma, kieu[, tuy_chon]); kieu: 'cuoi' | 'dau' | 'bq' (đầu + cuối) / 2."""
        kq = KetQuaTong(0.0)
        for tp in thanh_phan:
            he_so, loai, ma, kieu = tp[:4]
            tuy_chon = len(tp) > 4 and tp[4]
            cac = {"cuoi": [0], "dau": [1], "bq": [0, 1]}[kieu]
            muc = [self.muc(loai, ma, lui) for lui in cac]
            nhan = f"{loai}:{ma}" + {"cuoi": "", "dau": "(kỳ trước)", "bq": "(bq)"}[kieu]
            if any(m is None for m in muc):
                (kq.thieu_tuy_chon if tuy_chon else kq.thieu).append(nhan)
                continue
            kq.nguon.append(nhan)
            kq.tin_cay_thap += [f"{nhan}={m.tin_cay:.2f}" for m in muc if m.tin_cay < NGUONG_TIN_CAY]
            kq.gia_tri += he_so * sum(m.gia_tri for m in muc) / len(muc)
        if kq.thieu:
            kq.gia_tri = None
        return kq


class RatioContext:
    """Trạng thái dùng chung giữa các nhóm chỉ số của MỘT kỳ: dữ liệu kỳ, danh sách kết quả, giá trị trung gian."""

    def __init__(self, dl: DuLieuKy) -> None:
        self.dl = dl
        self.ds: list[dict] = []
        self.gia_tri: dict[str, float | None] = {}
        self.ma_lnst = str(CAU_HINH_CHI_SO["ma_lnst"])
        self.DT, self.GV = [self.C("IS", "10")], [self.C("IS", "11")]
        # LNST: dùng IS60; nếu thiếu thì suy ra từ LNTT - thuế hiện hành - thuế hoãn lại (gắn 'uoc_tinh')
        lnst_goc = [(1, "IS", self.ma_lnst)]
        self.lnst_suy_ra = False
        if self.ma_lnst == "60" and dl.tong([self.C("IS", "60")]).gia_tri is None:
            lnst_goc = [(1, "IS", "50"), (-1, "IS", "51"), (-1, "IS", "52", True)]
            self.lnst_suy_ra = dl.tong([self.C("IS", "50"), self.C("IS", "51", -1)]).gia_tri is not None
        self.lnst_goc = lnst_goc
        self.LNST = [(tp[0], tp[1], tp[2], "cuoi") + tuple(tp[3:]) for tp in lnst_goc]
        self.ghi_lnst = "LNST suy ra từ IS50 - IS51 - IS52 vì thiếu IS60" if self.lnst_suy_ra else ""

    @staticmethod
    def C(loai: str, ma: str, he: int = 1) -> tuple:
        return (he, loai, ma, "cuoi")

    @staticmethod
    def BQ(loai: str, ma: str, he: int = 1) -> tuple:
        return (he, loai, ma, "bq")

    @staticmethod
    def dong(ten, gia_tri, don_vi, cong_thuc, nguon, ghi_chu="", uoc_tinh=False, ly_do_thieu="") -> dict:
        if gia_tri is None or (isinstance(gia_tri, float) and (math.isnan(gia_tri) or math.isinf(gia_tri))):
            return {"ten_chi_so": ten, "gia_tri": None, "don_vi": don_vi, "trang_thai": "khong_xac_dinh",
                    "ma_cong_thuc": cong_thuc, "nguon_dau_vao": nguon,
                    "ghi_chu": ly_do_thieu or ghi_chu or "thiếu dữ liệu đầu vào"}
        return {"ten_chi_so": ten, "gia_tri": gia_tri, "don_vi": don_vi,
                "trang_thai": "uoc_tinh" if uoc_tinh else "tinh_duoc",
                "ma_cong_thuc": cong_thuc, "nguon_dau_vao": nguon, "ghi_chu": ghi_chu}

    def hoan_thien(self, ten, gt, don_vi, cong_thuc, cac_tong: list[KetQuaTong], ghi_chu="", uoc_tinh=False, ly_do=""):
        """Gom ghi chú/độ tin cậy từ các KetQuaTong và thêm một dòng kết quả."""
        nguon = "; ".join(dict.fromkeys(n for t in cac_tong for n in t.nguon))
        ghi = [ghi_chu] if ghi_chu else []
        thieu_tc = [x for t in cac_tong for x in t.thieu_tuy_chon]
        thap = [x for t in cac_tong for x in t.tin_cay_thap]
        if thieu_tc:
            ghi.append(f"thiếu {', '.join(thieu_tc)}, coi bằng 0")
            uoc_tinh = True
        if thap:
            ghi.append(f"đầu vào độ tin cậy thấp: {', '.join(thap)}")
            uoc_tinh = True
        if self.dl.bs_lech and any(n.startswith("BS:") for n in nguon.split("; ")):
            ghi.append("bảng cân đối của kỳ vi phạm " + " và ".join(self.dl.bs_lech))
            uoc_tinh = True
        if not ly_do:
            thieu = [x for t in cac_tong for x in t.thieu]
            ly_do = f"thiếu {', '.join(dict.fromkeys(thieu))}" if thieu else ""
        self.gia_tri[ten] = gt
        self.ds.append(self.dong(ten, gt, don_vi, cong_thuc, nguon, "; ".join(ghi), uoc_tinh, ly_do))
        return gt

    def ti_so(self, ten, tu, mau, don_vi, cong_thuc, nhan=1.0, ghi_chu="", uoc_tinh=False):
        if self.lnst_suy_ra and (tu is self.LNST or mau is self.LNST):
            ghi_chu = "; ".join(x for x in (ghi_chu, self.ghi_lnst) if x)
            uoc_tinh = True
        t, m = self.dl.tong(tu), self.dl.tong(mau)
        gt, ly_do = None, ""
        if t.gia_tri is not None and m.gia_tri is not None:
            if m.gia_tri == 0:
                ly_do = "mẫu số bằng 0"
            else:
                gt = t.gia_tri / m.gia_tri * nhan
        return self.hoan_thien(ten, gt, don_vi, cong_thuc, [t, m], ghi_chu, uoc_tinh, ly_do)

    def tang_truong(self, ten, thanh_phan, ten_hien_thi, suy_ra=False):
        """so sánh cuối kỳ hiện tại với cuối kỳ trước."""
        c = self.dl.tong([(tp[0], tp[1], tp[2], "cuoi") + tuple(tp[3:]) for tp in thanh_phan])
        d = self.dl.tong([(tp[0], tp[1], tp[2], "dau") + tuple(tp[3:]) for tp in thanh_phan])
        gt, ly_do = None, ""
        if c.gia_tri is not None and d.gia_tri is not None:
            if d.gia_tri <= 0:
                ly_do = "kỳ gốc không dương nên không tính tăng trưởng"
            else:
                gt = c.gia_tri / d.gia_tri - 1
        cong_thuc = "/".join(f"{tp[1]}{tp[2]}" for tp in thanh_phan) + "(t) / (t-1) - 1"
        ghi = ten_hien_thi + ("; LNST suy ra từ IS50 - IS51 - IS52 vì thiếu IS60" if suy_ra else "")
        return self.hoan_thien(ten, gt, "ti_le", cong_thuc, [c, d], ghi_chu=ghi, ly_do=ly_do, uoc_tinh=suy_ra)


class RatioGroup(ABC):
    """Một nhóm chỉ số. Lớp con cài đặt compute(ctx) và ghi kết quả vào ctx (đa hình)."""

    nhom: str = ""

    @abstractmethod
    def compute(self, ctx: RatioContext) -> None:
        ...


class ProfitabilityRatios(RatioGroup):
    nhom = "sinh_loi"

    def compute(self, x: RatioContext) -> None:
        C, BQ, DT, LNST, m = x.C, x.BQ, x.DT, x.LNST, x.ma_lnst
        x.ti_so("roe", LNST, [BQ("BS", "400")], "ti_le", f"IS{m} / BQ(BS400)")
        x.ti_so("roe_cong_ty_me", [C("IS", "61")], [BQ("BS", "400"), BQ("BS", "429", -1) + (True,)], "ti_le",
                "IS61 / BQ(BS400 - BS429)", ghi_chu="VCSH của công ty mẹ = VCSH - lợi ích cổ đông không kiểm soát")
        x.ti_so("roa", LNST, [BQ("BS", "270")], "ti_le", f"IS{m} / BQ(BS270)")
        x.ti_so("ros", LNST, DT, "ti_le", f"IS{m} / IS10")
        x.ti_so("gross_margin", [C("IS", "20")], DT, "ti_le", "IS20 / IS10")
        x.ti_so("operating_margin", [C("IS", "30")], DT, "ti_le", "IS30 / IS10",
                ghi_chu="lợi nhuận thuần từ HĐKD (đã gồm doanh thu/chi phí tài chính)")
        x.ti_so("ban_hang_tren_doanh_thu", [C("IS", "25")], DT, "ti_le", "IS25 / IS10")
        x.ti_so("quan_ly_tren_doanh_thu", [C("IS", "26")], DT, "ti_le", "IS26 / IS10")
        x.ti_so("thue_suat_hieu_dung", [C("IS", "51"), C("IS", "52", 1) + (True,)], [C("IS", "50")], "ti_le",
                "(IS51 + IS52) / IS50")
        eps = x.dl.tong([C("IS", "70")])
        x.hoan_thien("eps_co_ban", eps.gia_tri, "dong_tren_co_phieu", "IS70", [eps],
                     ghi_chu="lãi cơ bản trên cổ phiếu theo báo cáo (đã trừ quỹ khen thưởng phúc lợi)")


class LiquidityRatios(RatioGroup):
    nhom = "thanh_khoan"

    def compute(self, x: RatioContext) -> None:
        C = x.C
        x.ti_so("current_ratio", [C("BS", "100")], [C("BS", "310")], "lan", "BS100 / BS310")
        x.ti_so("quick_ratio", [C("BS", "110"), C("BS", "120"), C("BS", "130")], [C("BS", "310")], "lan",
                "(BS110+BS120+BS130) / BS310", ghi_chu="quy ước: tiền + đầu tư tài chính ngắn hạn + phải thu ngắn hạn")
        x.ti_so("cash_ratio", [C("BS", "110")], [C("BS", "310")], "lan", "BS110 / BS310",
                ghi_chu="chỉ tính tiền và tương đương tiền; tiền gửi có kỳ hạn nằm ở BS120")


class LeverageRatios(RatioGroup):
    nhom = "don_bay"

    def compute(self, x: RatioContext) -> None:
        C = x.C
        x.ti_so("d_e", [C("BS", "300")], [C("BS", "400")], "lan", "BS300 / BS400",
                ghi_chu="Tổng nợ phải trả / Vốn chủ sở hữu")
        x.ti_so("debt_to_assets", [C("BS", "300")], [C("BS", "270")], "ti_le", "BS300 / BS270")
        x.ti_so("vay_tren_von_chu", [C("BS", "320"), C("BS", "338")], [C("BS", "400")], "lan",
                "(BS320+BS338) / BS400", ghi_chu="chỉ gồm vay ngắn hạn và vay dài hạn")


class EfficiencyRatios(RatioGroup):
    nhom = "van_hanh"

    def compute(self, x: RatioContext) -> None:
        BQ, DT, GV = x.BQ, x.DT, x.GV
        vq = x.ti_so("vong_quay_hang_ton_kho", GV, [BQ("BS", "140")], "lan", "IS11 / BQ(BS140)")
        dio = None if not vq else SO_NGAY_NAM / vq
        x.hoan_thien("so_ngay_ton_kho", dio, "ngay", f"{SO_NGAY_NAM} / vong_quay_hang_ton_kho", [x.dl.tong(GV)],
                     ly_do="" if vq is not None else "thiếu vòng quay hàng tồn kho")
        dso = x.ti_so("ky_thu_tien_binh_quan", [BQ("BS", "131")], DT, "ngay", f"BQ(BS131) / IS10 x {SO_NGAY_NAM}",
                      nhan=SO_NGAY_NAM, ghi_chu="ước tính: dùng doanh thu thuần thay doanh thu bán chịu", uoc_tinh=True)
        dpo = x.ti_so("so_ngay_tra_tien", [BQ("BS", "311")], GV, "ngay", f"BQ(BS311) / IS11 x {SO_NGAY_NAM}",
                      nhan=SO_NGAY_NAM, ghi_chu="ước tính: dùng giá vốn thay giá trị mua chịu", uoc_tinh=True)
        ccc = None if None in (dio, dso, dpo) else dio + dso - dpo
        x.hoan_thien("ccc", ccc, "ngay", "so_ngay_ton_kho + ky_thu_tien - so_ngay_tra_tien", [KetQuaTong(0.0)],
                     ghi_chu="ước tính vì kỳ thu tiền và số ngày trả tiền dùng giả định", uoc_tinh=True,
                     ly_do="thiếu một trong ba chỉ số thành phần")
        x.ti_so("vong_quay_tai_san", DT, [BQ("BS", "270")], "lan", "IS10 / BQ(BS270)")
        x.ti_so("vong_quay_tscd", DT, [BQ("BS", "220")], "lan", "IS10 / BQ(BS220)", ghi_chu="tài sản cố định (BS220) bình quân")


class DuPontRatios(RatioGroup):
    nhom = "sinh_loi"

    def compute(self, x: RatioContext) -> None:
        BQ, DT, LNST = x.BQ, x.DT, x.LNST
        bien = x.ti_so("dupont_bien_loi_nhuan_rong", LNST, DT, "ti_le", "LNST / DT")
        vong = x.ti_so("dupont_vong_quay_tai_san", DT, [BQ("BS", "270")], "lan", "DT / BQ(TS)")
        don_bay = x.ti_so("dupont_don_bay_tai_chinh", [BQ("BS", "270")], [BQ("BS", "400")], "lan", "BQ(TS) / BQ(VCSH)")
        tich = None if None in (bien, vong, don_bay) else bien * vong * don_bay
        roe = x.gia_tri.get("roe")
        ghi = ""
        if tich is not None and roe is not None and abs(tich - roe) > 1e-9 * max(1.0, abs(roe)):
            ghi = f"tích 3 nhân tố ({tich:.6f}) khác ROE ({roe:.6f}), cần kiểm tra"
        x.hoan_thien("dupont_roe", tich, "ti_le", "bien_ln x vong_quay_ts x don_bay", [KetQuaTong(0.0)], ghi_chu=ghi,
                     ly_do="thiếu nhân tố DuPont")


class EbitdaDebtRatios(RatioGroup):
    nhom = "don_bay"

    def compute(self, x: RatioContext) -> None:
        C, DT, dl = x.C, x.DT, x.dl
        lai_vay, nguon_lai = dl.tong([C("IS", "23")]), "IS23"
        if lai_vay.gia_tri is None:
            lai_vay, nguon_lai = dl.tong([C("CF", "06")]), "CF06"
        khau_hao = dl.tong([C("CF", "02"), (1, "CF", "02#2", "cuoi", True)])
        lntt = dl.tong([C("IS", "50")])
        ebitda = None
        if None not in (lntt.gia_tri, lai_vay.gia_tri, khau_hao.gia_tri):
            ebitda = lntt.gia_tri + lai_vay.gia_tri + khau_hao.gia_tri
        x.hoan_thien("ebitda", ebitda, "dong", f"IS50 + {nguon_lai} + CF02 (+ CF02#2)", [lntt, lai_vay, khau_hao],
                     ghi_chu="EBITDA ước tính = LNTT + chi phí lãi vay + khấu hao/phân bổ; chưa loại thu nhập tài chính",
                     uoc_tinh=True, ly_do="thiếu " + ", ".join(lntt.thieu + lai_vay.thieu + khau_hao.thieu))
        if ebitda is not None and ebitda > 0:
            dt = dl.tong(DT)
            x.hoan_thien("ebitda_margin", ebitda / dt.gia_tri if dt.gia_tri else None, "ti_le", "EBITDA / IS10", [dt],
                         uoc_tinh=True, ly_do="" if dt.gia_tri else "doanh thu thuần bằng 0 hoặc thiếu")
            vay, tien, dt_nh = dl.tong([C("BS", "320"), C("BS", "338")]), dl.tong([C("BS", "110")]), dl.tong([C("BS", "120")])
            if None not in (vay.gia_tri, tien.gia_tri):
                x.hoan_thien("net_debt_ebitda", (vay.gia_tri - tien.gia_tri) / ebitda, "lan",
                             "(BS320+BS338-BS110) / EBITDA", [vay, tien], uoc_tinh=True,
                             ghi_chu="nợ ròng = vay - tiền và tương đương tiền; EBITDA ước tính")
            else:
                x.hoan_thien("net_debt_ebitda", None, "lan", "(BS320+BS338-BS110) / EBITDA", [vay, tien],
                             ly_do="thiếu BS320/338/110")
            if None not in (vay.gia_tri, tien.gia_tri, dt_nh.gia_tri):
                x.hoan_thien("net_debt_ebitda_gom_dau_tu_ngan_han", (vay.gia_tri - tien.gia_tri - dt_nh.gia_tri) / ebitda,
                             "lan", "(BS320+BS338-BS110-BS120) / EBITDA", [vay, tien, dt_nh], uoc_tinh=True,
                             ghi_chu="trừ cả tiền gửi có kỳ hạn/đầu tư ngắn hạn (BS120); âm nghĩa là tiền nhiều hơn nợ vay")
            else:
                x.hoan_thien("net_debt_ebitda_gom_dau_tu_ngan_han", None, "lan", "(BS320+BS338-BS110-BS120) / EBITDA",
                             [vay, tien, dt_nh], ly_do="thiếu BS320/338/110/120")
        else:
            ly = "EBITDA không dương" if ebitda is not None else "thiếu EBITDA"
            for ten in ("ebitda_margin", "net_debt_ebitda", "net_debt_ebitda_gom_dau_tu_ngan_han"):
                x.ds.append(x.dong(ten, None, "ti_le" if ten == "ebitda_margin" else "lan", "EBITDA", "ebitda",
                                   ly_do_thieu=ly))
        # Khả năng trả lãi = EBIT / lãi vay, với EBIT = LNTT + lãi vay
        if lntt.gia_tri is not None and lai_vay.gia_tri not in (None, 0):
            x.hoan_thien("interest_coverage", (lntt.gia_tri + lai_vay.gia_tri) / lai_vay.gia_tri, "lan",
                         f"(IS50 + {nguon_lai}) / {nguon_lai}", [lntt, lai_vay],
                         ghi_chu="EBIT chưa loại thu nhập tài chính", uoc_tinh=True)
        else:
            x.hoan_thien("interest_coverage", None, "lan", f"(IS50 + {nguon_lai}) / {nguon_lai}", [lntt, lai_vay],
                         ly_do="chi phí lãi vay bằng 0 hoặc thiếu")


class GrowthRatios(RatioGroup):
    nhom = "tang_truong"

    def compute(self, x: RatioContext) -> None:
        x.tang_truong("tang_truong_doanh_thu", [(1, "IS", "10")], "doanh thu thuần so với cùng kỳ năm trước")
        x.tang_truong("tang_truong_loi_nhuan_sau_thue", x.lnst_goc, "lợi nhuận sau thuế so với cùng kỳ năm trước",
                      suy_ra=x.lnst_suy_ra)
        x.tang_truong("tang_truong_tong_tai_san", [(1, "BS", "270")], "tổng tài sản so với cuối năm trước")
        x.tang_truong("tang_truong_phai_thu_khach_hang", [(1, "BS", "131")], "phải thu khách hàng so với cuối năm trước")
        x.tang_truong("tang_truong_hang_ton_kho", [(1, "BS", "140")], "hàng tồn kho so với cuối năm trước")


class CashflowRatios(RatioGroup):
    nhom = "dong_tien"

    def compute(self, x: RatioContext) -> None:
        C, dl = x.C, x.dl
        cfo = dl.tong([C("CF", "20")])
        x.hoan_thien("cfo", cfo.gia_tri, "dong", "CF20", [cfo], ghi_chu="lưu chuyển tiền thuần từ hoạt động kinh doanh")
        x.ti_so("ocf_tren_lnst", [C("CF", "20")], x.LNST, "lan", "CF20 / LNST",
                ghi_chu="chất lượng lợi nhuận: lưu chuyển tiền thuần từ HĐKD trên lợi nhuận sau thuế")
        capex = dl.tong([C("CF", "21", -1)])
        x.hoan_thien("capex", capex.gia_tri, "dong", "-CF21", [capex], ghi_chu="chi mua sắm TSCĐ và tài sản dài hạn khác")
        fcf = dl.tong([C("CF", "20"), C("CF", "21")])
        x.hoan_thien("fcf", fcf.gia_tri, "dong", "CF20 + CF21", [fcf],
                     ghi_chu="dòng tiền tự do = CFO - chi đầu tư TSCĐ", uoc_tinh=True)
        dt = dl.tong(x.DT)
        if fcf.gia_tri is not None and dt.gia_tri:
            x.hoan_thien("fcf_margin", fcf.gia_tri / dt.gia_tri, "ti_le", "(CF20 + CF21) / IS10", [fcf, dt], uoc_tinh=True)
        else:
            x.hoan_thien("fcf_margin", None, "ti_le", "(CF20 + CF21) / IS10", [fcf, dt], ly_do="thiếu FCF hoặc doanh thu")


class RatioEngine:
    """Ghép các nhóm chỉ số; thứ tự nhóm giữ như bản gốc để kết quả không đổi."""

    def __init__(self, cac_nhom: list[RatioGroup] | None = None) -> None:
        self._nhom = cac_nhom or [ProfitabilityRatios(), LiquidityRatios(), LeverageRatios(), EfficiencyRatios(),
                                  DuPontRatios(), EbitdaDebtRatios(), GrowthRatios(), CashflowRatios()]

    @property
    def cac_nhom(self) -> list[RatioGroup]:
        return self._nhom

    def tinh_mot_ky(self, dl: DuLieuKy) -> list[dict]:
        ctx = RatioContext(dl)
        for nhom in self._nhom:
            nhom.compute(ctx)
        return ctx.ds

    def tinh(self, items: pd.DataFrame) -> pd.DataFrame:
        """Chỉ số cho mọi (doanh nghiệp, kỳ, phạm vi) có dữ liệu. Kết quả theo cột COT_RATIOS."""
        chi_muc = RatioIndex.xay(items)
        hang = []
        for ma_dn, ky, pham_vi in sorted({(k[0], k[1], k[2]) for k in chi_muc}):
            if not ky.isdigit():
                continue
            for d in self.tinh_mot_ky(DuLieuKy(chi_muc, ma_dn, ky, pham_vi)):
                hang.append({"ma_dn": ma_dn, "ky": ky, "pham_vi": pham_vi, **d})
        return pd.DataFrame(hang, columns=COT_RATIOS)

    @staticmethod
    def bang_rong(ratios: pd.DataFrame) -> pd.DataFrame:
        """Mỗi (ma_dn, ky, pham_vi) một dòng, mỗi chỉ số một cột."""
        if ratios.empty:
            return ratios
        return (ratios.pivot_table(index=["ma_dn", "ky", "pham_vi"], columns="ten_chi_so", values="gia_tri",
                                   aggfunc="first").reset_index())

    def nhom_cua(self, ten_chi_so: str) -> str:
        """Nhóm của một chỉ số, dựa trên tiền tố tên (dùng cho benchmark)."""
        t = ten_chi_so
        if t.startswith("tang_truong"):
            return "tang_truong"
        if t in ("current_ratio", "quick_ratio", "cash_ratio"):
            return "thanh_khoan"
        if t in ("d_e", "debt_to_assets", "vay_tren_von_chu", "net_debt_ebitda", "net_debt_ebitda_gom_dau_tu_ngan_han",
                 "interest_coverage"):
            return "don_bay"
        if t in ("vong_quay_hang_ton_kho", "so_ngay_ton_kho", "ky_thu_tien_binh_quan", "so_ngay_tra_tien", "ccc",
                 "vong_quay_tai_san", "vong_quay_tscd"):
            return "van_hanh"
        return "sinh_loi"


class ValidateStep(PipelineStep):
    """financial_items.csv -> co_can_doi.csv, ratios.csv, ratios_wide.csv (+ bao_cao_do_chinh_xac.xlsx nếu có đáp án)."""

    ten_buoc = "validate"

    def __init__(self, engine: RatioEngine | None = None, consistency: ConsistencyService | None = None) -> None:
        super().__init__()
        self._engine = engine or RatioEngine()
        self._consistency = consistency or ConsistencyService()

    def execute(self, duong_items: Path | None = None, thu_muc_ra: Path | None = None, duong_dap_an: Path | None = None,
                duong_pages: Path | None = None, **_) -> dict:
        ra = Path(thu_muc_ra or PROCESSED_DIR)
        items = ItemIndex.doc_items(Path(duong_items or ra / "financial_items.csv"))
        can_doi = self._consistency.chay(items)
        TableIO.ghi_csv(ra / "co_can_doi.csv", can_doi, COT_CO_CAN_DOI)
        chi_so = self._engine.tinh(items)
        TableIO.ghi_csv(ra / "ratios.csv", chi_so, COT_RATIOS)
        TableIO.ghi_csv(ra / "ratios_wide.csv", self._engine.bang_rong(chi_so))
        tk = {"so_quy_tac": len(can_doi), "so_lech": int((can_doi["ket_qua"] == "lech").sum()),
              "so_thieu": int((can_doi["ket_qua"] == "thieu_du_lieu").sum()), "so_chi_so": len(chi_so)}
        if duong_dap_an and Path(duong_dap_an).exists():
            trang = TableIO.doc_jsonl(duong_pages) if duong_pages and Path(duong_pages).exists() else None
            kq = AccuracyEvaluator.so_sanh_voi_dap_an(items, AccuracyEvaluator.doc_dap_an(Path(duong_dap_an)), trang)
            AccuracyEvaluator.ghi_bao_cao_do_chinh_xac(ra / "bao_cao_do_chinh_xac.xlsx", kq)
            ct = kq["chi_tiet"]
            tk.update(so_dong_dap_an=len(ct), so_khop=int((ct["ket_qua"] == "khop").sum()),
                      so_sai=int((ct["ket_qua"] == "sai").sum()), so_thieu_dap_an=int((ct["ket_qua"] == "thieu").sum()))
            theo_dn = ct.groupby("ma_dn")["ket_qua"].value_counts().unstack(fill_value=0)
            tk["theo_dn"] = {dn: {k: int(v) for k, v in r.items()} for dn, r in theo_dn.iterrows()}
        else:
            log.warning("Chưa có đáp án chuẩn, bỏ qua bao_cao_do_chinh_xac.xlsx")
        return tk


class ConsistencyQuery:
    """Đọc co_can_doi.csv đã ghi bởi pipeline và lọc cho API."""

    def __init__(self, kho) -> None:
        self._kho = kho

    def liet_ke(self, ma_dn: str | None = None, ky: str | None = None, ket_qua: str | None = None) -> list[dict]:
        import json
        df = self._kho.can_doi()
        for cot, v in (("ma_dn", ma_dn.upper() if ma_dn else None), ("ky", ky), ("ket_qua", ket_qua)):
            if v:
                df = df[df[cot].astype(str) == str(v)]
        return json.loads(df.to_json(orient="records", force_ascii=False))
