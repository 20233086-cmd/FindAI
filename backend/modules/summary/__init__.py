"""
Tóm tắt điều hành (Executive Summary) chuẩn phân tích tài chính có cổng kiểm tra số THẬT.
"""
from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional

from modules.common import du_lieu as dl
from modules.common import kiem_so


class _GhiNhan:
    """Gom các giá trị nguồn đã dùng để viết văn bản, kèm nhãn để audit log chỉ rõ con số khớp với chỉ tiêu nào."""

    def __init__(self) -> None:
        self.cac_muc: List[tuple[str, float]] = []

    def them(self, nhan: str, v: float) -> float:
        self.cac_muc.append((nhan, float(v)))
        return v

    def tien(self, nhan: str, v: float) -> str:
        self.them(nhan, v)
        return f"{dl.dinh_dang_so(v / 1e9, 2)} tỷ đồng"

    def ti_le(self, nhan: str, v: float) -> str:
        self.them(nhan, v)
        return f"{dl.dinh_dang_so(abs(v) * 100, 2)}%"

    def lan(self, nhan: str, v: float) -> str:
        self.them(nhan, v)
        return f"{dl.dinh_dang_so(abs(v), 2)} lần"

    def nhan_cho_so(self, token_info: kiem_so.SoTrongVanBan, nam: List[int]) -> Optional[str]:
        for nhan, v in self.cac_muc:
            if kiem_so.khop(token_info, kiem_so.tap_cho_phep([v])):
                return nhan
        return "Năm báo cáo" if kiem_so.khop(token_info, [float(n) for n in nam]) else None


def _huong(v: float) -> str:
    return "tăng" if v >= 0 else "giảm"


