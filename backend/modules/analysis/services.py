"""
Phân tích chuyên sâu: DuPont + động lực ROE, phân tích ngang (YoY), dọc (tỷ trọng),
đối sánh ngành. Mọi bộ phân tích kế thừa core.base.Analyzer và cài đặt analyze() (đa hình).
"""
from __future__ import annotations

import math
from typing import Any


from core.base import Analyzer
from core.exceptions import InvalidInputError
from modules.validate.services import RatioEngine


def _so(v) -> float | None:
    return None if v is None or (isinstance(v, float) and (math.isnan(v) or math.isinf(v))) else float(v)


class DuPontAnalyzer(Analyzer):
    """ROE = biên lợi nhuận ròng x vòng quay tài sản x đòn bẩy tài chính; phân rã thay đổi ROE theo từng nhân tố."""

    NHAN_TO = [("bien_loi_nhuan", "Biên lợi nhuận ròng", "dupont_bien_loi_nhuan_rong"),
               ("vong_quay_tai_san", "Vòng quay tài sản", "dupont_vong_quay_tai_san"),
               ("don_bay_tai_chinh", "Đòn bẩy tài chính", "dupont_don_bay_tai_chinh")]

    @staticmethod
    def phan_ra(truoc: list[float | None], nay: list[float | None], roe_truoc, roe_nay) -> list[float | None]:
        """Đóng góp của từng nhân tố vào (ROE nay - ROE trước). Ưu tiên phân rã logarit (tổng đúng bằng chênh lệch,
        không phụ thuộc thứ tự); nếu có nhân tố không dương thì dùng thay thế tuần tự."""
        if None in truoc or None in nay or roe_truoc is None or roe_nay is None:
            return [None] * len(nay)
        d_roe = roe_nay - roe_truoc
        if all(v > 0 for v in truoc + nay) and roe_truoc > 0 and roe_nay > 0 and abs(math.log(roe_nay / roe_truoc)) > 1e-12:
            ln_roe = math.log(roe_nay / roe_truoc)
            return [d_roe * math.log(n / t) / ln_roe for t, n in zip(truoc, nay)]
        if abs(d_roe) < 1e-12:
            return [0.0] * len(nay)
        ra, hien = [], list(truoc)
        for i in range(len(nay)):
            cu = math.prod(hien)
            hien[i] = nay[i]
            ra.append(math.prod(hien) - cu)
        return ra

    def analyze(self, ma_dn: str, ky: int, **_: Any) -> dict:
        ma_dn, ky = ma_dn.upper(), int(ky)
        nay, truoc = self.kho.chi_so_ky(ma_dn, ky), self.kho.chi_so_ky(ma_dn, ky - 1)
        gt = lambda d, t: d[t]["gia_tri"] if t in d else None  # noqa: E731
        roe_nay, roe_truoc = gt(nay, "dupont_roe") if "dupont_roe" in nay else gt(nay, "roe"), \
            (gt(truoc, "dupont_roe") if "dupont_roe" in truoc else gt(truoc, "roe"))
        v_nay = [gt(nay, c) for _, _, c in self.NHAN_TO]
        v_truoc = [gt(truoc, c) for _, _, c in self.NHAN_TO]
        dong_gop = self.phan_ra(v_truoc, v_nay, roe_truoc, roe_nay)
        nhan_to = []
        for (ma, ten, _), a, b, g in zip(self.NHAN_TO, v_nay, v_truoc, dong_gop):
            tuong_doi = (a / b - 1) if a is not None and b not in (None, 0) else None
            nhan_to.append({"ma": ma, "ten": ten, "gia_tri": a, "gia_tri_truoc": b, "thay_doi_tuong_doi": tuong_doi,
                            "dong_gop_vao_roe": g})
        dong_luc = None
        co_g = [f for f in nhan_to if f["dong_gop_vao_roe"] is not None]
        ghi_chu = ""
        if co_g:
            f = max(co_g, key=lambda x: abs(x["dong_gop_vao_roe"]))
            huong = "tăng" if f["dong_gop_vao_roe"] >= 0 else "giảm"
            dong_luc = {"ma": f["ma"], "ten": f["ten"],
                        "nhan_xet": f"{f['ten']} là nhân tố chi phối: góp phần làm ROE {huong} "
                                    f"{abs(f['dong_gop_vao_roe']) * 100:.2f} điểm %."}
        else:
            ghi_chu = "Chưa đủ số liệu hai kỳ liên tiếp để phân rã động lực tăng trưởng ROE."
        if roe_nay is None:
            ghi_chu = (ghi_chu + " " if ghi_chu else "") + "Chưa có ROE của kỳ này (thiếu số bình quân hai kỳ)."
        return {"ma_dn": ma_dn, "ky": ky, "roe": roe_nay, "roe_truoc": roe_truoc, "nhan_to": nhan_to,
                "dong_luc_chinh": dong_luc, "ghi_chu": ghi_chu}


