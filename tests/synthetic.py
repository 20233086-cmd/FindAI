"""Dữ liệu tổng hợp (không phải số thật) để kiểm thử toàn bộ API mà không cần PDF/OCR."""
from __future__ import annotations

import csv
from pathlib import Path

# (bao_cao, ma_so, tên) - giá trị sinh theo hàm của doanh nghiệp/năm
TEN = {
    ("BS", "100"): "Tài sản ngắn hạn", ("BS", "110"): "Tiền và các khoản tương đương tiền",
    ("BS", "130"): "Các khoản phải thu ngắn hạn", ("BS", "140"): "Hàng tồn kho", ("BS", "150"): "Tài sản ngắn hạn khác",
    ("BS", "200"): "Tài sản dài hạn", ("BS", "221"): "Tài sản cố định hữu hình", ("BS", "270"): "Tổng cộng tài sản",
    ("BS", "300"): "Nợ phải trả", ("BS", "310"): "Nợ ngắn hạn", ("BS", "320"): "Vay và nợ thuê tài chính ngắn hạn",
    ("BS", "330"): "Nợ dài hạn", ("BS", "400"): "Vốn chủ sở hữu", ("BS", "421"): "Lợi nhuận sau thuế chưa phân phối", ("BS", "440"): "Tổng cộng nguồn vốn",
    ("IS", "01"): "Doanh thu bán hàng", ("IS", "10"): "Doanh thu thuần", ("IS", "11"): "Giá vốn hàng bán",
    ("IS", "20"): "Lợi nhuận gộp", ("IS", "22"): "Chi phí tài chính", ("IS", "23"): "Trong đó: chi phí lãi vay",
    ("IS", "25"): "Chi phí bán hàng", ("IS", "26"): "Chi phí quản lý doanh nghiệp",
    ("IS", "30"): "Lợi nhuận thuần từ hoạt động kinh doanh", ("IS", "50"): "Tổng lợi nhuận kế toán trước thuế",
    ("IS", "51"): "Chi phí thuế TNDN hiện hành", ("IS", "60"): "Lợi nhuận sau thuế",
    ("CF", "20"): "Lưu chuyển tiền thuần từ hoạt động kinh doanh", ("CF", "02"): "Khấu hao tài sản cố định",
}


def tao_bang(ma_dn: str, ky: int, he_so: float) -> dict[tuple[str, str], float]:
    n = ky - 2022
    dt = 1000e9 * he_so * (1 + 0.1 * n)
    gv = dt * 0.7
    cp_ban, cp_ql, cp_lai = dt * 0.05, dt * 0.05, dt * 0.01
    ln_thuan = dt - gv - cp_ban - cp_ql - cp_lai
    lntt = ln_thuan
    thue = lntt * 0.2
    lnst = lntt - thue
    tien, thu, ton, tsnh_k = 100e9 * he_so, 150e9 * he_so, 120e9 * he_so, 30e9 * he_so
    tsnh = tien + thu + ton + tsnh_k
    tsdh = 400e9 * he_so * (1 + 0.05 * n)
    ts = tsnh + tsdh
    vay_nh, no_nh_khac = 80e9 * he_so, 170e9 * he_so
    no_nh, no_dh = vay_nh + no_nh_khac, 100e9 * he_so
    no = no_nh + no_dh
    vcsh = ts - no
    return {
        ("BS", "110"): tien, ("BS", "130"): thu, ("BS", "140"): ton, ("BS", "150"): tsnh_k, ("BS", "100"): tsnh,
        ("BS", "221"): tsdh, ("BS", "200"): tsdh, ("BS", "270"): ts,
        ("BS", "320"): vay_nh, ("BS", "310"): no_nh, ("BS", "330"): no_dh, ("BS", "300"): no, ("BS", "400"): vcsh, ("BS", "421"): vcsh * 0.4,
        ("BS", "440"): ts,
        ("IS", "01"): dt, ("IS", "10"): dt, ("IS", "11"): gv, ("IS", "20"): dt - gv, ("IS", "22"): cp_lai,
        ("IS", "23"): cp_lai, ("IS", "25"): cp_ban, ("IS", "26"): cp_ql, ("IS", "30"): ln_thuan, ("IS", "50"): lntt,
        ("IS", "51"): thue, ("IS", "60"): lnst,
        ("CF", "20"): lnst * 1.2, ("CF", "02"): 30e9 * he_so,
    }


def ghi_items(duong: Path, cac_dn=(("AAA", 1.0), ("BBB", 0.6)), cac_ky=(2023, 2024, 2025)) -> Path:
    cot = ["ma_dn", "ky", "pham_vi", "bao_cao", "ma_so", "ten_chi_tieu", "gia_tri_goc", "gia_tri_chuan", "don_vi",
           "tep", "trang", "do_tin_cay", "co_loi", "ly_do_sua"]
    with open(duong, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cot)
        w.writeheader()
        for dn, hs in cac_dn:
            for ky in cac_ky:
                for (bc, ms), v in tao_bang(dn, ky, hs).items():
                    w.writerow({"ma_dn": dn, "ky": ky, "pham_vi": "hop_nhat", "bao_cao": bc, "ma_so": ms,
                                "ten_chi_tieu": TEN[(bc, ms)], "gia_tri_goc": round(v), "gia_tri_chuan": round(v),
                                "don_vi": "dong", "tep": f"{dn}_{ky}.pdf", "trang": 5, "do_tin_cay": 1.0,
                                "co_loi": False, "ly_do_sua": ""})
    return duong
