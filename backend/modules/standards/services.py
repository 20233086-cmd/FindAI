"""
Đưa nhãn chỉ tiêu của các chuẩn mực kế toán về MỘT cấu trúc chuẩn nội bộ.

  AccountingStandard (ABC) ── VasStandard      : dùng từ điển vas_mapping.json (mã số + tên, Fuzzy)
                           └─ AliasStandard ── IfrsStandard, UsGaapStandard : bảng nhãn tiếng Anh -> mã chuẩn (khung)

Trung thực về phạm vi: VAS được hỗ trợ đầy đủ theo từ điển. IFRS / US GAAP mới là bảng ánh xạ nhãn cho các chỉ tiêu
chính (khung để mở rộng) - KHÔNG phải quy đổi số liệu tự động giữa các chuẩn mực; nhãn không khớp được trả về rỗng.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import ClassVar

from core.exceptions import InvalidInputError
from modules.clean.services import LineItemMapper, NameMatcher


class AccountingStandard(ABC):
    ma: ClassVar[str] = ""
    ten: ClassVar[str] = ""
    muc_do_ho_tro: ClassVar[str] = "khung"
    ghi_chu: ClassVar[str] = ""

    def thong_tin(self) -> dict:
        return {"ma": self.ma, "ten": self.ten, "muc_do_ho_tro": self.muc_do_ho_tro, "ghi_chu": self.ghi_chu}

    @abstractmethod
    def chuan_hoa(self, bao_cao: str, nhan: str, ma_so: str | None = None) -> dict:
        """Trả {ma_chuan, ten_chuan, do_tin_cay, cach_khop, ghi_chu}."""

    def _ket_qua(self, nhan: str, ma_chuan: str | None, ten_chuan: str | None, do_tin_cay: float, cach: str,
                 ghi_chu: str = "") -> dict:
        return {"chuan_muc": self.ma, "nhan": nhan, "ma_chuan": ma_chuan, "ten_chuan": ten_chuan,
                "do_tin_cay": round(do_tin_cay, 2), "cach_khop": cach, "ghi_chu": ghi_chu}


class VasStandard(AccountingStandard):
    ma, ten, muc_do_ho_tro = "VAS", "Chuẩn mực kế toán Việt Nam (Thông tư 200/2014/TT-BTC)", "day_du"
    ghi_chu = "Ánh xạ theo mã số + tên chỉ tiêu; cần đối chiếu mã số với từng báo cáo thực tế."

    def __init__(self, mapper: LineItemMapper | None = None) -> None:
        self._mapper = mapper or LineItemMapper.tu_tep()

    @property
    def mapper(self) -> LineItemMapper:
        return self._mapper

    def chuan_hoa(self, bao_cao: str, nhan: str, ma_so: str | None = None) -> dict:
        kq = self._mapper.tra_cuu(bao_cao, ma_so or "", nhan)
        if kq["cach_khop"] == "khong_khop":
            return self._ket_qua(nhan, None, None, 0.0, "khong_khop", kq["ghi_chu"])
        return self._ket_qua(nhan, f"{bao_cao}:{kq['ma_so']}", kq["ten_chuan"], kq["do_tin_cay"], kq["cach_khop"], kq["ghi_chu"])


class AliasStandard(AccountingStandard):
    """Chuẩn mực quốc tế: so khớp nhãn tiếng Anh với bảng bí danh rồi trả về mã chuẩn nội bộ (theo từ điển VAS)."""

    muc_do_ho_tro = "khung"
    NGUONG = 0.82
    ALIASES: ClassVar[dict[str, dict[str, list[str]]]] = {}

    def __init__(self, vas: VasStandard | None = None) -> None:
        self._vas = vas or VasStandard()

    def chuan_hoa(self, bao_cao: str, nhan: str, ma_so: str | None = None) -> dict:
        tot_nhat, diem_tot = None, 0.0
        for ma, cac_ten in self.ALIASES.get(bao_cao, {}).items():
            for t in cac_ten:
                d = NameMatcher.do_tuong_dong_ten(nhan, t)
                if d > diem_tot:
                    tot_nhat, diem_tot = ma, d
        if tot_nhat is None or diem_tot < self.NGUONG:
            return self._ket_qua(nhan, None, None, 0.0, "khong_khop",
                                 f"Nhãn chưa có trong bảng ánh xạ {self.ma} (chỉ gồm các chỉ tiêu chính).")
        muc = self._vas.mapper.mapping.get("chi_tieu", {}).get(f"{bao_cao}:{tot_nhat}", {})
        return self._ket_qua(nhan, f"{bao_cao}:{tot_nhat}", muc.get("ten_chuan"), diem_tot, "ten",
                             f"Khớp nhãn {self.ma} với mã chuẩn nội bộ theo VAS; cần đối chiếu thủ công.")


class IfrsStandard(AliasStandard):
    ma, ten = "IFRS", "Chuẩn mực báo cáo tài chính quốc tế (IFRS)"
    ghi_chu = "Khung: ánh xạ nhãn tiếng Anh của các chỉ tiêu chính; chưa quy đổi số liệu giữa VAS và IFRS."
    ALIASES = {
        "BS": {"110": ["Cash and cash equivalents"], "120": ["Short-term investments", "Other current financial assets"],
               "131": ["Trade receivables", "Trade and other receivables", "Accounts receivable"],
               "140": ["Inventories"], "100": ["Total current assets"], "221": ["Property, plant and equipment"],
               "227": ["Intangible assets"], "200": ["Total non-current assets"], "270": ["Total assets"],
               "311": ["Trade payables", "Trade and other payables", "Accounts payable"],
               "320": ["Short-term borrowings", "Current borrowings"], "338": ["Long-term borrowings", "Non-current borrowings"],
               "310": ["Total current liabilities"], "300": ["Total liabilities"], "400": ["Total equity"],
               "440": ["Total equity and liabilities"]},
        "IS": {"10": ["Revenue", "Net revenue", "Net sales"], "11": ["Cost of sales", "Cost of goods sold"],
               "20": ["Gross profit"], "25": ["Selling expenses", "Distribution costs"],
               "26": ["General and administrative expenses", "Administrative expenses"],
               "23": ["Finance costs", "Interest expense"], "50": ["Profit before tax", "Profit before income tax"],
               "51": ["Income tax expense", "Current income tax expense"], "60": ["Profit for the year", "Net profit"],
               "70": ["Basic earnings per share"]},
        "CF": {"20": ["Net cash from operating activities", "Cash flows from operating activities"],
               "30": ["Net cash used in investing activities", "Cash flows from investing activities"],
               "40": ["Net cash from financing activities", "Cash flows from financing activities"],
               "02": ["Depreciation and amortisation", "Depreciation and amortization"],
               "70": ["Cash and cash equivalents at end of year", "Cash at end of period"]},
    }


class UsGaapStandard(AliasStandard):
    ma, ten = "US_GAAP", "Chuẩn mực kế toán Hoa Kỳ (US GAAP)"
    ghi_chu = "Khung: ánh xạ nhãn tiếng Anh của các chỉ tiêu chính; chưa quy đổi số liệu giữa VAS và US GAAP."
    ALIASES = {
        "BS": {**IfrsStandard.ALIASES["BS"],
               "131": ["Accounts receivable, net", "Trade accounts receivable", "Receivables"],
               "140": ["Inventory", "Inventories, net"], "221": ["Property and equipment, net"],
               "400": ["Total stockholders' equity", "Total shareholders' equity"],
               "440": ["Total liabilities and stockholders' equity"]},
        "IS": {**IfrsStandard.ALIASES["IS"], "10": ["Net sales", "Revenues", "Total revenues"],
               "11": ["Cost of revenue", "Cost of sales"], "60": ["Net income"],
               "70": ["Earnings per share, basic", "Basic earnings per share"]},
        "CF": {**IfrsStandard.ALIASES["CF"], "20": ["Net cash provided by operating activities"],
               "30": ["Net cash used in investing activities"], "40": ["Net cash provided by financing activities"]},
    }


class StandardRegistry:
    """Danh sách chuẩn mực; lấy theo mã (đa hình: người gọi chỉ biết AccountingStandard)."""

    def __init__(self) -> None:
        vas = VasStandard()
        self._cac = {s.ma: s for s in (vas, IfrsStandard(vas), UsGaapStandard(vas))}

    def danh_sach(self) -> list[dict]:
        return [s.thong_tin() for s in self._cac.values()]

    def lay(self, ma: str) -> AccountingStandard:
        if ma not in self._cac:
            raise InvalidInputError(f"Chuẩn mực '{ma}' chưa được hỗ trợ (có: {', '.join(self._cac)})")
        return self._cac[ma]

    def chuan_hoa(self, ma: str, bao_cao: str, nhan: str, ma_so: str | None = None) -> dict:
        return self.lay(ma).chuan_hoa(bao_cao, nhan, ma_so)
