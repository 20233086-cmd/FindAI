"""
Engine kiểm tra cân đối BCTC.

Engine chỉ GHI NHẬN sai lệch, không tự sửa số liệu.  Output: data/processed/co_can_doi.csv
"""
from __future__ import annotations

import pandas as pd

from core.schema import COT_CO_CAN_DOI
from modules.extract.extractor import nam_bao_cao
from modules.validate.tra_cuu import tao_chi_muc, tinh_dung_sai

# ---- C2. Engine kiểm tra cân đối ---------------------------------------------

# Mỗi vế là danh sách (loại báo cáo, mã số, dấu +1/-1, tùy chọn). Vế tùy chọn thiếu thì tính bằng 0.
# "ap_dung" giới hạn quy tắc cho một phạm vi báo cáo.
QUY_TAC_CAN_DOI: list[dict] = [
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


def _tinh_ve(ve: list[tuple], chi_muc: dict, ma_dn: str, ky: str, pham_vi: str) -> tuple[float | None, str, int]:
    """Cộng một vế của quy tắc. Trả về (tổng hoặc None nếu thiếu dữ liệu bắt buộc, đơn vị, số thành phần)."""
    tong, don_vi, so_tp = 0.0, "khong_ro", 0
    for loai, ma, dau, tuy_chon in ve:
        # Thử lấy trực tiếp bằng khóa 5 phần tử
        muc = chi_muc.get((ma_dn, ky, pham_vi, loai, ma))
        
        # Nếu chưa tìm thấy, fallback quét prefix trong chi_muc
        if muc is None:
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


def kiem_tra_can_doi(items: pd.DataFrame) -> pd.DataFrame:
    """Chạy toàn bộ quy tắc cân đối cho từng (doanh nghiệp, kỳ, phạm vi) và liệt kê kết quả.

    ket_qua: dat | lech | thieu_du_lieu. Engine chỉ GHI NHẬN sai lệch, không tự sửa số liệu.
    """
    chi_muc = tao_chi_muc(items)
    cac_nhom = sorted({(k[0], k[1], k[2]) for k in chi_muc})
    hang = []
    for ma_dn, ky, pham_vi in cac_nhom:
        for qt in QUY_TAC_CAN_DOI:
            if qt.get("ap_dung") and qt["ap_dung"] != pham_vi:
                continue
            a, dv_a, n_a = _tinh_ve(qt["trai"], chi_muc, ma_dn, ky, pham_vi)
            b, dv_b, n_b = _tinh_ve(qt["phai"], chi_muc, ma_dn, ky, pham_vi)
            dong = {"ma_dn": ma_dn, "ky": ky, "pham_vi": pham_vi, "quy_tac": qt["ma"], "chi_tieu": qt["mo_ta"],
                    "gia_tri_a": a, "gia_tri_b": b, "chenh_lech": None, "dung_sai": None, "ket_qua": "thieu_du_lieu"}
            if a is not None and b is not None:
                don_vi = dv_a if dv_a != "khong_ro" else dv_b
                dung_sai = tinh_dung_sai(don_vi, max(n_a, n_b))
                chenh = a - b
                dong.update(chenh_lech=chenh, dung_sai=dung_sai,
                            ket_qua="dat" if abs(chenh) <= dung_sai else "lech")
            hang.append(dong)
    return pd.DataFrame(hang, columns=COT_CO_CAN_DOI)


def kiem_tra_dau_ky_cuoi_ky_truoc(items: pd.DataFrame) -> pd.DataFrame:
    """So số cuối kỳ năm T-1 (báo cáo năm T-1) với số đầu kỳ ghi trong báo cáo năm T, cho các chỉ tiêu bảng cân đối.

    Lệch có thể do điều chỉnh hồi tố; engine chỉ ghi nhận (quy tắc DK01), người dùng tự đánh giá.
    """
    df = items[(~items["co_loi"]) & items["gia_tri_chuan"].notna() & (items["bao_cao"] == "BS")].copy()
    df["nam_bc"] = df["tep"].map(nam_bao_cao)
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
            dung_sai = tinh_dung_sai(str(cuoi_ky_truoc.iloc[0]["don_vi"]), 1)
            hang.append({"ma_dn": ma_dn, "ky": str(nam_t), "pham_vi": pham_vi, "quy_tac": "DK01",
                         "chi_tieu": f"BS {ma_so}: cuối kỳ {nam_t - 1} (báo cáo {nam_t - 1}) so với đầu kỳ trong báo cáo {nam_t}",
                         "gia_tri_a": a, "gia_tri_b": b, "chenh_lech": a - b, "dung_sai": dung_sai,
                         "ket_qua": "dat" if abs(a - b) <= dung_sai else "lech"})
    return pd.DataFrame(hang, columns=COT_CO_CAN_DOI)