def _dung_van_ban(ma_dn: str, ky: int, cs: dict, cs_truoc: dict, it, ghi: _GhiNhan, alerts, scenario_result,
                  retrieved_notes) -> str:
    ten = dl.ten_doanh_nghiep(ma_dn)
    gt = lambda t: cs[t]["gia_tri"] if t in cs else None  # noqa: E731
    gtt = lambda t: cs_truoc[t]["gia_tri"] if t in cs_truoc else None  # noqa: E731
    ap = []   # các đoạn văn

    # --- 1. Kết quả kinh doanh ---
    doan, cau = ["#### Kết quả kinh doanh"], []
    dt = dl.lay_gia_tri(it, "IS", "10")
    lng = dl.lay_gia_tri(it, "IS", "20")
    lnst_hn = dl.lay_gia_tri(it, "IS", "60")   # LNST Hợp nhất
    lnst_me = dl.lay_gia_tri(it, "IS", "61")   # LNST Cổ đông công ty mẹ

    if dt is not None:
        c = f"Năm {ky}, {ten} ghi nhận doanh thu thuần đạt {ghi.tien('Doanh thu thuần', dt)}"
        g = gt("tang_truong_doanh_thu")
        if g is not None:
            c += f", {_huong(g)} {ghi.ti_le('Tăng trưởng doanh thu', g)} so với năm {ky - 1}"
        cau.append(c + ".")

    if gt("gross_margin") is not None:
        c_lng = f" Lợi nhuận gộp đạt {ghi.tien('Lợi nhuận gộp', lng)}" if lng is not None else ""
        cau.append(f"Biên lợi nhuận gộp đạt {ghi.ti_le('Biên lợi nhuận gộp', gt('gross_margin'))}.{c_lng}")

    if lnst_hn is not None:
        c = f"Lợi nhuận sau thuế hợp nhất đạt {ghi.tien('Lợi nhuận sau thuế hợp nhất', lnst_hn)}"
        if lnst_me is not None:
            c += f", trong đó lợi nhuận phân bổ cho cổ đông công ty mẹ đạt {ghi.tien('LNST công ty mẹ', lnst_me)}"
        if gt("ros") is not None:
            c += f", tương ứng biên lợi nhuận ròng {ghi.ti_le('Biên lợi nhuận ròng', gt('ros'))}"
        cau.append(c + ".")
    ap.append("\n".join(doan + [" ".join(cau) or "Chưa đủ dữ liệu để đánh giá kết quả kinh doanh."]))

    # --- 2. Hiệu quả sinh lời & Điểm mạnh ---
    cau = []
    if gt("roe") is not None:
        c = f"Tỷ suất sinh lời trên vốn chủ sở hữu bình quân (ROE) đạt {ghi.ti_le('ROE', gt('roe'))}"
        if gtt("roe") is not None:
            c += f", {_huong(gt('roe') - gtt('roe'))} so với {ghi.ti_le('ROE năm trước', gtt('roe'))} của năm {ky - 1}"
        cau.append(c + ".")
    if gt("roa") is not None:
        cau.append(f"Tỷ suất sinh lời trên tổng tài sản bình quân (ROA) đạt {ghi.ti_le('ROA', gt('roa'))}.")
    
    # Đánh giá sức mạnh sinh lời (Đăng ký số 15 vào cổng audit)
    if gt("roe") is not None and gt("roe") > 0.15:
        nguong_roe = ghi.them("Ngưỡng ROE đánh giá", 15.0)
        cau.append(f"Doanh nghiệp duy trì khả năng sinh lời trên vốn chủ sở hữu tốt (ROE > {int(nguong_roe)}%).")

    ap.append("\n".join(["#### Hiệu quả sinh lời", " ".join(cau) or "Chưa đủ dữ liệu bình quân hai kỳ để tính ROE và ROA."]))

    # --- 3. Cấu trúc tài chính và thanh khoản ---
    cau = []
    ts, no, vcsh = (dl.lay_gia_tri(it, "BS", m) for m in ("270", "300", "400"))
    if ts is not None:
        c = f"Tại ngày 31/12/{ky}, tổng tài sản đạt {ghi.tien('Tổng tài sản', ts)}"
        if no is not None:
            c += f", trong đó nợ phải trả là {ghi.tien('Nợ phải trả', no)}"
        if vcsh is not None:
            c += f" và vốn chủ sở hữu là {ghi.tien('Vốn chủ sở hữu', vcsh)}"
        cau.append(c + ".")
    
    # Đã sửa lỗi trùng chữ "lần lần"
    if gt("d_e") is not None:
        cau.append(f"Hệ số nợ trên vốn chủ sở hữu là {ghi.lan('Nợ/Vốn chủ', gt('d_e'))}.")
    if gt("current_ratio") is not None:
        cau.append(f"Khả năng thanh toán hiện hành là {ghi.lan('Thanh toán hiện hành', gt('current_ratio'))}.")
    
    vay_n, vay_d = dl.lay_gia_tri(it, "BS", "320"), dl.lay_gia_tri(it, "BS", "338")
    if vay_n is not None:
        c = f"Nợ vay ngắn hạn ghi nhận {ghi.tien('Vay ngắn hạn', vay_n)}"
        if vay_d is not None:
            c += f", vay dài hạn {ghi.tien('Vay dài hạn', vay_d)}"
        cau.append(c + ".")
    
    nd = gt("net_debt_ebitda_gom_dau_tu_ngan_han")
    if nd is not None and nd < 0:
        cau.append("Sau khi trừ tiền và các khoản đầu tư tài chính ngắn hạn, doanh nghiệp duy trì vị thế tiền ròng an toàn.")
    
    ap.append("\n".join(["#### Cấu trúc tài chính và thanh khoản", " ".join(cau) or "Chưa đủ dữ liệu bảng cân đối để đánh giá."]))

    # --- 4. Dòng tiền ---
    cau = []
    cfo = gt("cfo") or dl.lay_gia_tri(it, "CF", "20")
    cfi = dl.lay_gia_tri(it, "CF", "30")
    cff = dl.lay_gia_tri(it, "CF", "40")

    if cfo is not None:
        cau.append(f"Dòng tiền thuần từ hoạt động kinh doanh (CFO) đạt {ghi.tien('CFO', cfo)}.")
    if cfi is not None:
        cau.append(f"Dòng tiền thuần từ hoạt động đầu tư (CFI) đạt {ghi.tien('CFI', cfi)}.")
    if cff is not None:
        cau.append(f"Dòng tiền thuần từ hoạt động tài chính (CFF) đạt {ghi.tien('CFF', cff)}.")

    ap.append("\n".join(["#### Dòng tiền", " ".join(cau) or "Chưa đủ dữ liệu báo cáo lưu chuyển tiền tệ."]))

    # --- 5. Thuyết minh liên quan ---
    if retrieved_notes:
        cau = []
        for n in retrieved_notes[:3]:
            a, b = n.get("trang_bat_dau", n.get("trang")), n.get("trang_ket_thuc", n.get("trang"))
            for t in (a, b):
                if t is not None:
                    ghi.them("Số trang thuyết minh", float(t))
            trang = f"trang {a}" if a == b or b is None else f"trang {a}-{b}"
            cau.append(f"Thuyết minh mục {n.get('muc', '')} ({trang}) cung cấp thêm chi tiết.")
        ap.append("\n".join(["#### Thuyết minh liên quan", " ".join(cau)]))

    # --- 6. Rủi ro, điểm yếu và lưu ý dữ liệu ---
    cau = []
    if scenario_result:
        cau.append("Theo mô phỏng độ nhạy ba biến, lợi nhuận trước thuế dự báo là "
                   f"{dl.dinh_dang_so(ghi.them('LNTT dự báo', scenario_result['new_lntt']), 1)} tỷ đồng, chênh lệch "
                   f"{'+' if scenario_result['delta_lntt'] >= 0 else '-'}"
                   f"{dl.dinh_dang_so(abs(ghi.them('Chênh lệch LNTT', scenario_result['delta_lntt'])), 1)} tỷ đồng so với cơ sở.")
    
    muc_cao = [a for a in (alerts or []) if a.get("muc_do") in ("HIGH", "MEDIUM")]
    if muc_cao:
        cau.append("Hệ thống ghi nhận các cảnh báo cần lưu ý: " + "; ".join(a["quy_tac"] for a in muc_cao) + ".")
    elif alerts is not None:
        cau.append("Các quy tắc chẩn đoán tài chính chưa ghi nhận bất thường lớn ở kỳ này.")
    
    so_uoc = sum(1 for v in cs.values() if v["trang_thai"] == "uoc_tinh")
    if so_uoc:
        ghi.them("Số chỉ số ước tính", float(so_uoc))
        cau.append(f"Lưu ý: {so_uoc} chỉ số dùng giả định hoặc đầu vào độ tin cậy thấp nên chỉ mang tính ước tính.")
    
    ap.append("\n".join(["#### Rủi ro và lưu ý dữ liệu", " ".join(cau) or "Không có lưu ý bổ sung."]))
    return "\n\n".join(ap)


