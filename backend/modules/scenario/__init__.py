"""
Phân tích độ nhạy 3 biến (lãi suất, giá nguyên vật liệu, tỷ giá) tới LNTT, LNST, CFO.

Đơn vị: tỷ VND. Đây là mô hình độ nhạy MỘT NĂM, tuyến tính, không phải dự báo:
  - Lãi suất: toàn bộ dư nợ vay được định giá lại theo mức thay đổi (không phân biệt vay cố định/thả nổi).
  - Nguyên vật liệu: chi phí NVL = giá vốn x tỷ trọng NVL do người dùng chọn.
  - Tỷ giá: tác động = -thay đổi tỷ giá x vị thế nợ ngoại tệ ròng do người dùng nhập (dương = nợ ròng bằng ngoại tệ,
    VND mất giá thì lỗ). Báo cáo tài chính không có sẵn con số này nên mặc định 0, KHÔNG tự bịa.
Các giả định được trả về trong kết quả (gia_dinh) để giao diện hiển thị cho người dùng.
"""
from __future__ import annotations

from typing import Any, Dict, List

THIEU_BAT_BUOC = ("doanh_thu", "cogs", "lntt", "du_no_vay")


def lay_base_data(ma_dn: str, ky: int | str) -> Dict[str, Any]:
    """Dựng dữ liệu cơ sở (tỷ VND) từ financial_items của kỳ. Trả về {'base_data', 'thieu', 'nguon'}."""
    from modules.common import du_lieu as dl

    it = dl.doc_items(ma_dn, ky)
    ty = lambda v: None if v is None else v / 1e9  # noqa: E731
    g = lambda bc, ma, n=1: ty(dl.lay_gia_tri(it, bc, ma, n))  # noqa: E731
    vay_ngan, vay_dai = g("BS", "320"), g("BS", "338")
    ban_hang, quan_ly = g("IS", "25"), g("IS", "26")
    kh1, kh2 = g("CF", "02"), g("CF", "02", 2)
    lntt, thue_ht, thue_hl = g("IS", "50"), g("IS", "51"), g("IS", "52")
    suy_ra: List[str] = []
    cogs = g("IS", "11")
    if cogs is None and g("IS", "10") is not None and g("IS", "20") is not None:
        cogs = g("IS", "10") - g("IS", "20")          # IS20 = IS10 - IS11
        suy_ra.append("cogs = IS10 - IS20 (không đọc được IS11)")
    base = {
        "doanh_thu": g("IS", "10"), "cogs": cogs, "lntt": lntt,
        "chi_phi_lai": g("IS", "23"),
        "du_no_vay": None if vay_ngan is None else vay_ngan + (vay_dai or 0.0),
        "khau_hao": None if kh1 is None else kh1 + (kh2 or 0.0),
        # Chi phí cố định chỉ là xấp xỉ: chi phí bán hàng + quản lý doanh nghiệp
        "chi_phi_co_dinh": None if ban_hang is None or quan_ly is None else ban_hang + quan_ly,
        "thue_suat_hieu_dung": None if not lntt or thue_ht is None else (thue_ht + (thue_hl or 0.0)) / lntt,
    }
    thieu = [k for k in THIEU_BAT_BUOC if base.get(k) is None]
    return {"base_data": base, "thieu": thieu, "suy_ra": suy_ra,
            "nguon": "financial_items.csv: IS10, IS11, IS23, IS25, IS26, IS50, IS51, IS52, BS320, BS338, CF02"}


