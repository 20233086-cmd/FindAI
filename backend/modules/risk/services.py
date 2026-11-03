"""
Chấm điểm rủi ro tài chính bằng mô hình định lượng.

  RiskModel (ABC) ── AltmanZModel   : Z''-Score (Altman 1995, phiên bản thị trường mới nổi/phi sản xuất, giá trị sổ sách)
                  └─ BeneishMModel  : M-Score 8 biến (Beneish 1999)
Mô hình không tự đoán: thiếu chỉ tiêu nào thì liệt kê vào 'thieu' và không trả điểm. Ngưỡng là ngưỡng tham khảo trong
tài liệu gốc, đã hiệu chỉnh cho thị trường Mỹ; kết quả chỉ là tín hiệu sàng lọc, không phải kết luận.
"""
from __future__ import annotations

from abc import abstractmethod
from typing import Any

from core.base import BaseService
from core.database.repository import DataRepository


class PeriodValues:
    """Giá trị (đồng) của hai kỳ liên tiếp, tra theo (báo cáo, mã số); ghi nhận chỉ tiêu bị thiếu."""

    def __init__(self, kho: DataRepository, ma_dn: str, ky: int) -> None:
        self._kho = kho
        self._it = {0: kho.items(ma_dn, ky), 1: kho.items(ma_dn, ky - 1)}
        self.thieu: list[str] = []

    def lay(self, bao_cao: str, ma: str, lui: int = 0, tuy_chon: bool = False, thu_tu: int = 1) -> float | None:
        v = self._kho.lay_gia_tri(self._it[lui], bao_cao, ma, thu_tu, dong=True)
        if v is None and not tuy_chon:
            nhan = f"{bao_cao}{ma}" + (" (kỳ trước)" if lui else "")
            if nhan not in self.thieu:
                self.thieu.append(nhan)
        return v


class RiskModel(BaseService):
    """Một mô hình chấm điểm; evaluate() trả dict theo schema của mô hình đó."""

    ten: str = ""

    def __init__(self, kho: DataRepository) -> None:
        super().__init__()
        self._kho = kho

    @abstractmethod
    def evaluate(self, ma_dn: str, ky: int) -> dict[str, Any]:
        ...

    @staticmethod
    def _chia(a: float | None, b: float | None) -> float | None:
        return None if a is None or b in (None, 0) else a / b


class AltmanZModel(RiskModel):
    ten = "Z''-Score (thị trường mới nổi / phi sản xuất, giá trị sổ sách)"
    HE_SO = {"X1": 6.56, "X2": 3.26, "X3": 6.72, "X4": 1.05}
    HANG_SO = 3.25
    TEN = {"X1": "Vốn lưu động / Tổng tài sản", "X2": "LNST chưa phân phối / Tổng tài sản",
           "X3": "EBIT / Tổng tài sản", "X4": "Vốn chủ sở hữu (sổ sách) / Tổng nợ"}

    def evaluate(self, ma_dn: str, ky: int) -> dict:
        p = PeriodValues(self._kho, ma_dn, ky)
        ts, tsnh, nnh = p.lay("BS", "270"), p.lay("BS", "100"), p.lay("BS", "310")
        ln_chua_pp, vcsh, no = p.lay("BS", "421"), p.lay("BS", "400"), p.lay("BS", "300")
        lntt, lai = p.lay("IS", "50"), p.lay("IS", "23", tuy_chon=True)
        if lai is None:
            lai = p.lay("CF", "06", tuy_chon=True)
        if lai is None:
            p.thieu.append("IS23/CF06 (chi phí lãi vay)")
        ebit = None if lntt is None or lai is None else lntt + lai
        x = {"X1": None if None in (tsnh, nnh) else self._chia(tsnh - nnh, ts), "X2": self._chia(ln_chua_pp, ts),
             "X3": self._chia(ebit, ts), "X4": self._chia(vcsh, no)}
        thanh_phan = [{"ma": k, "ten": self.TEN[k], "gia_tri": v, "he_so": self.HE_SO[k]} for k, v in x.items()]
        z = vung = None
        if None not in x.values():
            z = self.HANG_SO + sum(self.HE_SO[k] * v for k, v in x.items())
            vung = "an_toan" if z > 5.85 else "vung_xam" if z >= 4.15 else "nguy_co_cao"
        return {"mo_hinh": self.ten, "z": z, "vung": vung, "thanh_phan": thanh_phan, "thieu": p.thieu,
                "ghi_chu": "Z'' = 3,25 + 6,56·X1 + 3,26·X2 + 6,72·X3 + 1,05·X4. Vùng: >5,85 an toàn; 4,15–5,85 xám; <4,15 "
                           "nguy cơ cao. EBIT = LNTT + chi phí lãi vay (chưa loại thu nhập tài chính)."}


