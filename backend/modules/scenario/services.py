"""
Phân tích độ nhạy 3 biến (lãi suất, giá nguyên vật liệu, tỷ giá) tới LNTT, LNST, CFO.

Đơn vị: tỷ VND. Đây là mô hình độ nhạy MỘT NĂM, tuyến tính, KHÔNG phải dự báo.

  ScenarioDriver (ABC) ── InterestRateDriver, MaterialPriceDriver, FxDriver : mỗi biến đầu vào một lớp (đa hình)
  ScenarioEngine       : tổng hợp tác động của mọi driver.
  BaseDataBuilder      : dựng dữ liệu cơ sở từ financial_items.
Các giả định được trả về trong kết quả (gia_dinh) để giao diện hiển thị.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

from core.base import BaseService
from core.database.repository import DataRepository
from core.exceptions import InvalidInputError, MissingBaseDataError

THIEU_BAT_BUOC = ("doanh_thu", "cogs", "lntt", "du_no_vay")


@dataclass
class ScenarioInput:
    delta_interest: float = 0.0
    delta_material: float = 0.0
    delta_fx: float = 0.0
    ty_trong_nvl: float = 1.0
    vi_the_ngoai_te_rong: float = 0.0


class ScenarioDriver(ABC):
    """Một biến đầu vào: tính tác động lên lợi nhuận trước thuế (tỷ VND) và mô tả giả định."""

    ten: str = ""

    @abstractmethod
    def tac_dong(self, base: dict[str, float], p: ScenarioInput) -> float:
        ...

    @abstractmethod
    def gia_dinh(self, p: ScenarioInput) -> str:
        ...


class InterestRateDriver(ScenarioDriver):
    ten = "Lãi suất vay"

    def tac_dong(self, base, p) -> float:
        return -(p.delta_interest / 100.0) * base["du_no_vay"]

    def gia_dinh(self, p) -> str:
        return "Mọi dư nợ vay được định giá lại theo thay đổi lãi suất (không phân biệt vay cố định/thả nổi)."


class MaterialPriceDriver(ScenarioDriver):
    ten = "Giá nguyên vật liệu"

    def tac_dong(self, base, p) -> float:
        return -(p.delta_material / 100.0) * base["cogs"] * p.ty_trong_nvl

    def gia_dinh(self, p) -> str:
        return f"Chi phí nguyên vật liệu = {p.ty_trong_nvl:.0%} giá vốn hàng bán."


class FxDriver(ScenarioDriver):
    """Tác động = -thay đổi tỷ giá x vị thế nợ ngoại tệ ròng (dương = nợ ròng, VND mất giá thì lỗ). BCTC không có sẵn
    vị thế này nên mặc định 0 - KHÔNG tự bịa."""

    ten = "Tỷ giá USD/VND"

    def tac_dong(self, base, p) -> float:
        return -(p.delta_fx / 100.0) * p.vi_the_ngoai_te_rong

    def gia_dinh(self, p) -> str:
        return ("Vị thế nợ ngoại tệ ròng bằng 0 nên biến động tỷ giá không tác động; hãy nhập vị thế thực tế để xem."
                if not p.vi_the_ngoai_te_rong else
                f"Vị thế nợ ngoại tệ ròng {p.vi_the_ngoai_te_rong:,.1f} tỷ VND do người dùng nhập.")


class BaseDataBuilder(BaseService):
    """Dựng dữ liệu cơ sở (tỷ VND) từ financial_items của kỳ."""

    NGUON = "financial_items.csv: IS10, IS11, IS23, IS25, IS26, IS50, IS51, IS52, BS320, BS338, CF02"

    def __init__(self, kho: DataRepository) -> None:
        super().__init__()
        self._kho = kho

    def xay(self, ma_dn: str, ky: int | str) -> dict[str, Any]:
        it = self._kho.items(ma_dn, ky)
        ty = lambda v: None if v is None else v / 1e9  # noqa: E731
        g = lambda bc, ma, n=1: ty(self._kho.lay_gia_tri(it, bc, ma, n))  # noqa: E731
        vay_ngan, vay_dai = g("BS", "320"), g("BS", "338")
        ban_hang, quan_ly = g("IS", "25"), g("IS", "26")
        kh1, kh2 = g("CF", "02"), g("CF", "02", 2)
        lntt, thue_ht, thue_hl = g("IS", "50"), g("IS", "51"), g("IS", "52")
        suy_ra: list[str] = []
        cogs = g("IS", "11")
        if cogs is None and g("IS", "10") is not None and g("IS", "20") is not None:
            cogs = g("IS", "10") - g("IS", "20")          # IS20 = IS10 - IS11
            suy_ra.append("cogs = IS10 - IS20 (không đọc được IS11)")
        base = {
            "doanh_thu": g("IS", "10"), "cogs": cogs, "lntt": lntt, "chi_phi_lai": g("IS", "23"),
            "du_no_vay": None if vay_ngan is None else vay_ngan + (vay_dai or 0.0),
            "khau_hao": None if kh1 is None else kh1 + (kh2 or 0.0),
            # Chi phí cố định chỉ là xấp xỉ: chi phí bán hàng + quản lý doanh nghiệp
            "chi_phi_co_dinh": None if ban_hang is None or quan_ly is None else ban_hang + quan_ly,
            "thue_suat_hieu_dung": None if not lntt or thue_ht is None else (thue_ht + (thue_hl or 0.0)) / lntt,
        }
        return {"base_data": base, "thieu": [k for k in THIEU_BAT_BUOC if base.get(k) is None], "suy_ra": suy_ra,
                "nguon": self.NGUON}


class ScenarioEngine:
    """Tổng hợp tác động của các driver; thêm biến mới = thêm một ScenarioDriver."""

    def __init__(self, drivers: list[ScenarioDriver] | None = None) -> None:
        self._drivers = drivers or [InterestRateDriver(), MaterialPriceDriver(), FxDriver()]

    def chay(self, base: dict[str, float], p: ScenarioInput, tax_rate: float | None = None) -> dict[str, Any]:
        thieu = [k for k in THIEU_BAT_BUOC if base.get(k) is None]
        if thieu:
            raise ValueError(f"Thiếu dữ liệu cơ sở để mô phỏng: {', '.join(thieu)}")
        if not 0.0 <= p.ty_trong_nvl <= 1.0:
            raise InvalidInputError("ty_trong_nvl phải nằm trong [0, 1]")
        thue = tax_rate if tax_rate is not None else (base.get("thue_suat_hieu_dung") or 0.20)
        doanh_thu, cogs, lntt = base["doanh_thu"], base["cogs"], base["lntt"]

        tac_dong = {d.ten: d.tac_dong(base, p) for d in self._drivers}
        total = sum(tac_dong.values())
        impact_material = tac_dong.get("Giá nguyên vật liệu", 0.0)
        new_lntt = lntt + total
        delta_lnst = total * (1.0 - thue)
        new_lnst = lntt * (1.0 - thue) + delta_lnst
        khau_hao = base.get("khau_hao") or 0.0
        new_cfo = new_lntt + khau_hao - max(new_lntt, 0.0) * thue    # chưa tính biến động vốn lưu động

        new_cogs = cogs - impact_material
        bien_gop_moi = (doanh_thu - new_cogs) / doanh_thu if doanh_thu > 0 else 0.0
        cpcd = base.get("chi_phi_co_dinh")
        break_even = (cpcd / bien_gop_moi) if cpcd is not None and bien_gop_moi > 0 else None
        tornado = sorted([{"bien_so": t, "delta_lntt": v, "muc_do_anh_huong": abs(v)} for t, v in tac_dong.items()],
                         key=lambda x: x["muc_do_anh_huong"], reverse=True)
        gia_dinh = ["Mô hình tuyến tính một năm, không phải dự báo."] + [d.gia_dinh(p) for d in self._drivers] + [
            f"Thuế suất áp dụng {thue:.1%}" + (" (thuế suất hiệu dụng của kỳ)." if tax_rate is None and base.get("thue_suat_hieu_dung") else "."),
            "CFO dự báo chưa tính biến động vốn lưu động.",
            "Điểm hòa vốn = chi phí cố định (xấp xỉ bằng chi phí bán hàng + quản lý) / biên lợi nhuận gộp mới."]
        return {"base_lntt": lntt, "new_lntt": new_lntt, "delta_lntt": total, "new_lnst": new_lnst, "delta_lnst": delta_lnst,
                "cfo_du_bao": new_cfo, "break_even_point": break_even, "thue_suat": thue, "tornado_data": tornado,
                "gia_dinh": gia_dinh}


class ScenarioService(BaseService):
    def __init__(self, kho: DataRepository, engine: ScenarioEngine | None = None) -> None:
        super().__init__()
        self._builder, self._engine = BaseDataBuilder(kho), engine or ScenarioEngine()

    def co_so(self, ma_dn: str, ky: int) -> dict:
        return self._builder.xay(ma_dn, ky)

    def mo_phong(self, ma_dn: str, ky: int, p: ScenarioInput, tax_rate: float | None, ghi_de: dict[str, float]) -> dict:
        goc = self._builder.xay(ma_dn, ky)
        base = {**goc["base_data"], **ghi_de}
        thieu = [k for k in THIEU_BAT_BUOC if base.get(k) is None]
        if thieu:
            raise MissingBaseDataError("Thiếu dữ liệu cơ sở", {
                "thong_bao": "Thiếu dữ liệu cơ sở; hãy nhập tay các giá trị còn thiếu (tỷ VND) vào ghi_de.",
                "thieu": thieu, "base_data": goc["base_data"]})
        return {"ma_dn": ma_dn.upper(), "ky": ky, "base_data": base, "suy_ra": goc["suy_ra"],
                "nhap_tay": sorted(ghi_de), "ket_qua": self._engine.chay(base, p, tax_rate)}
