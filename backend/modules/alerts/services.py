"""
Cảnh báo sớm rủi ro tài chính theo quy tắc, tính từ số liệu thật của pipeline.

  AlertRule (ABC) ── ThresholdRule ── CashflowNegativeRule, GrowthGapRule, MinimumRule, MaximumRule...
                  └─ DataQualityRule
Ngưỡng là ngưỡng THAM KHẢO cho doanh nghiệp sản xuất/phân phối, không phải chuẩn bắt buộc: hiệu chỉnh theo ngành bằng
tham số `thresholds`. Quy tắc không đủ dữ liệu được ghi nhận riêng (INFO) thay vì coi giá trị thiếu là 0.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from core.base import BaseService
from core.database.repository import DataRepository
from core.formatting import VnFormatter

NGUONG_MAC_DINH: dict[str, float] = {
    "max_receivables_growth_diff": 15.0,   # điểm %: phải thu tăng nhanh hơn doanh thu quá mức này
    "max_inventory_growth_diff": 20.0,     # điểm %: tồn kho tăng nhanh hơn doanh thu quá mức này
    "min_cfo": 0.0,                        # đồng: dòng tiền kinh doanh không được âm
    "min_current_ratio": 1.0,              # lần
    "max_d_e": 2.0,                        # lần: tổng nợ / vốn chủ sở hữu
    "min_interest_coverage": 3.0,          # lần: EBIT / chi phí lãi vay (dưới 1,5 là mức nghiêm trọng)
    "min_ocf_tren_lnst": 0.7,              # lần: dòng tiền kinh doanh / lợi nhuận sau thuế
}


@dataclass
class AlertContext:
    ratios: dict[str, float]
    growth: dict[str, float]
    nguong: dict[str, float]
    chat_luong: dict[str, Any] = field(default_factory=dict)


@dataclass
class RuleOutcome:
    """Kết quả một quy tắc: cảnh báo (nếu vi phạm) và/hoặc nhãn dữ liệu còn thiếu."""
    canh_bao: dict | None = None
    thieu: str | None = None


class AlertRule(ABC):
    """Một quy tắc cảnh báo. Lớp con cài đặt evaluate(); engine không cần biết quy tắc cụ thể (đa hình)."""

    @abstractmethod
    def evaluate(self, ctx: AlertContext) -> RuleOutcome:
        ...

    @staticmethod
    def _alert(quy_tac, muc_do, gia_tri, nguon, mo_ta) -> dict:
        return {"quy_tac": quy_tac, "muc_do": muc_do, "gia_tri": gia_tri, "nguon": nguon, "mo_ta": mo_ta}


class ThresholdRule(AlertRule):
    """Quy tắc so một chỉ số với một ngưỡng; lớp con quyết định chiều so sánh và nội dung."""

    def __init__(self, khoa: str, khoa_nguong: str, nhan_thieu: str) -> None:
        self._khoa, self._khoa_nguong, self._nhan_thieu = khoa, khoa_nguong, nhan_thieu

    @abstractmethod
    def vi_pham(self, gia_tri: float, nguong: float) -> bool:
        ...

    @abstractmethod
    def tao_canh_bao(self, gia_tri: float, nguong: float) -> dict:
        ...

    def evaluate(self, ctx: AlertContext) -> RuleOutcome:
        v = ctx.ratios.get(self._khoa)
        if v is None:
            return RuleOutcome(thieu=self._nhan_thieu)
        n = ctx.nguong[self._khoa_nguong]
        return RuleOutcome(canh_bao=self.tao_canh_bao(v, n) if self.vi_pham(v, n) else None)


class MinimumRule(ThresholdRule):
    """Vi phạm khi giá trị thấp hơn ngưỡng tối thiểu."""

    def vi_pham(self, gia_tri: float, nguong: float) -> bool:
        return gia_tri < nguong


class MaximumRule(ThresholdRule):
    """Vi phạm khi giá trị cao hơn ngưỡng tối đa."""

    def vi_pham(self, gia_tri: float, nguong: float) -> bool:
        return gia_tri > nguong


class CashflowNegativeRule(MinimumRule):
    def __init__(self) -> None:
        super().__init__("cfo", "min_cfo", "Dòng tiền kinh doanh (thiếu CF20)")

    def tao_canh_bao(self, v, n) -> dict:
        return self._alert("Dòng tiền kinh doanh âm (CFO Negative)", "HIGH", VnFormatter.ty_dong(v),
                           "Báo cáo lưu chuyển tiền tệ", "Dòng tiền thuần từ hoạt động kinh doanh âm báo hiệu rủi ro thanh khoản.")


class CurrentRatioRule(MinimumRule):
    def __init__(self) -> None:
        super().__init__("current_ratio", "min_current_ratio", "Thanh khoản hiện hành")

    def tao_canh_bao(self, v, n) -> dict:
        return self._alert("Thanh khoản hiện hành thấp", "MEDIUM", f"{v:.2f} lần", "Bảng cân đối kế toán",
                           f"Tài sản ngắn hạn chỉ bằng {v:.2f} lần nợ ngắn hạn (ngưỡng tham khảo {n:.1f}).")


class LeverageRule(MaximumRule):
    def __init__(self) -> None:
        super().__init__("d_e", "max_d_e", "Đòn bẩy nợ/vốn chủ")

    def tao_canh_bao(self, v, n) -> dict:
        return self._alert("Đòn bẩy tài chính cao", "MEDIUM", f"{v:.2f} lần", "Bảng cân đối kế toán",
                           f"Tổng nợ phải trả bằng {v:.2f} lần vốn chủ sở hữu (ngưỡng tham khảo {n:.1f}).")


class InterestCoverageRule(MinimumRule):
    def __init__(self) -> None:
        super().__init__("interest_coverage", "min_interest_coverage",
                         "Khả năng trả lãi vay (thiếu chi phí lãi vay hoặc bằng 0)")

    def tao_canh_bao(self, v, n) -> dict:
        return self._alert("Khả năng trả lãi vay thấp", "HIGH" if v < 1.5 else "MEDIUM", f"{v:.2f} lần", "Báo cáo KQKD",
                           f"EBIT chỉ gấp {v:.2f} lần chi phí lãi vay (EBIT chưa loại thu nhập tài chính).")


class EarningsQualityRule(MinimumRule):
    def __init__(self) -> None:
        super().__init__("ocf_tren_lnst", "min_ocf_tren_lnst", "Chất lượng lợi nhuận (CFO/LNST)")

    def tao_canh_bao(self, v, n) -> dict:
        return self._alert("Chất lượng lợi nhuận thấp", "MEDIUM", f"{v:.2f} lần", "Lưu chuyển tiền tệ và KQKD",
                           "Dòng tiền kinh doanh thấp hơn nhiều so với lợi nhuận sau thuế.")


class GrowthGapRule(AlertRule):
    """Khoản mục tăng nhanh hơn doanh thu quá ngưỡng (phải thu, tồn kho)."""

    def __init__(self, khoa: str, ten: str, khoa_nguong: str, nguon: str, muc_do: str) -> None:
        self._khoa, self._ten, self._khoa_nguong, self._nguon, self._muc = khoa, ten, khoa_nguong, nguon, muc_do

    def evaluate(self, ctx: AlertContext) -> RuleOutcome:
        g, rev = ctx.growth.get(self._khoa), ctx.growth.get("revenue_growth")
        if g is None or rev is None:
            return RuleOutcome(thieu=f"{self._ten} so với doanh thu (thiếu số liệu tăng trưởng)")
        if g - rev > ctx.nguong[self._khoa_nguong]:
            return RuleOutcome(canh_bao=self._alert(
                f"{self._ten} tăng nhanh hơn doanh thu", self._muc, f"+{g - rev:.1f} điểm % so với tăng trưởng doanh thu",
                self._nguon, f"{self._ten} tăng {g:.1f}% trong khi doanh thu thuần tăng {rev:.1f}%."))
        return RuleOutcome()


class DataQualityRule(AlertRule):
    """Số liệu của kỳ vi phạm đẳng thức kế toán -> mọi kết luận khác kém tin cậy."""

    def evaluate(self, ctx: AlertContext) -> RuleOutcome:
        cl = ctx.chat_luong
        if cl and cl.get("so_vi_pham", 0) > 0:
            return RuleOutcome(canh_bao=self._alert(
                "Dữ liệu kỳ này vi phạm cân đối kế toán", "HIGH", f"{cl['so_vi_pham']} quy tắc lệch",
                "Kiểm tra cân đối (co_can_doi.csv)",
                "Có thể do OCR đọc sai số: " + "; ".join(cl.get("chi_tiet", [])[:5]) + ". Đối chiếu báo cáo gốc."))
        return RuleOutcome()


class AlertEngine:
    """Chạy danh sách quy tắc; quy tắc thiếu dữ liệu gộp thành một cảnh báo INFO."""

    def __init__(self, cac_quy_tac: list[AlertRule] | None = None) -> None:
        self._quy_tac = cac_quy_tac or [
            CashflowNegativeRule(),
            GrowthGapRule("receivables_growth", "Khoản phải thu khách hàng", "max_receivables_growth_diff",
                          "Bảng cân đối kế toán và Báo cáo KQKD", "HIGH"),
            GrowthGapRule("inventory_growth", "Hàng tồn kho", "max_inventory_growth_diff", "Bảng cân đối kế toán", "MEDIUM"),
            CurrentRatioRule(), LeverageRule(), InterestCoverageRule(), EarningsQualityRule(), DataQualityRule()]

    def chay(self, ratios: dict, growth: dict, thresholds: dict | None = None, chat_luong: dict | None = None) -> list[dict]:
        ctx = AlertContext(ratios, growth, {**NGUONG_MAC_DINH, **(thresholds or {})}, chat_luong or {})
        ket_qua, thieu = [], []
        for q in self._quy_tac:
            o = q.evaluate(ctx)
            if o.canh_bao:
                ket_qua.append(o.canh_bao)
            if o.thieu:
                thieu.append(o.thieu)
        if thieu:
            ket_qua.append(AlertRule._alert("Chưa đủ dữ liệu để kiểm tra một số quy tắc", "INFO", f"{len(thieu)} quy tắc",
                                            "Pipeline dữ liệu", "Không đánh giá được: " + "; ".join(thieu) + "."))
        return ket_qua


class AlertService(BaseService):
    """Dựng đầu vào từ ratios.csv và co_can_doi.csv của một (doanh nghiệp, kỳ) rồi chạy AlertEngine."""

    def __init__(self, kho: DataRepository, engine: AlertEngine | None = None) -> None:
        super().__init__()
        self._kho, self._engine = kho, engine or AlertEngine()

    def canh_bao_cho(self, ma_dn: str, ky: int | str, thresholds: dict | None = None) -> dict:
        cs = self._kho.chi_so_ky(ma_dn, ky)
        val = lambda t: cs[t]["gia_tri"] if t in cs else None  # noqa: E731
        pct = lambda t: None if val(t) is None else val(t) * 100  # noqa: E731
        ratios = {k: v for k, v in {"cfo": val("cfo"), "current_ratio": val("current_ratio"), "d_e": val("d_e"),
                                    "interest_coverage": val("interest_coverage"),
                                    "ocf_tren_lnst": val("ocf_tren_lnst")}.items() if v is not None}
        growth = {k: v for k, v in {"revenue_growth": pct("tang_truong_doanh_thu"),
                                    "receivables_growth": pct("tang_truong_phai_thu_khach_hang"),
                                    "inventory_growth": pct("tang_truong_hang_ton_kho")}.items() if v is not None}
        cd = self._kho.can_doi()
        lech = cd[(cd["ma_dn"] == str(ma_dn).upper()) & (cd["ky"] == str(ky)) & (cd["ket_qua"] == "lech")]
        chat_luong = {"so_vi_pham": int(len(lech)), "chi_tiet": [f"{r.quy_tac}: {r.chi_tieu}" for r in lech.itertuples()]}
        return {"ma_dn": str(ma_dn).upper(), "ky": int(ky), "canh_bao": self._engine.chay(ratios, growth, thresholds, chat_luong),
                "dau_vao": {"ratios": ratios, "growth": growth, "chat_luong": chat_luong}}
