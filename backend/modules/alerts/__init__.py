"""
Cảnh báo rủi ro tài chính theo quy tắc, tính từ số liệu thật của pipeline.

Ngưỡng dưới đây là ngưỡng THAM KHẢO phổ biến cho doanh nghiệp sản xuất/phân phối, không phải chuẩn bắt buộc;
hãy hiệu chỉnh theo ngành (truyền `thresholds`). Quy tắc không đủ dữ liệu để đánh giá được ghi nhận riêng thay vì
coi giá trị thiếu là 0 (bản cũ coi CFO thiếu là 0 nên không bao giờ cảnh báo, và bật 'lệch mốc thời gian' cố định).
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

NGUONG_MAC_DINH: Dict[str, float] = {
    "max_receivables_growth_diff": 15.0,   # điểm %: phải thu tăng nhanh hơn doanh thu quá mức này
    "max_inventory_growth_diff": 20.0,     # điểm %: tồn kho tăng nhanh hơn doanh thu quá mức này
    "min_cfo": 0.0,                        # đồng: dòng tiền kinh doanh không được âm
    "min_current_ratio": 1.0,              # lần
    "max_d_e": 2.0,                        # lần: tổng nợ / vốn chủ sở hữu
    "min_interest_coverage": 3.0,          # lần: EBIT / chi phí lãi vay (dưới 1,5 là mức nghiêm trọng)
    "min_ocf_tren_lnst": 0.7,              # lần: dòng tiền kinh doanh / lợi nhuận sau thuế
}


def _ty(v: float) -> str:
    return f"{v / 1e9:,.1f} tỷ VND".replace(",", "§").replace(".", ",").replace("§", ".")


def check_financial_alerts(
    ratios: Dict[str, float],
    growth_data: Dict[str, float],
    thresholds: Optional[Dict[str, float]] = None,
    chat_luong: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    """Phân tích và phát hiện cảnh báo.

    ratios: chỉ số của một kỳ, tên theo ratios.csv ('cfo' tính bằng đồng, 'roe'... là tỉ lệ).
    growth_data: tăng trưởng theo điểm % ('revenue_growth', 'receivables_growth', 'inventory_growth').
    chat_luong: {'so_vi_pham': int, 'chi_tiet': [str]} - vi phạm cân đối kế toán của kỳ (xem canh_bao_cho).
    Trả về danh sách {quy_tac, muc_do, gia_tri, nguon, mo_ta}; muc_do: HIGH | MEDIUM | INFO.
    """
    nguong = {**NGUONG_MAC_DINH, **(thresholds or {})}
    alerts: List[Dict[str, Any]] = []
    thieu: List[str] = []

    def them(quy_tac, muc_do, gia_tri, nguon, mo_ta):
        alerts.append({"quy_tac": quy_tac, "muc_do": muc_do, "gia_tri": gia_tri, "nguon": nguon, "mo_ta": mo_ta})

    # 1. Dòng tiền kinh doanh âm
    cfo = ratios.get("cfo")
    if cfo is None:
        thieu.append("Dòng tiền kinh doanh (thiếu CF20)")
    elif cfo < nguong["min_cfo"]:
        them("Dòng tiền kinh doanh âm (CFO Negative)", "HIGH", _ty(cfo), "Báo cáo lưu chuyển tiền tệ",
             "Dòng tiền thuần từ hoạt động kinh doanh âm báo hiệu rủi ro thanh khoản.")

    # 2-3. Phải thu / tồn kho tăng nhanh hơn doanh thu
    rev = growth_data.get("revenue_growth")
    for khoa, ten, ngu, nguon, muc in (
            ("receivables_growth", "Khoản phải thu khách hàng", "max_receivables_growth_diff",
             "Bảng cân đối kế toán và Báo cáo KQKD", "HIGH"),
            ("inventory_growth", "Hàng tồn kho", "max_inventory_growth_diff", "Bảng cân đối kế toán", "MEDIUM")):
        g = growth_data.get(khoa)
        if g is None or rev is None:
            thieu.append(f"{ten} so với doanh thu (thiếu số liệu tăng trưởng)")
        elif g - rev > nguong[ngu]:
            them(f"{ten} tăng nhanh hơn doanh thu", muc, f"+{g - rev:.1f} điểm % so với tăng trưởng doanh thu", nguon,
                 f"{ten} tăng {g:.1f}% trong khi doanh thu thuần tăng {rev:.1f}%.")

    # 4-7. Thanh khoản, đòn bẩy, khả năng trả lãi, chất lượng lợi nhuận
    cr = ratios.get("current_ratio")
    if cr is None:
        thieu.append("Thanh khoản hiện hành")
    elif cr < nguong["min_current_ratio"]:
        them("Thanh khoản hiện hành thấp", "MEDIUM", f"{cr:.2f} lần", "Bảng cân đối kế toán",
             f"Tài sản ngắn hạn chỉ bằng {cr:.2f} lần nợ ngắn hạn (ngưỡng tham khảo {nguong['min_current_ratio']:.1f}).")
    de = ratios.get("d_e")
    if de is None:
        thieu.append("Đòn bẩy nợ/vốn chủ")
    elif de > nguong["max_d_e"]:
        them("Đòn bẩy tài chính cao", "MEDIUM", f"{de:.2f} lần", "Bảng cân đối kế toán",
             f"Tổng nợ phải trả bằng {de:.2f} lần vốn chủ sở hữu (ngưỡng tham khảo {nguong['max_d_e']:.1f}).")
    ic = ratios.get("interest_coverage")
    if ic is None:
        thieu.append("Khả năng trả lãi vay (thiếu chi phí lãi vay hoặc bằng 0)")
    elif ic < nguong["min_interest_coverage"]:
        them("Khả năng trả lãi vay thấp", "HIGH" if ic < 1.5 else "MEDIUM", f"{ic:.2f} lần", "Báo cáo KQKD",
             "EBIT chỉ gấp {:.2f} lần chi phí lãi vay (EBIT chưa loại thu nhập tài chính).".format(ic))
    oc = ratios.get("ocf_tren_lnst")
    if oc is None:
        thieu.append("Chất lượng lợi nhuận (CFO/LNST)")
    elif oc < nguong["min_ocf_tren_lnst"]:
        them("Chất lượng lợi nhuận thấp", "MEDIUM", f"{oc:.2f} lần", "Lưu chuyển tiền tệ và KQKD",
             "Dòng tiền kinh doanh thấp hơn nhiều so với lợi nhuận sau thuế.")

    # 8. Chất lượng dữ liệu: số liệu của kỳ vi phạm đẳng thức kế toán -> mọi kết luận ở trên kém tin cậy
    if chat_luong and chat_luong.get("so_vi_pham", 0) > 0:
        them("Dữ liệu kỳ này vi phạm cân đối kế toán", "HIGH", f"{chat_luong['so_vi_pham']} quy tắc lệch",
             "Kiểm tra cân đối (co_can_doi.csv)",
             "Có thể do OCR đọc sai số: " + "; ".join(chat_luong.get("chi_tiet", [])[:5]) + ". Đối chiếu báo cáo gốc.")

    if thieu:
        them("Chưa đủ dữ liệu để kiểm tra một số quy tắc", "INFO", f"{len(thieu)} quy tắc", "Pipeline dữ liệu",
             "Không đánh giá được: " + "; ".join(thieu) + ".")
    return alerts


def canh_bao_cho(ma_dn: str, ky: int | str, thresholds: Optional[Dict[str, float]] = None) -> Dict[str, Any]:
    """Dựng đầu vào từ ratios.csv và co_can_doi.csv của một (doanh nghiệp, kỳ), rồi chạy các quy tắc."""
    from modules.common import du_lieu as dl

    cs = dl.lay_chi_so(ma_dn, ky)
    val = lambda ten: cs[ten]["gia_tri"] if ten in cs else None  # noqa: E731
    pct = lambda ten: None if val(ten) is None else val(ten) * 100  # noqa: E731
    ratios = {k: v for k, v in {"cfo": val("cfo"), "current_ratio": val("current_ratio"), "d_e": val("d_e"),
                                "interest_coverage": val("interest_coverage"), "ocf_tren_lnst": val("ocf_tren_lnst")}.items()
              if v is not None}
    growth = {k: v for k, v in {"revenue_growth": pct("tang_truong_doanh_thu"),
                                "receivables_growth": pct("tang_truong_phai_thu_khach_hang"),
                                "inventory_growth": pct("tang_truong_hang_ton_kho")}.items() if v is not None}
    cd = dl.doc_can_doi()
    lech = cd[(cd["ma_dn"] == str(ma_dn).upper()) & (cd["ky"] == str(ky)) & (cd["ket_qua"] == "lech")]
    chat_luong = {"so_vi_pham": int(len(lech)), "chi_tiet": [f"{r.quy_tac}: {r.chi_tieu}" for r in lech.itertuples()]}
    return {"ma_dn": str(ma_dn).upper(), "ky": int(ky), "canh_bao": check_financial_alerts(ratios, growth, thresholds, chat_luong),
            "dau_vao": {"ratios": ratios, "growth": growth, "chat_luong": chat_luong}}