class TrendAnalyzer(Analyzer):
    """Phân tích ngang: so sánh từng chỉ tiêu với năm liền trước (báo cáo năm nên chỉ có YoY)."""

    def analyze(self, ma_dn: str, ky: int, bao_cao: str = "BS", **_: Any) -> list[dict]:
        if bao_cao not in ("BS", "IS", "CF"):
            raise InvalidInputError("bao_cao phải là BS, IS hoặc CF")
        a = self.kho.items(ma_dn, ky)
        b = self.kho.items(ma_dn, int(ky) - 1)
        a, b = a[a["bao_cao"] == bao_cao], b[b["bao_cao"] == bao_cao]
        a = a.drop_duplicates(["ma_so_chuan", "ten_chi_tieu"]).set_index(["ma_so_chuan", "ten_chi_tieu"])
        b = b.drop_duplicates(["ma_so_chuan", "ten_chi_tieu"]).set_index(["ma_so_chuan", "ten_chi_tieu"])
        ra = []
        for (ma, ten), r in a.iterrows():
            nay = float(r["gia_tri_dong"])
            truoc = float(b.loc[(ma, ten), "gia_tri_dong"]) if (ma, ten) in b.index else None
            
            # --- BỔ SUNG XỬ LÝ TEN_CHI_TIEU BỊ NAN ---
            ten_str = "" if ten is None or (isinstance(ten, float) and math.isnan(ten)) else str(ten)
            ma_str = "" if ma is None or (isinstance(ma, float) and math.isnan(ma)) else str(ma)
            # -----------------------------------------

            ra.append({
                "ma_so": ma_str, 
                "ten_chi_tieu": ten_str, 
                "gia_tri": nay, 
                "gia_tri_truoc": truoc,
                "chenh_lech": None if truoc is None else nay - truoc,
                "ty_le_thay_doi": None if not truoc else (nay - truoc) / abs(truoc)
            })
        return sorted(ra, key=lambda x: (len(x["ma_so"]), x["ma_so"]))


class StructureAnalyzer(Analyzer):
    """Phân tích dọc: tỷ trọng từng khoản mục trên Tổng tài sản (BS) hoặc Doanh thu thuần (IS/CF)."""

    def analyze(self, ma_dn: str, ky: int, bao_cao: str = "BS", **_: Any) -> dict:
        if bao_cao not in ("BS", "IS", "CF"):
            raise InvalidInputError("bao_cao phải là BS, IS hoặc CF")
        it = self.kho.items(ma_dn, ky)
        loai_co_so, ma_co_so, ten = ("BS", "270", "Tổng tài sản") if bao_cao == "BS" else ("IS", "10", "Doanh thu thuần")
        co_so = self.kho.lay_gia_tri(it, loai_co_so, ma_co_so, dong=True)
        if not co_so:
            raise InvalidInputError(f"Thiếu cơ sở {ten} (mã {ma_co_so}) của {ma_dn.upper()} năm {ky} để tính tỷ trọng")
        d = it[it["bao_cao"] == bao_cao].drop_duplicates(["ma_so_chuan", "ten_chi_tieu"])
        
        dong = []
        for r in d.itertuples():
            # --- BỔ SUNG XỬ LÝ TEN_CHI_TIEU BỊ NAN ---
            ten_ten = getattr(r, "ten_chi_tieu", "")
            ten_str = "" if ten_ten is None or (isinstance(ten_ten, float) and math.isnan(ten_ten)) else str(ten_ten)
            ma_ma = getattr(r, "ma_so_chuan", "")
            ma_str = "" if ma_ma is None or (isinstance(ma_ma, float) and math.isnan(ma_ma)) else str(ma_ma)
            # -----------------------------------------

            dong.append({
                "ma_so": ma_str, 
                "ten_chi_tieu": ten_str, 
                "gia_tri": float(r.gia_tri_dong),
                "ty_trong": float(r.gia_tri_dong) / co_so
            })
            
        dong.sort(key=lambda x: (len(x["ma_so"]), x["ma_so"]))
        return {"co_so": {"ma_so": ma_co_so, "ten": ten, "gia_tri": co_so}, "dong": dong}


