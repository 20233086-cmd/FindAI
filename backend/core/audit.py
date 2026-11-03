"""
Cổng kiểm tra con số (Number Check Audit) dùng chung cho chatbot và tóm tắt điều hành.

Ý tưởng: mọi con số xuất hiện trong văn bản do hệ thống (hoặc LLM) viết ra phải truy được về một con số có trong
dữ liệu nguồn. Con số được so khớp có tính đến cách trình bày (đồng/tỷ đồng/triệu/phần trăm) và độ làm tròn chính
số đó thể hiện: '62.848,79' (2 chữ số thập phân, tỷ đồng) khớp 62.848.794.351.367 đồng, nhưng '62.850' thì không.
"""
from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass
class SoTrongVanBan:
    token: str
    gia_tri: float
    so_le: int          # số chữ số thập phân mà token thể hiện (quyết định độ làm tròn cho phép)
    vi_tri: int


class NumberAuditor:
    """Trích và đối chiếu số trong văn bản với dữ liệu nguồn."""

    # Số kiểu VN (1.234.567,89) hoặc kiểu Anh (1,234,567.89) hoặc số trần.
    MAU_SO = re.compile(r"\d{1,3}(?:[.,]\d{3})+(?:[.,]\d+)?|\d+(?:[.,]\d+)?")
    MAU_NGAY = re.compile(r"\b\d{1,2}/\d{1,2}/\d{4}\b")
    SO_NGUYEN_NHO_BO_QUA = 12   # 'top 3', 'mục 5', số thứ tự... không phải số liệu tài chính

    @staticmethod
    def doc_so(token: str) -> tuple[float, int]:
        """Đọc một chuỗi số, tự nhận kiểu VN/Anh. Trả về (giá trị, số chữ số thập phân)."""
        t = token.strip()
        co_cham, co_phay = "." in t, "," in t
        if co_cham and co_phay:
            phan_nguyen_dau = max(t.rfind("."), t.rfind(","))
            thap_phan = t[phan_nguyen_dau + 1:]
            so = re.sub(r"[.,]", "", t[:phan_nguyen_dau]) + "." + thap_phan
            return float(so), len(thap_phan)
        if co_cham or co_phay:
            dau = "." if co_cham else ","
            phan = t.split(dau)
            if len(phan) > 2 or (len(phan[-1]) == 3 and 1 <= len(phan[0]) <= 3 and phan[0] != "0"):
                return float("".join(phan)), 0          # dấu phân cách hàng nghìn
            return float(f"{phan[0]}.{phan[1]}"), len(phan[1])
        return float(t), 0

    @classmethod
    def trich_so(cls, van_ban: str) -> list[SoTrongVanBan]:
        """Mọi con số trong văn bản (đã bỏ ngày dd/mm/yyyy và số nhỏ dạng đếm)."""
        sach = cls.MAU_NGAY.sub(lambda m: " " * len(m.group(0)), van_ban or "")
        ra = []
        for m in cls.MAU_SO.finditer(sach):
            gt, so_le = cls.doc_so(m.group(0))
            if so_le == 0 and gt <= cls.SO_NGUYEN_NHO_BO_QUA:
                continue
            ra.append(SoTrongVanBan(m.group(0), gt, so_le, m.start()))
        return ra

    @staticmethod
    def bien_the(gia_tri: float) -> list[tuple[float, str]]:
        """Các cách một giá trị nguồn có thể được viết ra: nguyên văn, tỷ đồng, triệu đồng, phần trăm (nhân 100)."""
        v = abs(gia_tri)
        return [(v, "nguyên văn"), (v / 1e9, "tỷ đồng"), (v / 1e6, "triệu đồng"), (v * 100, "phần trăm")]

    @classmethod
    def tap_cho_phep(cls, gia_tri_nguon: list[float], nam: list[int] | None = None) -> list[float]:
        ra = [float(n) for n in (nam or [])]
        for v in gia_tri_nguon:
            ra += [b for b, _ in cls.bien_the(v)]
        return ra

    @staticmethod
    def khop(so: SoTrongVanBan, cho_phep: list[float]) -> bool:
        dung_sai = 0.5 * 10 ** (-so.so_le) + 1e-9
        gt = abs(so.gia_tri)
        return any(abs(gt - c) <= dung_sai for c in cho_phep)

    @classmethod
    def kiem_tra_van_ban(cls, van_ban: str, gia_tri_nguon: list[float], nam: list[int] | None = None) -> list[dict]:
        """Nhật ký kiểm tra: mỗi con số một dòng {so, trang_thai: MATCHED|UNMATCHED}."""
        cho_phep = cls.tap_cho_phep(gia_tri_nguon, nam)
        return [{"so": s.token, "trang_thai": "MATCHED" if cls.khop(s, cho_phep) else "UNMATCHED"}
                for s in cls.trich_so(van_ban)]

    @classmethod
    def so_trong_ngu_canh(cls, ngu_canh: str) -> list[float]:
        """Tập giá trị xuất hiện trong khối ngữ cảnh đưa cho LLM (dùng làm 'dữ liệu nguồn')."""
        return [s.gia_tri for s in cls.trich_so(ngu_canh)]