class BeneishMModel(RiskModel):
    ten = "Beneish M-Score (8 biến)"
    NGUONG = -1.78

    def evaluate(self, ma_dn: str, ky: int) -> dict:
        p = PeriodValues(self._kho, ma_dn, ky)
        g = p.lay
        dt, dt0 = g("IS", "10"), g("IS", "10", 1)
        ln, ln0 = g("IS", "20"), g("IS", "20", 1)
        pt, pt0 = g("BS", "131"), g("BS", "131", 1)
        tsnh, tsnh0 = g("BS", "100"), g("BS", "100", 1)
        tscd, tscd0 = g("BS", "220"), g("BS", "220", 1)
        ts, ts0 = g("BS", "270"), g("BS", "270", 1)
        no, no0 = g("BS", "300"), g("BS", "300", 1)

        def khau_hao(lui):
            a = g("CF", "02", lui)
            b = g("CF", "02", lui, tuy_chon=True, thu_tu=2)
            return None if a is None else a + (b or 0.0)

        kh, kh0 = khau_hao(0), khau_hao(1)
        sga = None if None in (g("IS", "25"), g("IS", "26")) else g("IS", "25") + g("IS", "26")
        sga0 = None if None in (g("IS", "25", 1), g("IS", "26", 1)) else g("IS", "25", 1) + g("IS", "26", 1)
        lnst, cfo = g("IS", "60"), g("CF", "20")
        c = self._chia
        gm, gm0 = c(ln, dt), c(ln0, dt0)
        aq = None if None in (tsnh, tscd, ts) else 1 - (tsnh + tscd) / ts
        aq0 = None if None in (tsnh0, tscd0, ts0) else 1 - (tsnh0 + tscd0) / ts0
        dep = c(kh, None if kh is None or tscd is None else kh + tscd)
        dep0 = c(kh0, None if kh0 is None or tscd0 is None else kh0 + tscd0)
        idx = {
            "DSRI": c(c(pt, dt), c(pt0, dt0)), "GMI": c(gm0, gm), "AQI": c(aq, aq0), "SGI": c(dt, dt0),
            "DEPI": c(dep0, dep), "SGAI": c(c(sga, dt), c(sga0, dt0)),
            "LVGI": c(c(no, ts), c(no0, ts0)), "TATA": None if None in (lnst, cfo) else c(lnst - cfo, ts),
        }
        m = ket_luan = None
        if None not in idx.values():
            m = (-4.84 + 0.920 * idx["DSRI"] + 0.528 * idx["GMI"] + 0.404 * idx["AQI"] + 0.892 * idx["SGI"]
                 + 0.115 * idx["DEPI"] - 0.172 * idx["SGAI"] + 4.679 * idx["TATA"] - 0.327 * idx["LVGI"])
            ket_luan = "co_dau_hieu_thao_tung" if m > self.NGUONG else "it_kha_nang"
        return {"m": m, "nguong": self.NGUONG, "ket_luan": ket_luan,
                "chi_so": [{"ma": k, "gia_tri": v} for k, v in idx.items()], "thieu": p.thieu,
                "ghi_chu": "Cần số liệu hai năm liên tiếp. TATA tính theo cách tiếp cận dòng tiền: (LNST − CFO) / Tổng tài sản; "
                           "AQI dùng TSCĐ (mã 220) làm tài sản cố định ròng; SGA = chi phí bán hàng + quản lý. "
                           "M > −1,78: có dấu hiệu cần soát xét thao túng lợi nhuận."}


class RiskScoringService(BaseService):
    """Chạy mọi mô hình rủi ro đã đăng ký."""

    def __init__(self, kho: DataRepository) -> None:
        super().__init__()
        self._altman, self._beneish = AltmanZModel(kho), BeneishMModel(kho)

    def cham_diem(self, ma_dn: str, ky: int) -> dict:
        ma_dn, ky = ma_dn.upper(), int(ky)
        return {"ma_dn": ma_dn, "ky": ky, "altman": self._altman.evaluate(ma_dn, ky),
                "beneish": self._beneish.evaluate(ma_dn, ky)}