class BenchmarkAnalyzer(Analyzer):
    """Đối sánh với đối thủ do người dùng chọn (hoặc mọi doanh nghiệp còn lại trong danh mục)."""

    THAP_LA_TOT = {"d_e", "debt_to_assets", "vay_tren_von_chu", "net_debt_ebitda", "net_debt_ebitda_gom_dau_tu_ngan_han",
                   "so_ngay_ton_kho", "ky_thu_tien_binh_quan", "ccc", "ban_hang_tren_doanh_thu", "quan_ly_tren_doanh_thu"}
    KHONG_SO_SANH = {"eps_co_ban", "cfo", "capex", "fcf", "ebitda", "thue_suat_hieu_dung", "so_ngay_tra_tien",
                     "dupont_roe", "roe_cong_ty_me"}
    BIEN_DO_TUONG_DUONG = 0.05

    def __init__(self, kho, engine: RatioEngine | None = None) -> None:
        super().__init__(kho)
        self._engine = engine or RatioEngine()

    def analyze(self, ma_dn: str, ky: int, peers: list[str] | None = None, **_: Any) -> dict:
        ma_dn, ky = ma_dn.upper(), int(ky)
        r = self.kho.ratios()
        r = r[r["ky"] == str(ky)]
        if (r["pham_vi"] == "hop_nhat").any():
            r = r[r["pham_vi"] == "hop_nhat"]
        if ma_dn not in set(r["ma_dn"]):
            raise InvalidInputError(f"Chưa có chỉ số của {ma_dn} năm {ky}")
        peers = [p.upper() for p in (peers or []) if p.strip() and p.upper() != ma_dn] or \
            sorted(set(r["ma_dn"]) - {ma_dn})
        ra = []
        for ten, nhom in r[r["ma_dn"] == ma_dn].drop_duplicates("ten_chi_so").set_index("ten_chi_so").iterrows():
            v = _so(nhom["gia_tri"])
            theo_dn = {dn: _so(g["gia_tri"].iloc[0]) for dn, g in r[r["ten_chi_so"] == ten].groupby("ma_dn")}
            gia_peer = [theo_dn[p] for p in peers if theo_dn.get(p) is not None]
            tb = sum(gia_peer) / len(gia_peer) if gia_peer else None
            xep_hang, tong, danh_gia = None, len([x for x in [v, *gia_peer] if x is not None]), "khong_so_sanh"
            if v is not None and tb is not None and ten not in self.KHONG_SO_SANH:
                thap_tot = ten in self.THAP_LA_TOT
                xep = sorted([v, *gia_peer], reverse=not thap_tot)
                xep_hang = xep.index(v) + 1
                if abs(v - tb) <= self.BIEN_DO_TUONG_DUONG * max(abs(tb), 1e-9):
                    danh_gia = "tuong_duong"
                else:
                    danh_gia = "tot_hon" if (v < tb) == thap_tot else "kem_hon"
            ra.append({"ten_chi_so": ten, "nhom": self._engine.nhom_cua(ten) if not ten.startswith("ocf") and
                       ten not in ("cfo", "capex", "fcf", "fcf_margin") else "dong_tien",
                       "gia_tri": v, "trung_binh_peers": tb,
                       "chenh_lech": None if v is None or tb is None else v - tb,
                       "xep_hang": xep_hang, "tren_tong": tong, "danh_gia": danh_gia})
        return {"ma_dn": ma_dn, "ky": ky, "peers": peers, "chi_so": ra}
