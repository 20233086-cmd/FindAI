"""
Tính bộ chỉ số tài chính bằng công thức xác định (LLM không tự tính).

Output: data/processed/ratios.csv
"""
from __future__ import annotations

import math

import pandas as pd

from core.config import CAU_HINH_CHI_SO, SO_NGAY_NAM
from core.schema import COT_RATIOS
from modules.validate.tra_cuu import tao_chi_muc

# ---- C3. Tính bộ chỉ số tài chính ---------------------------------------------

class DuLieuKy:
    """Truy cập nhanh các số của một (doanh nghiệp, kỳ, phạm vi) và số cuối kỳ trước để tính bình quân."""

    def __init__(self, chi_muc: dict, ma_dn: str, ky: str, pham_vi: str):
        self.chi_muc, self.ma_dn, self.ky, self.pham_vi = chi_muc, ma_dn, ky, pham_vi

    def lay(self, loai: str, ma: str, lui_nam: int = 0) -> float | None:
        """Giá trị của chỉ tiêu ở kỳ hiện tại (lui_nam = 0) hoặc lùi về các năm trước (lui_nam = 1, 2...)."""
        ky = str(int(self.ky) - lui_nam)
        muc = self.chi_muc.get((self.ma_dn, ky, self.pham_vi, loai, ma))
        return None if muc is None else muc["gia_tri"]

    def binh_quan(self, loai: str, ma: str) -> float | None:
        """Số dư bình quân = (đầu kỳ + cuối kỳ) / 2; thiếu một trong hai số thì trả về None."""
        cuoi, dau = self.lay(loai, ma), self.lay(loai, ma, 1)
        return None if cuoi is None or dau is None else (cuoi + dau) / 2


def _chi_so(ten: str, gia_tri: float | None, don_vi: str, cong_thuc: str, nguon: str, ghi_chu: str = "",
            uoc_tinh: bool = False, ly_do_thieu: str = "thiếu dữ liệu đầu vào") -> dict:
    """Tạo một dòng kết quả chỉ số. Thiếu giá trị -> khong_xac_dinh; có giá trị nhưng dùng giả định -> uoc_tinh."""
    if gia_tri is None or (isinstance(gia_tri, float) and (math.isnan(gia_tri) or math.isinf(gia_tri))):
        return {"ten_chi_so": ten, "gia_tri": None, "don_vi": don_vi, "trang_thai": "khong_xac_dinh",
                "ma_cong_thuc": cong_thuc, "nguon_dau_vao": nguon, "ghi_chu": ghi_chu or ly_do_thieu}
    return {"ten_chi_so": ten, "gia_tri": gia_tri, "don_vi": don_vi,
            "trang_thai": "uoc_tinh" if uoc_tinh else "tinh_duoc",
            "ma_cong_thuc": cong_thuc, "nguon_dau_vao": nguon, "ghi_chu": ghi_chu}


def _chia(a: float | None, b: float | None) -> tuple[float | None, str]:
    """Chia an toàn: thiếu số hoặc mẫu số bằng 0 thì trả về (None, lý do) thay vì một tỷ lệ gây hiểu sai."""
    if a is None or b is None:
        return None, "thiếu dữ liệu đầu vào hoặc thiếu số đầu kỳ để tính bình quân"
    if b == 0:
        return None, "mẫu số bằng 0"
    return a / b, ""