def run_scenario(
    base_data: Dict[str, float],
    delta_interest: float = 0.0,
    delta_material: float = 0.0,
    delta_fx: float = 0.0,
    tax_rate: float | None = None,
    ty_trong_nvl: float = 1.0,
    vi_the_ngoai_te_rong: float = 0.0,
) -> Dict[str, Any]:
    """Chạy mô phỏng độ nhạy 3 biến.

    delta_interest: thay đổi lãi suất (điểm %, +1.0 = +1%); delta_material: biến động giá NVL (%);
    delta_fx: biến động tỷ giá USD/VND (%, + = VND mất giá); ty_trong_nvl: tỷ trọng NVL trong giá vốn (0..1);
    vi_the_ngoai_te_rong: nợ ngoại tệ ròng quy VND (tỷ). tax_rate: mặc định lấy thuế suất hiệu dụng của kỳ, rồi 20%.
    """
    thieu = [k for k in THIEU_BAT_BUOC if base_data.get(k) is None]
    if thieu:
        raise ValueError(f"Thiếu dữ liệu cơ sở để mô phỏng: {', '.join(thieu)}")
    if not 0.0 <= ty_trong_nvl <= 1.0:
        raise ValueError("ty_trong_nvl phải nằm trong [0, 1]")
    thue = tax_rate if tax_rate is not None else (base_data.get("thue_suat_hieu_dung") or 0.20)

    doanh_thu, cogs, lntt = base_data["doanh_thu"], base_data["cogs"], base_data["lntt"]
    impact_interest = -(delta_interest / 100.0) * base_data["du_no_vay"]
    impact_material = -(delta_material / 100.0) * cogs * ty_trong_nvl
    impact_fx = -(delta_fx / 100.0) * vi_the_ngoai_te_rong
    total = impact_interest + impact_material + impact_fx
    new_lntt = lntt + total
    delta_lnst = total * (1.0 - thue)
    new_lnst = lntt * (1.0 - thue) + delta_lnst
    khau_hao = base_data.get("khau_hao") or 0.0
    new_cfo = new_lntt + khau_hao - max(new_lntt, 0.0) * thue    # chưa tính biến động vốn lưu động

    new_cogs = cogs - impact_material
    bien_gop_moi = (doanh_thu - new_cogs) / doanh_thu if doanh_thu > 0 else 0.0
    chi_phi_co_dinh = base_data.get("chi_phi_co_dinh")
    break_even = (chi_phi_co_dinh / bien_gop_moi) if chi_phi_co_dinh is not None and bien_gop_moi > 0 else None

    tornado = sorted(
        [{"bien_so": "Lãi suất vay", "delta_lntt": impact_interest, "muc_do_anh_huong": abs(impact_interest)},
         {"bien_so": "Giá nguyên vật liệu", "delta_lntt": impact_material, "muc_do_anh_huong": abs(impact_material)},
         {"bien_so": "Tỷ giá USD/VND", "delta_lntt": impact_fx, "muc_do_anh_huong": abs(impact_fx)}],
        key=lambda x: x["muc_do_anh_huong"], reverse=True)
    gia_dinh: List[str] = [
        "Mô hình tuyến tính một năm, không phải dự báo.",
        "Mọi dư nợ vay được định giá lại theo thay đổi lãi suất (không phân biệt vay cố định/thả nổi).",
        f"Chi phí nguyên vật liệu = {ty_trong_nvl:.0%} giá vốn hàng bán.",
        ("Vị thế nợ ngoại tệ ròng bằng 0 nên biến động tỷ giá không tác động; hãy nhập vị thế thực tế để xem."
         if not vi_the_ngoai_te_rong else f"Vị thế nợ ngoại tệ ròng {vi_the_ngoai_te_rong:,.1f} tỷ VND do người dùng nhập."),
        f"Thuế suất áp dụng {thue:.1%}" + (" (thuế suất hiệu dụng của kỳ)." if tax_rate is None and base_data.get("thue_suat_hieu_dung") else "."),
        "CFO dự báo chưa tính biến động vốn lưu động.",
        "Điểm hòa vốn = chi phí cố định (xấp xỉ bằng chi phí bán hàng + quản lý) / biên lợi nhuận gộp mới.",
    ]
    return {"base_lntt": lntt, "new_lntt": new_lntt, "delta_lntt": total, "new_lnst": new_lnst, "delta_lnst": delta_lnst,
            "cfo_du_bao": new_cfo, "break_even_point": break_even, "thue_suat": thue, "tornado_data": tornado,
            "gia_dinh": gia_dinh}
