"""
Tóm tắt điều hành (Executive Summary) có cổng kiểm tra số THẬT.

  SourceLedger         : ghi nhận giá trị nguồn đã dùng trong văn bản, kèm nhãn cho audit log.
  SummarySection (ABC) ── BusinessResultSection, ProfitabilitySection, FinancialStructureSection, CashflowSection,
                          NotesSection, RiskSection : mỗi mục một lớp, cùng giao diện render() (đa hình).
  LlmRewriter          : viết lại bằng LLM nhưng bị loại nếu chứa số không có trong dữ liệu nguồn.
  ExecutiveSummaryService : ghép các mục, chạy cổng kiểm tra số, trả kết quả.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from core.audit import NumberAuditor, SoTrongVanBan
from core.base import BaseService
from core.database.repository import DataRepository
from core.formatting import VnFormatter as F
from core.llm import LLMClient

PROMPT_VIET_LAI = (
    "Bạn là một Giám đốc Tài chính (CFO) kiêm Chuyên gia Phân tích Đầu tư cao cấp.\n"
    "Nhiệm vụ của bạn là viết lại bản tóm tắt tài chính sau đây thành một bản Executive Summary sắc bén, cô đọng, chuyên nghiệp.\n\n"
    "NỘI DUNG CẦN ĐẢM BẢO:\n"
    "- Nêu bật các luận điểm kinh doanh chính, điểm mạnh tài chính (sinh lời, dòng tiền CFO, cấu trúc vốn an toàn), điểm yếu hoặc rủi ro cốt lõi.\n"
    "- Trình bày mạch lạc thành các phần có tiêu đề chuẩn Markdown: #### Kết quả kinh doanh, #### Hiệu quả sinh lời, "
    "#### Cấu trúc tài chính và thanh khoản, #### Dòng tiền, #### Rủi ro và lưu ý dữ liệu.\n\n"
    "QUY TẮC BẮT BUỘC ĐỂ ĐẠT AUDIT GATE (KIỂM TRA SỐ TUYỆT ĐỐI):\n"
    "1. GIỮ NGUYÊN 100% TẤT CẢ CON SỐ, NĂM BÁO CÁO VÀ ĐƠN VỊ TÍNH (tỷ đồng, %, lần) CÓ TRONG VĂN BẢN GỐC.\n"
    "2. NẾU VIẾT THÊM CÂU NHẬN ĐỊNH/ĐÁNH GIÁ: Tuyệt đối KHÔNG TỰ Ý ĐƯA THÊM CON SỐ MỚI HOẶC BẤT KỲ NĂM MỚI NÀO VÀO CÂU VIẾT THÊM.\n"
    "3. KHÔNG ĐƯỢC TỰ Ý LÀM TRÒN SỐ (ví dụ: '70.112,83 tỷ đồng' phải giữ đúng '70.112,83', không được sửa thành '70.113').\n"
    "4. KHÔNG bớt hoặc sửa đổi các token số có sẵn trong văn bản gốc.")


class SourceLedger:
    """Gom các giá trị nguồn đã dùng để viết văn bản (đóng gói danh sách, chỉ lộ ra qua phương thức)."""

    def __init__(self) -> None:
        self._muc: list[tuple[str, float]] = []

    @property
    def gia_tri(self) -> list[float]:
        return [v for _, v in self._muc]

    def them(self, nhan: str, v: float) -> float:
        self._muc.append((nhan, float(v)))
        return v

    def tien(self, nhan: str, v: float) -> str:
        self.them(nhan, v)
        return f"{F.so(v / 1e9, 2)} tỷ đồng"

    def ti_le(self, nhan: str, v: float) -> str:
        self.them(nhan, v)
        return f"{F.so(abs(v) * 100, 2)}%"

    def lan(self, nhan: str, v: float) -> str:
        self.them(nhan, v)
        return f"{F.so(abs(v), 2)} lần"

    def nhan_cho_so(self, token: SoTrongVanBan, nam: list[int]) -> str | None:
        for nhan, v in self._muc:
            if NumberAuditor.khop(token, NumberAuditor.tap_cho_phep([v])):
                return nhan
        return "Năm báo cáo" if NumberAuditor.khop(token, [float(n) for n in nam]) else None


@dataclass
class SummaryContext:
    kho: DataRepository
    ma_dn: str
    ky: int
    cs: dict
    cs_truoc: dict
    it: Any
    ghi: SourceLedger
    alerts: list[dict] | None = None
    scenario_result: dict | None = None
    notes: list[dict] = field(default_factory=list)

    def gt(self, t: str):
        return self.cs[t]["gia_tri"] if t in self.cs else None

    def gtt(self, t: str):
        return self.cs_truoc[t]["gia_tri"] if t in self.cs_truoc else None

    def lay(self, bao_cao: str, ma: str):
        return self.kho.lay_gia_tri(self.it, bao_cao, ma)


def _huong(v: float) -> str:
    return "tăng" if v >= 0 else "giảm"


class SummarySection(ABC):
    """Một mục của bản tóm tắt: tiêu đề + nội dung. Lớp con chỉ cài đặt noi_dung()."""

    tieu_de: str = ""
    mac_dinh: str = ""

    @abstractmethod
    def noi_dung(self, c: SummaryContext) -> list[str]:
        """Danh sách câu của mục."""

    def render(self, c: SummaryContext) -> str | None:
        cau = self.noi_dung(c)
        if cau is None:
            return None
        return "\n".join([f"#### {self.tieu_de}", " ".join(cau) or self.mac_dinh])


class BusinessResultSection(SummarySection):
    tieu_de = "Kết quả kinh doanh"
    mac_dinh = "Chưa đủ dữ liệu để đánh giá kết quả kinh doanh."

    def noi_dung(self, c: SummaryContext) -> list[str]:
        ten, ghi, cau = c.kho.ten_doanh_nghiep(c.ma_dn), c.ghi, []
        dt, lng = c.lay("IS", "10"), c.lay("IS", "20")
        lnst_hn, lnst_me = c.lay("IS", "60"), c.lay("IS", "61")
        if dt is not None:
            s = f"Năm {c.ky}, {ten} ghi nhận doanh thu thuần đạt {ghi.tien('Doanh thu thuần', dt)}"
            g = c.gt("tang_truong_doanh_thu")
            if g is not None:
                s += f", {_huong(g)} {ghi.ti_le('Tăng trưởng doanh thu', g)} so với năm {c.ky - 1}"
            cau.append(s + ".")
        if c.gt("gross_margin") is not None:
            c_lng = f" Lợi nhuận gộp đạt {ghi.tien('Lợi nhuận gộp', lng)}" if lng is not None else ""
            cau.append(f"Biên lợi nhuận gộp đạt {ghi.ti_le('Biên lợi nhuận gộp', c.gt('gross_margin'))}.{c_lng}")
        if lnst_hn is not None:
            s = f"Lợi nhuận sau thuế hợp nhất đạt {ghi.tien('Lợi nhuận sau thuế hợp nhất', lnst_hn)}"
            if lnst_me is not None:
                s += f", trong đó lợi nhuận phân bổ cho cổ đông công ty mẹ đạt {ghi.tien('LNST công ty mẹ', lnst_me)}"
            if c.gt("ros") is not None:
                s += f", tương ứng biên lợi nhuận ròng {ghi.ti_le('Biên lợi nhuận ròng', c.gt('ros'))}"
            cau.append(s + ".")
        return cau


class ProfitabilitySection(SummarySection):
    tieu_de = "Hiệu quả sinh lời"
    mac_dinh = "Chưa đủ dữ liệu bình quân hai kỳ để tính ROE và ROA."

    def noi_dung(self, c: SummaryContext) -> list[str]:
        ghi, cau = c.ghi, []
        if c.gt("roe") is not None:
            s = f"Tỷ suất sinh lời trên vốn chủ sở hữu bình quân (ROE) đạt {ghi.ti_le('ROE', c.gt('roe'))}"
            if c.gtt("roe") is not None:
                s += f", {_huong(c.gt('roe') - c.gtt('roe'))} so với {ghi.ti_le('ROE năm trước', c.gtt('roe'))} của năm {c.ky - 1}"
            cau.append(s + ".")
        if c.gt("roa") is not None:
            cau.append(f"Tỷ suất sinh lời trên tổng tài sản bình quân (ROA) đạt {ghi.ti_le('ROA', c.gt('roa'))}.")
        if c.gt("roe") is not None and c.gt("roe") > 0.15:
            nguong = ghi.them("Ngưỡng ROE đánh giá", 15.0)
            cau.append(f"Doanh nghiệp duy trì khả năng sinh lời trên vốn chủ sở hữu tốt (ROE > {int(nguong)}%).")
        return cau


class FinancialStructureSection(SummarySection):
    tieu_de = "Cấu trúc tài chính và thanh khoản"
    mac_dinh = "Chưa đủ dữ liệu bảng cân đối để đánh giá."

    def noi_dung(self, c: SummaryContext) -> list[str]:
        ghi, cau = c.ghi, []
        ts, no, vcsh = (c.lay("BS", m) for m in ("270", "300", "400"))
        if ts is not None:
            s = f"Tại ngày 31/12/{c.ky}, tổng tài sản đạt {ghi.tien('Tổng tài sản', ts)}"
            if no is not None:
                s += f", trong đó nợ phải trả là {ghi.tien('Nợ phải trả', no)}"
            if vcsh is not None:
                s += f" và vốn chủ sở hữu là {ghi.tien('Vốn chủ sở hữu', vcsh)}"
            cau.append(s + ".")
        if c.gt("d_e") is not None:
            cau.append(f"Hệ số nợ trên vốn chủ sở hữu là {ghi.lan('Nợ/Vốn chủ', c.gt('d_e'))}.")
        if c.gt("current_ratio") is not None:
            cau.append(f"Khả năng thanh toán hiện hành là {ghi.lan('Thanh toán hiện hành', c.gt('current_ratio'))}.")
        vay_n, vay_d = c.lay("BS", "320"), c.lay("BS", "338")
        if vay_n is not None:
            s = f"Nợ vay ngắn hạn ghi nhận {ghi.tien('Vay ngắn hạn', vay_n)}"
            if vay_d is not None:
                s += f", vay dài hạn {ghi.tien('Vay dài hạn', vay_d)}"
            cau.append(s + ".")
        nd = c.gt("net_debt_ebitda_gom_dau_tu_ngan_han")
        if nd is not None and nd < 0:
            cau.append("Sau khi trừ tiền và các khoản đầu tư tài chính ngắn hạn, doanh nghiệp duy trì vị thế tiền ròng an toàn.")
        return cau


class CashflowSection(SummarySection):
    tieu_de = "Dòng tiền"
    mac_dinh = "Chưa đủ dữ liệu báo cáo lưu chuyển tiền tệ."

    def noi_dung(self, c: SummaryContext) -> list[str]:
        ghi, cau = c.ghi, []
        cfo = c.gt("cfo") or c.lay("CF", "20")
        cfi, cff = c.lay("CF", "30"), c.lay("CF", "40")
        if cfo is not None:
            cau.append(f"Dòng tiền thuần từ hoạt động kinh doanh (CFO) đạt {ghi.tien('CFO', cfo)}.")
        if cfi is not None:
            cau.append(f"Dòng tiền thuần từ hoạt động đầu tư (CFI) đạt {ghi.tien('CFI', cfi)}.")
        if cff is not None:
            cau.append(f"Dòng tiền thuần từ hoạt động tài chính (CFF) đạt {ghi.tien('CFF', cff)}.")
        return cau


class NotesSection(SummarySection):
    tieu_de = "Thuyết minh liên quan"

    def noi_dung(self, c: SummaryContext) -> list[str] | None:
        if not c.notes:
            return None
        cau = []
        for n in c.notes[:3]:
            a, b = n.get("trang_bat_dau", n.get("trang")), n.get("trang_ket_thuc", n.get("trang"))
            for t in (a, b):
                if t is not None:
                    c.ghi.them("Số trang thuyết minh", float(t))
            trang = f"trang {a}" if a == b or b is None else f"trang {a}-{b}"
            cau.append(f"Thuyết minh mục {n.get('muc', '')} ({trang}) cung cấp thêm chi tiết.")
        return cau


class RiskSection(SummarySection):
    tieu_de = "Rủi ro và lưu ý dữ liệu"
    mac_dinh = "Không có lưu ý bổ sung."

    def noi_dung(self, c: SummaryContext) -> list[str]:
        ghi, cau, sc = c.ghi, [], c.scenario_result
        if sc:
            cau.append("Theo mô phỏng độ nhạy ba biến, lợi nhuận trước thuế dự báo là "
                       f"{F.so(ghi.them('LNTT dự báo', sc['new_lntt']), 1)} tỷ đồng, chênh lệch "
                       f"{'+' if sc['delta_lntt'] >= 0 else '-'}{F.so(abs(ghi.them('Chênh lệch LNTT', sc['delta_lntt'])), 1)} "
                       "tỷ đồng so với cơ sở.")
        muc_cao = [a for a in (c.alerts or []) if a.get("muc_do") in ("HIGH", "MEDIUM")]
        if muc_cao:
            cau.append("Hệ thống ghi nhận các cảnh báo cần lưu ý: " + "; ".join(a["quy_tac"] for a in muc_cao) + ".")
        elif c.alerts is not None:
            cau.append("Các quy tắc chẩn đoán tài chính chưa ghi nhận bất thường lớn ở kỳ này.")
        so_uoc = sum(1 for v in c.cs.values() if v["trang_thai"] == "uoc_tinh")
        if so_uoc:
            ghi.them("Số chỉ số ước tính", float(so_uoc))
            cau.append(f"Lưu ý: {so_uoc} chỉ số dùng giả định hoặc đầu vào độ tin cậy thấp nên chỉ mang tính ước tính.")
        return cau


class LlmRewriter:
    """Viết lại bản tóm tắt bằng LLM (nhiệt độ 0)."""

    def __init__(self, llm: LLMClient) -> None:
        self._llm = llm

    def __call__(self, van_ban: str) -> str:
        return self._llm.generate(
            prompt=f"Hãy viết lại bản tóm tắt tài chính sau thành bản Executive Summary hoàn chỉnh:\n\n{van_ban}",
            temperature=0.0, system_prompt=PROMPT_VIET_LAI)


class ExecutiveSummaryService(BaseService):
    def __init__(self, kho: DataRepository, sections: list[SummarySection] | None = None) -> None:
        super().__init__()
        self._kho = kho
        self._sections = sections or [BusinessResultSection(), ProfitabilitySection(), FinancialStructureSection(),
                                      CashflowSection(), NotesSection(), RiskSection()]

    def tom_tat(self, ma_dn: str, ky: int, ratios: dict | None = None, alerts: list[dict] | None = None,
                scenario_result: dict | None = None, retrieved_notes: list[dict] | None = None,
                viet_lai=None) -> dict[str, Any]:
        ma_dn, ky = str(ma_dn).upper(), int(ky)
        ghi = SourceLedger()
        ctx = SummaryContext(self._kho, ma_dn, ky, ratios if ratios is not None else self._kho.chi_so_ky(ma_dn, ky),
                             self._kho.chi_so_ky(ma_dn, ky - 1), self._kho.items(ma_dn, ky), ghi, alerts,
                             scenario_result, retrieved_notes or [])
        van_mau = "\n\n".join(p for p in (s.render(ctx) for s in self._sections) if p)
        nam = [ky, ky - 1]
        van_ban, nguon, tt = van_mau, "mau", "khong_dung"
        if viet_lai is not None:
            try:
                ung_vien = viet_lai(van_mau)
                if not ung_vien:
                    tt = "loi: LLM trả về rỗng"
                elif all(x["trang_thai"] == "MATCHED" for x in NumberAuditor.kiem_tra_van_ban(ung_vien, ghi.gia_tri, nam)):
                    van_ban, nguon, tt = ung_vien, "llm", "ap_dung"
                else:
                    tt = "bi_loai: bản viết lại chứa số không có trong dữ liệu nguồn"
            except Exception as loi:  # noqa: BLE001
                tt = f"loi: {loi}"
        audit = []
        for s in NumberAuditor.trich_so(van_ban):
            nhan = ghi.nhan_cho_so(s, nam)
            audit.append({"metric": nhan or "Không có trong dữ liệu nguồn", "val_text": s.token,
                          "status": "MATCHED" if nhan else "UNMATCHED"})
        so_tu = len(van_ban.split())
        return {"ma_dn": ma_dn, "ky": ky, "summary_text": van_ban, "word_count": so_tu,
                "trong_khoang_350_450": 350 <= so_tu <= 450,
                "audit_passed": bool(audit) and all(a["status"] == "MATCHED" for a in audit), "audit_log": audit,
                "nguon_van_ban": nguon, "viet_lai": tt}