def tinh_chi_so_mot_ky(dl: DuLieuKy) -> list[dict]:
    """Tính toàn bộ chỉ số cho một kỳ: sinh lời, thanh khoản, đòn bẩy, vận hành, DuPont, EBITDA.

    Chỉ số dùng giả định (kỳ thu tiền, số ngày trả tiền, EBITDA) được gắn trạng thái 'uoc_tinh' kèm ghi chú.
    """
    ma_lnst = CAU_HINH_CHI_SO["ma_lnst"]
    lnst, dt, gv = dl.lay("IS", ma_lnst), dl.lay("IS", "10"), dl.lay("IS", "11")
    ds: list[dict] = []

    def them(ten, tu, mau, don_vi, cong_thuc, nguon, ghi_chu="", uoc_tinh=False, nhan=1.0):
        """Tính tu/mau (x nhan) rồi thêm vào danh sách kết quả."""
        gt, ly_do = _chia(tu, mau)
        if gt is not None:
            gt *= nhan
        ds.append(_chi_so(ten, gt, don_vi, cong_thuc, nguon, ghi_chu or ly_do, uoc_tinh))
        return gt

    # --- Nhóm sinh lời ---
    roe = them("roe", lnst, dl.binh_quan("BS", "400"), "ti_le", f"IS{ma_lnst} / BQ(BS400)", f"IS:{ma_lnst}; BS:400")
    them("roa", lnst, dl.binh_quan("BS", "270"), "ti_le", f"IS{ma_lnst} / BQ(BS270)", f"IS:{ma_lnst}; BS:270")
    them("ros", lnst, dt, "ti_le", f"IS{ma_lnst} / IS10", f"IS:{ma_lnst}; IS:10")
    them("gross_margin", dl.lay("IS", "20"), dt, "ti_le", "IS20 / IS10", "IS:20; IS:10")

    # --- Nhóm thanh khoản và đòn bẩy ---
    them("current_ratio", dl.lay("BS", "100"), dl.lay("BS", "310"), "lan", "BS100 / BS310", "BS:100; BS:310")
    tien, dtnh, pt = dl.lay("BS", "110"), dl.lay("BS", "120"), dl.lay("BS", "130")
    tu_quick = None if None in (tien, dtnh, pt) else tien + dtnh + pt
    them("quick_ratio", tu_quick, dl.lay("BS", "310"), "lan", "(BS110+BS120+BS130) / BS310",
         "BS:110; BS:120; BS:130; BS:310", "quy ước nguyên mẫu: tiền + đầu tư TC ngắn hạn + phải thu ngắn hạn")
    them("d_e", dl.lay("BS", "300"), dl.lay("BS", "400"), "lan", "BS300 / BS400", "BS:300; BS:400",
         "D/E = Tổng nợ phải trả / Vốn chủ sở hữu")

    # --- Nhóm vận hành ---
    ton_kho_bq = dl.binh_quan("BS", "140")
    vong_quay = them("vong_quay_hang_ton_kho", gv, ton_kho_bq, "lan", "IS11 / BQ(BS140)", "IS:11; BS:140")
    dio = None if not vong_quay else SO_NGAY_NAM / vong_quay
    ds.append(_chi_so("so_ngay_ton_kho", dio, "ngay", f"{SO_NGAY_NAM} / vong_quay_hang_ton_kho", "IS:11; BS:140"))
    dso = them("ky_thu_tien_binh_quan", dl.binh_quan("BS", "131"), dt, "ngay", f"BQ(BS131) / IS10 x {SO_NGAY_NAM}",
               "BS:131; IS:10", "ước tính: dùng doanh thu thuần thay doanh thu bán chịu", True, SO_NGAY_NAM)
    dpo = them("so_ngay_tra_tien", dl.binh_quan("BS", "311"), gv, "ngay", f"BQ(BS311) / IS11 x {SO_NGAY_NAM}",
               "BS:311; IS:11", "ước tính: dùng giá vốn thay giá trị mua chịu", True, SO_NGAY_NAM)
    ccc = None if None in (dio, dso, dpo) else dio + dso - dpo
    ds.append(_chi_so("ccc", ccc, "ngay", "so_ngay_ton_kho + ky_thu_tien - so_ngay_tra_tien", "các chỉ số trên",
                      "ước tính vì kỳ thu tiền và số ngày trả tiền dùng giả định", uoc_tinh=True))

    # --- DuPont 3 nhân tố ---
    bien_ln = None if (lnst is None or not dt) else lnst / dt
    ts_bq, vcsh_bq = dl.binh_quan("BS", "270"), dl.binh_quan("BS", "400")
    vong_quay_ts = None if (dt is None or not ts_bq) else dt / ts_bq
    don_bay = None if (ts_bq is None or not vcsh_bq) else ts_bq / vcsh_bq
    ds.append(_chi_so("dupont_bien_loi_nhuan_rong", bien_ln, "ti_le", "LNST / DT", f"IS:{ma_lnst}; IS:10"))
    ds.append(_chi_so("dupont_vong_quay_tai_san", vong_quay_ts, "lan", "DT / BQ(TS)", "IS:10; BS:270"))
    ds.append(_chi_so("dupont_don_bay_tai_chinh", don_bay, "lan", "BQ(TS) / BQ(VCSH)", "BS:270; BS:400"))
    tich = None if None in (bien_ln, vong_quay_ts, don_bay) else bien_ln * vong_quay_ts * don_bay
    ghi_chu_dp = ""
    if tich is not None and roe is not None and abs(tich - roe) > 1e-9 * max(1.0, abs(roe)):
        ghi_chu_dp = f"tích 3 nhân tố ({tich:.6f}) khác ROE ({roe:.6f}), cần kiểm tra"
    ds.append(_chi_so("dupont_roe", tich, "ti_le", "bien_ln x vong_quay_ts x don_bay", "3 nhân tố trên", ghi_chu_dp))

    # --- EBITDA (ước tính) ---
    lntt = dl.lay("IS", "50")
    lai_vay = dl.lay("IS", "23") if dl.lay("IS", "23") is not None else dl.lay("CF", "06")
    khau_hao = dl.lay("CF", "02")
    ebitda = None if None in (lntt, lai_vay, khau_hao) else lntt + lai_vay + khau_hao
    ghi_chu_eb = "EBITDA ước tính = LNTT + chi phí lãi vay + khấu hao (CF 02)"
    ds.append(_chi_so("ebitda", ebitda, "dong_bao_cao", "IS50 + IS23 + CF02", "IS:50; IS:23 (hoặc CF:06); CF:02",
                      ghi_chu_eb, uoc_tinh=True))
    if ebitda is not None and ebitda <= 0:
        ds.append(_chi_so("ebitda_margin", None, "ti_le", "EBITDA / IS10", "ebitda; IS:10", "EBITDA không dương"))
        ds.append(_chi_so("net_debt_ebitda", None, "lan", "(BS320+BS338-BS110) / EBITDA", "BS; ebitda",
                          "EBITDA không dương"))
    else:
        them("ebitda_margin", ebitda, dt, "ti_le", "EBITDA / IS10", "ebitda; IS:10", ghi_chu_eb, True)
        vay_nh, vay_dh = dl.lay("BS", "320"), dl.lay("BS", "338")
        no_rong = None if None in (vay_nh, vay_dh, tien) else vay_nh + vay_dh - tien
        them("net_debt_ebitda", no_rong, ebitda, "lan", "(BS320+BS338-BS110) / EBITDA", "BS:320; BS:338; BS:110; ebitda",
             "nợ ròng = vay ngắn hạn + vay dài hạn - tiền và tương đương tiền; EBITDA ước tính", True)
    return ds


def tinh_chi_so(items: pd.DataFrame) -> pd.DataFrame:
    """Tính chỉ số cho mọi (doanh nghiệp, kỳ, phạm vi) có dữ liệu. Kết quả theo cột COT_RATIOS."""
    chi_muc = tao_chi_muc(items)
    cac_nhom = sorted({(k[0], k[1], k[2]) for k in chi_muc})
    hang = []
    for ma_dn, ky, pham_vi in cac_nhom:
        if not ky.isdigit():
            continue
        for d in tinh_chi_so_mot_ky(DuLieuKy(chi_muc, ma_dn, ky, pham_vi)):
            hang.append({"ma_dn": ma_dn, "ky": ky, "pham_vi": pham_vi, **d})
    return pd.DataFrame(hang, columns=COT_RATIOS)