def summarize(
    ma_dn: str,
    ky: int,
    ratios: Optional[Dict[str, Any]] = None,
    alerts: Optional[List[Dict[str, Any]]] = None,
    scenario_result: Optional[Dict[str, Any]] = None,
    retrieved_notes: Optional[List[Dict[str, Any]]] = None,
    viet_lai: Optional[Callable[[str], str]] = None,
) -> Dict[str, Any]:
    """Tạo tóm tắt điều hành và kiểm tra từng con số."""
    ma_dn, ky = str(ma_dn).upper(), int(ky)
    it = dl.doc_items(ma_dn, ky)
    cs = ratios if ratios is not None else dl.lay_chi_so(ma_dn, ky)
    cs_truoc = dl.lay_chi_so(ma_dn, ky - 1)
    ghi = _GhiNhan()
    van_mau = _dung_van_ban(ma_dn, ky, cs, cs_truoc, it, ghi, alerts, scenario_result, retrieved_notes)
    nam = [ky, ky - 1]
    gia_tri_nguon = [v for _, v in ghi.cac_muc]

    van_ban, nguon, viet_lai_tt = van_mau, "mau", "khong_dung"
    if viet_lai is not None:
        try:
            ung_vien = viet_lai(van_mau)
            if not ung_vien:
                viet_lai_tt = "loi: LLM trả về rỗng"
            elif all(x["trang_thai"] == "MATCHED" for x in kiem_so.kiem_tra_van_ban(ung_vien, gia_tri_nguon, nam)):
                van_ban, nguon, viet_lai_tt = ung_vien, "llm", "ap_dung"
            else:
                viet_lai_tt = "bi_loai: bản viết lại chứa số không có trong dữ liệu nguồn"
        except Exception as loi:  # noqa: BLE001
            viet_lai_tt = f"loi: {loi}"

    audit_log = []
    for s in kiem_so.trich_so(van_ban):
        nhan = ghi.nhan_cho_so(s, nam)
        audit_log.append({"metric": nhan or "Không có trong dữ liệu nguồn", "val_text": s.token,
                          "status": "MATCHED" if nhan else "UNMATCHED"})
    so_tu = len(van_ban.split())
    return {"ma_dn": ma_dn, "ky": ky, "summary_text": van_ban, "word_count": so_tu,
            "trong_khoang_350_450": 350 <= so_tu <= 450,
            "audit_passed": bool(audit_log) and all(a["status"] == "MATCHED" for a in audit_log),
            "audit_log": audit_log, "nguon_van_ban": nguon, "viet_lai": viet_lai_tt}
