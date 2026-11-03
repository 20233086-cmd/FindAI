"""
Bước 2 của pipeline: làm sạch số, ánh xạ chỉ tiêu, dựng financial_items và chunks.

  Input : data/interim/pages.jsonl
  Output: data/processed/financial_items.csv, ocr_fix_log.csv, chua_anh_xa.csv, loi_can_doi_bctc.csv, chunks.jsonl

Các lớp
  NumberNormalizer  : sửa lỗi OCR, đọc dấu phân cách theo quy ước số Việt Nam (KHÔNG xóa dấu toàn cục).
  NameMatcher       : so khớp mã/tên chỉ tiêu với từ điển (Fuzzy). LineItemMapper = NameMatcher + từ điển đã nạp.
  MappingStore      : đọc/ghi từ điển vas_mapping.json.
  StatementParser   : tách dòng BS/IS/CF từ trang, phân loại trang, dựng financial_items.
  BalanceInferrer   : chọn giá trị đúng giữa các nguồn bằng đẳng thức kế toán.
  NoteChunker       : cắt thuyết minh thành chunk cho RAG.
  CleanStep         : PipelineStep ghép các lớp trên.
"""
from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path

import pandas as pd

from core.base import PipelineStep
from core.config import CHUNK_NGUONG_TACH_CAP_2, CHUNK_TOI_DA, INTERIM_DIR, MAPPING_PATH, PROCESSED_DIR
from core.schema import COT_FINANCIAL_ITEMS, LOAI_BAO_CAO
from core.utils import TableIO, VietnameseText, log


# ---- [num] hằng số / kiểu dữ liệu ----
@dataclass
class KetQuaSo:
    """Kết quả chuẩn hóa một chuỗi số: giá trị, lý do đã sửa (nếu có) và độ tin cậy 0..1."""
    gia_tri: int | float | None
    ly_do: str = ""
    do_tin_cay: float = 1.0

BANG_SUA_KY_TU = str.maketrans({"O": "0", "o": "0", "I": "1", "l": "1", "|": "1"})

KY_TU_GACH = {"-", "–", "—", "−"}

MAU_TOKEN_SO = re.compile(r"^[\(\-−–]?\s*[\dOolI|][\dOolI|.,\s]*\)?$")

MAU_MA_SO = re.compile(r"^\d{2,3}$")


# ---- [map] hằng số / kiểu dữ liệu ----
try:
    from rapidfuzz import fuzz
    HAS_RAPIDFUZZ = True
except ImportError:
    HAS_RAPIDFUZZ = False


# ---- [logic] hằng số / kiểu dữ liệu ----
QUY_TAC: dict[str, list[list[tuple]]] = {
    "BS": [
        [("270", 1), ("100", -1), ("200", -1)],
        [("440", 1), ("300", -1), ("400", -1)],
        [("270", 1), ("440", -1)],
        [("100", 1), ("110", -1), ("120", -1), ("130", -1), ("140", -1), ("150", -1, True)],
        [("200", 1), ("210", -1), ("220", -1), ("230", -1, True), ("240", -1, True), ("250", -1), ("260", -1)],
        [("300", 1), ("310", -1), ("330", -1, True)],
        [("110", 1), ("111", -1), ("112", -1)],
        [("140", 1), ("141", -1), ("149", -1, True)],
        [("221", 1), ("222", -1), ("223", -1)],
        [("227", 1), ("228", -1), ("229", -1)],
        [("150", 1), ("151", -1), ("152", -1), ("153", -1, True), ("154", -1, True), ("155", -1, True)],
        [("120", 1), ("123", -1), ("121", -1, True), ("122", -1, True), ("124", -1, True)],
        [("130", 1), ("131", -1)] + [(m, -1, True) for m in ("132", "133", "134", "135", "136", "137", "139")],
        [("250", 1), ("252", -1), ("253", -1), ("254", -1, True), ("255", -1, True), ("251", -1, True)],
        [("240", 1), ("241", -1, True), ("242", -1)],
        [("310", 1), ("311", -1)] + [(str(m), -1, True) for m in range(312, 325)],
        [("330", 1), ("337", -1, True)] + [(str(m), -1, True) for m in (331, 332, 333, 334, 335, 336, 338, 339, 340, 341, 342, 343)],
        [("421", 1), ("421a", -1), ("421b", -1)],
        [("230", 1), ("231", -1), ("232", -1)],
        [("210", 1)] + [(m, -1, True) for m in ("211", "212", "213", "214", "215", "216", "219")],
        [("410", 1), ("411", -1), ("421", -1)] + [(str(m), -1, True) for m in (412, 413, 414, 415, 416, 417, 418, 419, 420, 429)],
        [("400", 1), ("410", -1), ("430", -1, True)],
    ],
    "IS": [
        [("10", 1), ("01", -1), ("02", 1, True)],
        [("20", 1), ("10", -1), ("11", 1)],
        [("30", 1), ("20", -1), ("21", -1), ("22", 1), ("24", -1, True), ("25", 1), ("26", 1)],
        [("40", 1), ("31", -1), ("32", 1)],
        [("50", 1), ("30", -1), ("40", -1)],
        [("60", 1), ("50", -1), ("51", 1), ("52", 1, True)],
        [("60", 1), ("61", -1), ("62", -1, True)],
    ],
    "CF": [
        [("50", 1), ("20", -1), ("30", -1), ("40", -1)],
        [("70", 1), ("60", -1), ("50", -1), ("61", -1, True), ("62", -1, True)],
        [("20", 1), ("08", -1)] + [(m, -1, True) for m in ("09", "10", "11", "12", "13", "14", "15", "16", "17")],
        [("30", 1)] + [(m, -1, True) for m in ("21", "22", "23", "24", "25", "26", "27")],
    ],
}

DUNG_SAI = 5.0  # đồng; số liệu BCTC là số nguyên nên chỉ cho lệch làm tròn rất nhỏ


# ---- [bc] hằng số / kiểu dữ liệu ----
_GACH = {"-", "–", "—", "−"}

_MAU_TIEN = re.compile(r"^\(?[-−–]?[\dOoIl|](?=[\dOoIl|.,]*[.,])[\dOoIl|.,]{3,}\)?$")

_MAU_MA = re.compile(r"^\d{2,3}[a-b]?$")

_MAU_GHI_CHU = re.compile(r"^(?:\d{1,2}(?:[\(\{\[][a-zA-Z0-9][\)\}\]])?|[A-Za-z]{1,3}[.\-]?[0-9IlLtT]{1,3}"
                          r"(?:[\(\{\[][a-zA-Z0-9]{1,3}[\)\}\]])?\.?)$")

_MAU_GHI_CHU_V = re.compile(r"^[IVX]{1,3}\.\d{1,2}", re.I)

_KY_TU_DAU_RAC = "§|=_'\"`´"


# ---- [chunk] hằng số / kiểu dữ liệu ----
MAU_TIEU_DE_TM = re.compile(r"^(?:[IVX]{1,4}\.|\d{1,2}(?:\.\d{1,2}){0,2}\.?)\s+(?P<ten>\S.{2,110})$")


class NumberNormalizer:
    """Chuẩn hóa chuỗi số BCTC: sửa lỗi OCR, đọc dấu phân cách theo quy ước số Việt Nam, ghi lý do + độ tin cậy."""

    @classmethod
    def la_token_so(cls, chuoi: str) -> bool:
        """Chuỗi có giống một con số trong BCTC không (kể cả dấu gạch '-' nghĩa là 0)."""
        s = (chuoi or "").strip()
        if s in KY_TU_GACH:
            return True
        return bool(MAU_TOKEN_SO.match(s)) and bool(re.search(r"\d", s))

    @classmethod
    def _nhom_hop_le(cls, cac_phan: list[str]) -> bool:
        """Kiểm tra cách nhóm hàng nghìn: nhóm đầu 1-4 chữ số, các nhóm sau từ 3-4 chữ số."""
        if not cac_phan or not cac_phan[0].isdigit():
            return False
        return (1 <= len(cac_phan[0]) <= 4 
                and all(3 <= len(p) <= 4 and p.isdigit() for p in cac_phan[1:] if p))

    @classmethod
    def chuan_hoa(cls, chuoi: str | None) -> KetQuaSo:
        """Chuyển chuỗi số trong BCTC thành số thật, xử lý dính lỗi OCR."""
        goc = "" if chuoi is None else str(chuoi)
        s = goc.replace("\u00a0", " ").strip()
        s = s.strip(".")
        if s == "":
            return KetQuaSo(None, "ô trống", 0.0)
        if s in KY_TU_GACH:
            return KetQuaSo(0, "dấu gạch được hiểu là 0", 1.0)

        if s.endswith(","):
            s = s[:-1]
        if s.endswith(".00") and s.count(".") > 1:
            s = s[:-3]
        if s.startswith("(") and s.endswith(")") and s.count(".") == 1 and len(s.split(".")[1].rstrip(")")) > 3:
            s = s.split(".")[0] + ")"

        ly_do: list[str] = []
        do_tin_cay = 1.0
        s = s.replace("−", "-").replace("–", "-")
        am = s.startswith("(") or s.startswith("-") or s.endswith(")")
        s = re.sub(r"[()\-\s]", "", s)

        if not re.search(r"\d", s) or not re.fullmatch(r"[\dOoIl|.,]+", s):
            return KetQuaSo(None, f"không phải số: '{goc.strip()}'", 0.0)
        so_ky_tu_sua = sum(1 for c in s if c in "OoIl|")
        if so_ky_tu_sua:
            s = s.translate(BANG_SUA_KY_TU)
            ly_do.append(f"sửa {so_ky_tu_sua} ký tự OCR (O/o->0, I/l/|->1)")
            do_tin_cay = min(do_tin_cay, 0.7)

        cac_dau = [c for c in s if c in ".,"]
        gia_tri: int | float | None = None
        co_hai_loai = "." in s and "," in s

        if not cac_dau:
            gia_tri = int(s)
        else:
            cuoi = max(s.rfind("."), s.rfind(","))
            dau_cuoi, phan_sau = s[cuoi], s[cuoi + 1:]
            if co_hai_loai:
                if 1 <= len(phan_sau) <= 2:
                    phan_nguyen = re.sub(r"[.,]", "", s[:cuoi])
                    gia_tri = float(f"{phan_nguyen}.{phan_sau}")
                    if dau_cuoi == ".":
                        ly_do.append("dạng '1,234.56' (kiểu Anh) được đọc là thập phân")
                        do_tin_cay = min(do_tin_cay, 0.8)
                else:
                    cac_phan = re.split(r"[.,]", s)
                    if cls._nhom_hop_le(cac_phan):
                        gia_tri = int("".join(cac_phan))
                        ly_do.append("dấu phân cách lẫn lộn, coi tất cả là phân cách hàng nghìn")
                        do_tin_cay = min(do_tin_cay, 0.6)
            else:
                cac_phan = s.split(dau_cuoi)
                if len(cac_phan) >= 3:
                    if cls._nhom_hop_le(cac_phan):
                        gia_tri = int("".join(cac_phan))
                        if dau_cuoi == ",":
                            ly_do.append("dấu ',' dùng làm phân cách hàng nghìn (chuẩn VN là '.')")
                            do_tin_cay = min(do_tin_cay, 0.6)
                else:
                    dau_nguyen, phan_sau = cac_phan
                    if len(phan_sau) == 3 and 1 <= len(dau_nguyen) <= 3 and dau_nguyen.isdigit():
                        gia_tri = int(dau_nguyen + phan_sau)
                        if dau_cuoi == ",":
                            ly_do.append("dấu ',' + 3 chữ số được coi là phân cách hàng nghìn")
                            do_tin_cay = min(do_tin_cay, 0.6)
                    elif 1 <= len(phan_sau) <= 2 and dau_nguyen.isdigit():
                        gia_tri = float(f"{dau_nguyen}.{phan_sau}")
                        if dau_cuoi == ".":
                            ly_do.append("dấu '.' + 1-2 chữ số được coi là thập phân")
                            do_tin_cay = min(do_tin_cay, 0.8)
                    elif len(phan_sau) == 3 and dau_nguyen.isdigit():
                        gia_tri = float(f"{dau_nguyen}.{phan_sau}")
                        ly_do.append("ngoài quy tắc nhóm 3 chữ số, coi là thập phân")
                        do_tin_cay = min(do_tin_cay, 0.5)

        # Xử lý chuỗi số bị dính lỗi dấu phân cách OCR với giới hạn độ dài hợp lệ (6..13 chữ số)
        if gia_tri is None:
            raw_digits = re.sub(r"[.,]", "", s)
            if raw_digits.isdigit() and 6 <= len(raw_digits) <= 18:
                gia_tri = int(raw_digits)
                ly_do.append("Tự động gộp chuỗi số bị dính dấu phân cách OCR")
                do_tin_cay = min(do_tin_cay, 0.6)

        if gia_tri is None:
            return KetQuaSo(None, f"dấu phân cách đặt sai vị trí: '{goc.strip()}'", 0.0)

        if am:
            gia_tri = -gia_tri

        return KetQuaSo(gia_tri, "; ".join(ly_do), do_tin_cay)


class NameMatcher:
    """So khớp tên/mã chỉ tiêu với từ điển ánh xạ (Fuzzy Matching)."""

    @classmethod
    def tao_mapping_mac_dinh(cls) -> dict:
        return {
            "phien_ban": "3.0",
            "chi_tieu": {}
        }

    @classmethod
    def ghi_mapping(cls, duong_dan: Path, mapping: dict) -> None:
        duong_dan.parent.mkdir(parents=True, exist_ok=True)
        duong_dan.write_text(json.dumps(mapping, ensure_ascii=False, indent=2), encoding="utf-8")

    @classmethod
    def nap_mapping(cls, duong_dan: Path) -> dict:
        if duong_dan and Path(duong_dan).exists():
            return json.loads(Path(duong_dan).read_text(encoding="utf-8"))
        log.warning("Chưa có %s, dùng từ điển mặc định", duong_dan)
        return cls.tao_mapping_mac_dinh()

    @classmethod
    def _chuan_hoa_ten(cls, ten: str) -> str:
        if not ten:
            return ""
        s = ten.lower()
        s = unicodedata.normalize('NFD', s)
        s = re.sub(r'[\u0300-\u036f]', '', s).replace('đ', 'd')
        for _ in range(2):
            s = re.sub(r"^(?:[ivxabcd]{1,4}|\d{1,2})\s*[\.\-\)]\s*", "", s)
        s = re.sub(r"\([^)]*\)", " ", s)
        return re.sub(r"[^a-z0-9 ]+", " ", s).strip()

    @classmethod
    def do_tuong_dong_ten(cls, a: str, b: str) -> float:
        ca, cb = cls._chuan_hoa_ten(a), cls._chuan_hoa_ten(b)
        if not ca or not cb:
            return 0.0
        if HAS_RAPIDFUZZ:
            return fuzz.token_sort_ratio(ca, cb) / 100.0
        return SequenceMatcher(None, ca, cb).ratio()

    @classmethod
    def tra_cuu_mapping(cls, mapping: dict, loai: str, ma_so: str, ten_goc: str) -> dict:
        """Ánh xạ một dòng báo cáo về chỉ tiêu chuẩn dựa trên mã số hoặc khớp Fuzzy tên."""
        cac_chi_tieu = mapping.get("chi_tieu", {})
    
        # 1. Chuẩn hóa mã số: Bỏ đuôi .0 nếu bị ép kiểu float (ví dụ '21.0' -> '21')
        ma_so_str = str(ma_so).strip()
        if ma_so_str.endswith('.0'):
            ma_so_str = ma_so_str[:-2]

        ma_so_clean = re.sub(r'[^0-9a-zA-B]', '', ma_so_str)
        ma_so_padded = ma_so_clean.zfill(2) if ma_so_clean.isdigit() and len(ma_so_clean) == 1 else ma_so_clean
    
        muc = cac_chi_tieu.get(f"{loai}:{ma_so_padded}") or cac_chi_tieu.get(f"{loai}:{ma_so_clean}")
        if not muc:
            for k, v in cac_chi_tieu.items():
                v_ma = str(v.get("ma_so")).strip()
                if v_ma.endswith('.0'):
                    v_ma = v_ma[:-2]
                if v.get("bao_cao") == loai:
                    if v_ma == ma_so_clean or v_ma == ma_so_padded:
                        muc = v
                        break
                    if v_ma.isdigit() and ma_so_clean.isdigit() and int(v_ma) == int(ma_so_clean):
                        muc = v
                        break

        if muc:
            danh_sach_ten = [muc.get("ten_chuan", "")] + muc.get("ten_bien_the", [])
            max_sim = max((cls.do_tuong_dong_ten(ten_goc, t) for t in danh_sach_ten), default=1.0) if ten_goc else 1.0
        
            if max_sim < 0.35:
                ung_vien = {}
                for m2 in cac_chi_tieu.values():
                    if m2.get("bao_cao") != loai or m2 is muc:
                        continue
                    d = max((cls.do_tuong_dong_ten(ten_goc, t) for t in [m2.get("ten_chuan", "")] + m2.get("ten_bien_the", [])),
                            default=0.0)
                    if d >= 0.85:
                        ung_vien[m2["ma_so"]] = (d, m2)
                if len(ung_vien) == 1:
                    d, m2 = next(iter(ung_vien.values()))
                    return {"ten_chuan": m2["ten_chuan"], "ten_noi_bo": m2["ten_noi_bo"], "ma_so": m2["ma_so"],
                            "cach_khop": "ten", "do_tin_cay": round(d, 2),
                            "ghi_chu": f"mã {ma_so_str} đọc từ OCR không khớp tên; theo tên đổi sang mã {m2['ma_so']}"}
        
            return {
                "ten_chuan": muc["ten_chuan"],
                "ten_noi_bo": muc["ten_noi_bo"],
                "ma_so": muc["ma_so"],
                "cach_khop": "ma_so",
                "do_tin_cay": 1.0 if max_sim >= 0.35 else 0.8,
                "ghi_chu": "" if max_sim >= 0.35 else f"tên gốc khác từ điển (độ giống {max_sim:.2f})"
            }

        # Nếu mã số không khớp từ điển, thực hiện khớp Fuzzy theo tên
        tot_nhat, diem_tot_nhat = None, 0.0
        for khoa, m in cac_chi_tieu.items():
            if m.get("bao_cao") != loai:
                continue
            danh_sach_ten = [m.get("ten_chuan", "")] + m.get("ten_bien_the", [])
            for t in danh_sach_ten:
                d = cls.do_tuong_dong_ten(ten_goc, t)
                if d > diem_tot_nhat:
                    tot_nhat, diem_tot_nhat = m, d

        if tot_nhat and diem_tot_nhat >= 0.80:
            return {
                "ten_chuan": tot_nhat["ten_chuan"],
                "ten_noi_bo": tot_nhat["ten_noi_bo"],
                "ma_so": tot_nhat["ma_so"],
                "cach_khop": "ten",
                "do_tin_cay": round(diem_tot_nhat, 2),
                "ghi_chu": f"Khớp Fuzzy tên ({diem_tot_nhat:.2f}) với mã {tot_nhat['ma_so']}"
            }

        return {
            "ten_chuan": ten_goc,
            "ten_noi_bo": "",
            "ma_so": ma_so_str,
            "cach_khop": "khong_khop",
            "do_tin_cay": 0.5,
            "ghi_chu": f"Mã số {ma_so} và tên chưa có trong từ điển"
        }


class BalanceInferrer:
    """Chọn giá trị đúng giữa các nguồn trích bằng đẳng thức kế toán; cảnh báo vi phạm cân đối BCTC."""

    @classmethod
    def _du_lieu_quy_tac(cls, qt: list[tuple], gia_tri: dict[str, float]):
        """Trả về tổng sai lệch của quy tắc, hoặc None nếu thiếu thành phần bắt buộc."""
        tong = 0.0
        for t in qt:
            ma, he_so = t[0], t[1]
            tuy_chon = len(t) > 2 and t[2]
            if ma not in gia_tri:
                if tuy_chon:
                    continue
                return None
            tong += he_so * gia_tri[ma]
        return tong

    @classmethod
    def _diem(cls, ma: str, v: float, gia_tri: dict[str, float], bao_cao: str) -> int:
        """Điểm của một ứng viên: (số quy tắc thỏa) - (số quy tắc vi phạm) trong các quy tắc có chứa mã đó."""
        tam = dict(gia_tri)
        tam[ma] = v
        diem = 0
        for qt in QUY_TAC.get(bao_cao, []):
            if ma not in {t[0] for t in qt}:
                continue
            d = cls._du_lieu_quy_tac(qt, tam)
            if d is None:
                continue
            diem += 1 if abs(d) <= DUNG_SAI else -1
        return diem

    @classmethod
    def chon_ung_vien(cls, tat_ca: pd.DataFrame) -> pd.DataFrame:
        """Gộp các dòng trùng khóa (ma_dn, ky, pham_vi, bao_cao, ma_so) về một dòng.

        Đầu vào có thêm cột 'uu_tien' (0 = nguồn là báo cáo cùng năm, 1 = cột năm trước của báo cáo năm sau).
        Giá trị hợp lệ giống nhau từ nhiều nguồn -> giữ nguyên. Lệch nhau -> chọn theo điểm cân đối, hòa thì theo uu_tien.
        """
        if tat_ca.empty:
            return tat_ca.drop(columns=["uu_tien"], errors="ignore")
        ket_qua = []
        for (ma_dn, ky, pham_vi, bao_cao), nhom in tat_ca.groupby(["ma_dn", "ky", "pham_vi", "bao_cao"], sort=False):
            # Khóa gồm mã số và số thứ tự khi báo cáo dùng trùng mã ('02', '02#2'...)
            khoa_dong = nhom["ma_so"] + nhom["ten_chi_tieu"].str.extract(r"( #\d+)$")[0].fillna("").str.replace(" #", "#")
            theo_ma = {m: g for m, g in nhom.groupby(khoa_dong, sort=False)}
            tam: dict[str, float] = {}
            xung_dot: dict[str, list[float]] = {}
            for m, g in theo_ma.items():
                hop = g[(~g["co_loi"]) & g["gia_tri_chuan"].notna()]
                if hop.empty:
                    continue
                tam[m] = float(hop.sort_values(["uu_tien", "do_tin_cay"], ascending=[True, False]).iloc[0]["gia_tri_chuan"])
                gt = sorted({float(v) for v in hop["gia_tri_chuan"]})
                if len(gt) > 1:
                    xung_dot[m] = gt
            ghi_chu: dict[str, str] = {}
            for _ in range(2):  # hai lượt để các xung đột phụ thuộc nhau ổn định
                for m, cac in xung_dot.items():
                    diem = {v: cls._diem(m, v, tam, bao_cao) for v in cac}
                    cao = max(diem.values())
                    tot = [v for v, d in diem.items() if d == cao]
                    if len(tot) == 1 and cao > min(diem.values()):
                        tam[m] = tot[0]
                        ghi_chu[m] = f"các nguồn lệch nhau {cac}; chọn giá trị thỏa cân đối kế toán"
                    else:
                        ghi_chu[m] = f"các nguồn lệch nhau {cac}; không phân định được bằng cân đối, giữ nguồn ưu tiên"
            for m, g in theo_ma.items():
                if m in tam:
                    g_chon = g[(~g["co_loi"]) & (g["gia_tri_chuan"].astype(float) == tam[m])]
                    dong = g_chon.sort_values(["uu_tien", "do_tin_cay"], ascending=[True, False]).iloc[0].copy()
                    if m in ghi_chu:
                        dong["ly_do_sua"] = "; ".join(x for x in (str(dong["ly_do_sua"] or ""), ghi_chu[m]) if x and x != "nan")
                        dong["do_tin_cay"] = min(float(dong["do_tin_cay"]), 0.8 if "chọn giá trị" in ghi_chu[m] else 0.6)
                else:
                    dong = g.sort_values(["uu_tien", "do_tin_cay"], ascending=[True, False]).iloc[0].copy()
                ket_qua.append(dong)
        return pd.DataFrame(ket_qua).drop(columns=["uu_tien"]).reset_index(drop=True)

    @classmethod
    def kiem_tra_can_doi_bctc(cls, df_items: pd.DataFrame, suy_luan: bool = False) -> tuple[list[dict], pd.DataFrame]:
        """Cảnh báo các quy tắc cân đối bị vi phạm. Không sửa số liệu (trừ khi suy_luan=True).

        suy_luan=True: nếu một quy tắc chỉ thiếu đúng một thành phần bắt buộc thì tính nó từ các thành phần còn lại và
        thêm dòng mới, gắn nhãn 'suy luận' với độ tin cậy 0.5. Mặc định tắt vì giá trị suy luận luôn thỏa quy tắc
        dùng để suy ra nó, làm kết quả đối chiếu cân đối thiếu ý nghĩa.
        """
        canh_bao: list[dict] = []
        df = df_items.copy()
        df["ma_so"] = df["ma_so"].astype(str).str.strip()
        dong_moi: list[dict] = []
        hop_le = df[(~df["co_loi"]) & df["gia_tri_chuan"].notna()]

        for (ma_dn, ky, pham_vi, bao_cao), nhom in hop_le.groupby(["ma_dn", "ky", "pham_vi", "bao_cao"]):
            gia_tri = {m: float(v) for m, v in zip(nhom["ma_so"], nhom["gia_tri_chuan"])}
            mau = nhom.iloc[0].to_dict()
            for qt in QUY_TAC.get(bao_cao, []):
                d = cls._du_lieu_quy_tac(qt, gia_tri)
                if d is not None:
                    if abs(d) > DUNG_SAI:
                        canh_bao.append({"ma_dn": ma_dn, "ky": ky, "pham_vi": pham_vi, "bao_cao": bao_cao,
                                         "loi": "Vi phạm " + " ".join(f"{'+' if t[1] > 0 else '-'}{t[0]}" for t in qt)
                                                + f" (lệch {d:,.0f})"})
                    continue
                if not suy_luan:
                    continue
                thieu = [t for t in qt if t[0] not in gia_tri and not (len(t) > 2 and t[2])]
                if len(thieu) != 1:
                    continue
                t_thieu = thieu[0]
                rest = sum(t[1] * gia_tri[t[0]] for t in qt if t[0] in gia_tri)
                v = -rest / t_thieu[1]
                gia_tri[t_thieu[0]] = v
                moi = dict(mau)
                moi.update({"ma_so": t_thieu[0], "ten_chi_tieu": "", "gia_tri_goc": "", "gia_tri_chuan": v,
                            "do_tin_cay": 0.5, "co_loi": False,
                            "ly_do_sua": "suy luận từ đẳng thức kế toán (không đọc được từ báo cáo)"})
                dong_moi.append(moi)
        if dong_moi:
            df = pd.concat([df, pd.DataFrame(dong_moi)], ignore_index=True)
        return canh_bao, df


class StatementParser:
    """Tách dòng BCTC (BS/IS/CF) từ bảng/văn bản từng trang, phân loại trang và dựng financial_items."""

    @classmethod
    def chuan_hoa_van_ban(cls, van_ban: str | None) -> str:
        """Đưa '\\n' dạng chữ (extract bản cũ ghi sai) về xuống dòng thật."""
        return (van_ban or "").replace("\\\\n", "\n").replace("\\n", "\n")

    @classmethod
    def phan_loai_trang(cls, van_ban: str, loai_truoc: str | None, so_dong_ma_so: int, so_trang: int = 0) -> str | None:
        """Xác định trang thuộc BCTC chính (BS, IS, CF) hay Thuyết minh (TM)."""
        van_ban_sach = cls.chuan_hoa_van_ban(van_ban)
        cac_dong = [d.strip() for d in van_ban_sach.splitlines() if d.strip()]
        if not cac_dong:
            return None

        dau = re.sub(r"\s+", " ", VietnameseText.bo_dau("\n".join(cac_dong[:35])).lower())
        toan_van = re.sub(r"\s+", " ", VietnameseText.bo_dau(van_ban_sach).lower())

        # 1. Thuyết minh (mẫu B 09) kiểm tra trước để tránh nhận nhầm
        if (re.search(r"\bb\s*0?9\s*[-–—−]?\s*dn", dau)
                or any(k in dau for k in ["mau so b 09", "mau b 09", "ban thuyet minh", "dac diem hoat dong",
                                          "chinh sach ke toan"])):
            return "TM"

        # 2. Các bảng chính: chấp nhận 'B 01 - DN', 'B01-DN' và tiêu đề đã bỏ dấu
        if (re.search(r"\bb\s*0?1\s*[-–—−]\s*dn", dau)
                or any(k in dau for k in ["mau so b 01", "bang can doi ke toan", "bao cao tinh hinh tai chinh"])):
            return "BS"
        if (re.search(r"\bb\s*0?2\s*[-–—−]\s*dn", dau)
                or any(k in dau for k in ["mau so b 02", "ket qua hoat dong kinh doanh"])):
            return "IS"
        if (re.search(r"\bb\s*0?3\s*[-–—−]\s*dn", dau)
                or any(k in dau for k in ["mau so b 03", "luu chuyen tien te"])):
            return "CF"

        dau_van = toan_van[:1500]
        # Trang BS 'tiếp theo' bị OCR làm méo tiêu đề: nhận qua cụm đặc trưng của phần nguồn vốn
        if "nguon von" in dau_van and ("no phai tra" in dau_van or "von chu so huu" in dau_van
                                       or "tai san ngan han" in dau_van):
            return "BS"
        if "doanh thu ban hang" in dau_van and ("loi nhuan gop" in dau_van or "loi nhuan thuan" in dau_van):
            return "IS"
        if "luu chuyen tien thuan" in dau_van or "luu chuyen tien tu hoat dong" in dau_van:
            return "CF"

        if so_trang > 20 and loai_truoc in LOAI_BAO_CAO:
            return "TM"
        if loai_truoc == "TM":
            return "TM"
        if loai_truoc in LOAI_BAO_CAO:
            if so_dong_ma_so >= 1 and "b 09" not in dau:
                return loai_truoc
            return "TM"
        return None

    @classmethod
    def doc_don_vi(cls, van_ban: str) -> str | None:
        """Tìm đơn vị tiền của báo cáo trong phần đầu hoặc chân trang."""
        cac_dong = cls.chuan_hoa_van_ban(van_ban).splitlines()
        dau = re.sub(r"\s+", " ", VietnameseText.bo_dau("\n".join(cac_dong[:25] + cac_dong[-30:])).lower())
        m = re.search(r"(?:don vi tinh|don vi|dvt)\s*[:\-]?\s*([^\n\)]{0,40})", dau)
        if not m:
            return None
        doan = m.group(1)
        if "trieu" in doan:
            return "trieu_dong"
        if "nghin" in doan or "ngan" in doan:
            return "nghin_dong"
        if re.search(r"\bty\b", doan):
            return "ty_dong"
        if "vnd" in doan or "dong" in doan:
            return "dong"
        return None

    @classmethod
    def _sach_token(cls, tok: str) -> str:
        return tok.strip(".,:;|[]'_=°º*·•~^`´\"“”")

    @classmethod
    def _sach_tien(cls, tok: str) -> str:
        """Bỏ ký tự rác dính đầu/cuối số tiền (ví dụ '§2.625.174.861.333', '12.345.678ã')."""
        t = tok.lstrip(_KY_TU_DAU_RAC)
        return re.sub(r"[^\d)]+$", "", t) if re.search(r"\d", t) else t

    @classmethod
    def _la_tien(cls, tok: str) -> bool:
        return tok in _GACH or bool(_MAU_TIEN.match(cls._sach_tien(tok)))

    @classmethod
    def _la_rac_cuoi(cls, tok: str) -> bool:
        """Token rác cuối dòng (dấu chấm, gạch dưới, ký tự con dấu/OCR...), không chứa chữ số."""
        return tok not in _GACH and not re.search(r"\d", tok) and len(tok) <= 3

    @classmethod
    def _la_rac_dau(cls, tok: str) -> bool:
        """Token rác đứng trước mã số (dấu '|', '-', số thứ tự lạc...)."""
        s = cls._sach_token(tok)
        return len(s) <= 1 or not re.search(r"[A-Za-zÀ-ỹ]{2,}", s) and len(s) <= 2

    @classmethod
    def _la_ten_rac(cls, ten: str) -> bool:
        """Tên chỉ tiêu có phải tiêu đề/chuỗi rác hay không (chỉ loại các mẫu chắc chắn là tiêu đề)."""
        if not ten:
            return True
        ten_u = VietnameseText.bo_dau(ten).upper()
        if "CHIA SE VUOT QUA" in ten_u:
            return True
        if any(r in ten_u for r in ["DN/HN", "MA THUYET", "VND VND", "BANG CAN DOI KE TOAN", "MAU SO B"]):
            return True
        if re.fullmatch(r"[\d\.,\s\(\)\-+%\/\]\[]+", ten):
            return True
        if _MAU_GHI_CHU_V.match(ten.strip()) and len(ten.split()) <= 1:
            return True
        return False

    @classmethod
    def _bo_cong_thuc(cls, ten: str) -> str:
        """Bỏ phần công thức trong tên: '(100 = 110 + 120)', '{30 = 20 + ...}'."""
        ten = re.sub(r"[\(\{][^)}]*[=+][^)}]*[\)\}]", " ", ten)
        return re.sub(r"\s+", " ", ten).strip(" .,;:|-_=")

    @classmethod
    def _gop_nhom_so(cls, dong: str) -> str:
        """Nối các nhóm nghìn bị OCR tách bằng dấu cách: '42.347  .008.961' -> '42.347.008.961'."""
        return re.sub(r"(?<=\d)\s+(?=[.,]\d{3}(?!\d))", "", dong)

    @classmethod
    def _lay_so_cuoi(cls, tok: list[str]) -> tuple[list[str], list[str]]:
        """Bóc tối đa 2 số tiền ở cuối dòng. Trả về (phần còn lại, [số năm nay, số năm trước]).

        - Token rác nằm giữa hai số ('.', '=', '_') được bỏ qua.
        - Dấu '-' đứng giữa hai số thật là nhiễu OCR (không phải ô trống), nên bỏ.
        - Số có ký tự rác dính ở đầu (ví dụ '§2.625...', vốn là một chữ số bị đọc sai) bị đánh dấu '?' để chuan_hoa_so
          coi là lỗi và nguồn khác (cột năm trước của báo cáo năm sau) được dùng thay vì đoán chữ số.
        """
        tok = list(tok)
        so: list[str] = []
        while tok and len(so) < 2:
            if cls._la_rac_cuoi(tok[-1]):
                tok.pop()
            elif cls._la_tien(tok[-1]):
                raw = tok.pop()
                if raw in _GACH:
                    so.insert(0, raw)
                else:
                    gia_tri = cls._sach_tien(raw)
                    so.insert(0, ("?" + gia_tri) if raw[:1] in _KY_TU_DAU_RAC else gia_tri)
            else:
                break
        # [số, '-', số]: dấu gạch giữa là nhiễu, lấy số thật bên trái
        if len(so) == 2 and so[0] in _GACH and tok and tok[-1] not in _GACH and cls._la_tien(tok[-1]):
            so[0] = cls._sach_tien(tok.pop())
        return tok, so

    @classmethod
    def _ma_dau_dong(cls, tok: list[str]):
        """(chỉ số mã, mã) nếu dòng bắt đầu bằng mã số, cho phép tối đa 2 token rác đứng trước."""
        for i0 in range(min(3, len(tok))):
            c = cls._sach_token(tok[i0])
            if _MAU_MA.match(c):
                return (i0, c) if all(cls._la_rac_dau(t) for t in tok[:i0]) else None
            if not cls._la_rac_dau(tok[i0]):
                return None
        return None

    @classmethod
    def _bo_ghi_chu_cuoi(cls, tok: list[str]) -> list[str]:
        tok = list(tok)
        while tok and _MAU_GHI_CHU.match(cls._sach_token(tok[-1])) and len(tok) > 1:
            tok.pop()
        return tok

    @classmethod
    def _co_chu(cls, ten: str) -> bool:
        return bool(re.search(r"[A-Za-zÀ-ỹ]{2,}", ten))

    @classmethod
    def _tach_mot_dong(cls, dong: str) -> dict | None:
        """Tách một dòng OCR thành (mã số, tên, số năm nay, số năm trước) cho cả bố cục A và B."""
        tok, so = cls._lay_so_cuoi(cls._gop_nhom_so(dong).split())
        if len(so) < 2 or not tok:
            return None

        # Bố cục A: mã số ở đầu dòng
        r = cls._ma_dau_dong(tok)
        if r:
            i0, ma = r
            ten = cls._bo_cong_thuc(" ".join(cls._bo_ghi_chu_cuoi(tok[i0 + 1:])))
            if cls._co_chu(ten):
                return {"ma_so": ma, "ten_goc": ten, "so_nay": so[0], "so_truoc": so[1]}

        # Bố cục B: mã số đứng sau tên, trước (ghi chú +) số liệu
        j, dem = len(tok) - 1, 0
        while j >= 0 and dem < 3:
            c = cls._sach_token(tok[j])
            if _MAU_MA.match(c):
                break
            if _MAU_GHI_CHU.match(c) or not re.search(r"[A-Za-z0-9À-ỹ]", tok[j]) or len(c) <= 1:
                j -= 1
                dem += 1
                continue
            j = -1
            break
        if j >= 0:
            ten = cls._bo_cong_thuc(" ".join(tok[:j]))
            ten = re.sub(r"^[^\w\(]+", "", ten).strip()
            return {"ma_so": cls._sach_token(tok[j]), "ten_goc": ten, "so_nay": so[0], "so_truoc": so[1]}

        # Không đọc được mã (OCR hỏng): để ánh xạ theo tên
        ten = re.sub(r"^[^\w\(]+", "", cls._bo_cong_thuc(" ".join(cls._bo_ghi_chu_cuoi(tok)))).strip()
        if len(re.findall(r"[A-Za-zÀ-ỹ]", ten)) >= 10:
            return {"ma_so": "", "ten_goc": ten, "so_nay": so[0], "so_truoc": so[1]}
        return None

    @classmethod
    def _tach_dong_tu_bang(cls, cac_bang: list) -> list[dict]:
        """Tách các dòng báo cáo từ bảng thô (trang PDF có lớp chữ)."""
        ket_qua = []
        for bang in cac_bang or []:
            for hang in bang:
                vi_tri = next((i for i, o in enumerate(hang[:4]) if re.match(r"^\d{2,3}[a-b]?$", str(o).strip())), None)
                if vi_tri is None:
                    continue
                ten = " ".join(o for o in hang[:vi_tri] if o).strip()
                if cls._la_ten_rac(ten):
                    continue
                so = [o for o in hang[vi_tri + 1:] if o and NumberNormalizer.la_token_so(str(o))]
                if not so:
                    continue
                nay, truoc = (so[-2], so[-1]) if len(so) >= 2 else (so[0], None)
                ket_qua.append({"ma_so": str(hang[vi_tri]).strip(), "ten_goc": ten, "so_nay": nay, "so_truoc": truoc})
        return ket_qua

    @classmethod
    def _tach_dong_tu_van_ban(cls, van_ban: str) -> list[dict]:
        """Tách các dòng báo cáo từ văn bản OCR.

        Dòng tiêu đề không có hai số tiền nên tự bị loại. Tên chỉ tiêu bị ngắt dòng ở bố cục A (mã + tên ở dòng
        trên, số liệu ở dòng dưới) được ghép lại.
        """
        ket_qua = []
        cac_dong = [d.strip() for d in cls.chuan_hoa_van_ban(van_ban).splitlines() if d.strip()]
        i = 0
        while i < len(cac_dong):
            kq = cls._tach_mot_dong(cac_dong[i])
            if kq is not None:
                i += 1
            else:
                tok = cls._gop_nhom_so(cac_dong[i]).split()
                r = cls._ma_dau_dong(tok)
                if r and i + 1 < len(cac_dong):
                    phan_con_lai, so = cls._lay_so_cuoi(cls._gop_nhom_so(cac_dong[i + 1]).split())
                    if len(so) == 2 and cls._ma_dau_dong(phan_con_lai) is None:
                        ten = cls._bo_cong_thuc(" ".join(tok[r[0] + 1:] + cls._bo_ghi_chu_cuoi(phan_con_lai)))
                        if cls._co_chu(ten):
                            kq = {"ma_so": r[1], "ten_goc": ten, "so_nay": so[0], "so_truoc": so[1]}
                            i += 1
                i += 1
            if kq is None:
                continue
            if kq["ten_goc"] and cls._la_ten_rac(kq["ten_goc"]):
                continue
            ket_qua.append(kq)
        return ket_qua

    @classmethod
    def tach_dong_bao_cao(cls, trang: dict) -> list[dict]:
        tu_bang = cls._tach_dong_tu_bang(trang.get("bang_tho") or [])
        if len(tu_bang) >= 3:
            return tu_bang
        tu_van_ban = cls._tach_dong_tu_van_ban(trang.get("van_ban") or "")
        return tu_van_ban if len(tu_van_ban) > len(tu_bang) else tu_bang

    @classmethod
    def phan_loai_cac_trang(cls, cac_trang: list[dict]) -> list[tuple[dict, str | None, list[dict]]]:
        ket_qua = []
        sap_xep = sorted(cac_trang, key=lambda t: (t["tep"], t["trang"]))
        tep_hien_tai, loai_truoc = None, None
        da_thay_cf, da_het_bctc = False, False
        for trang in sap_xep:
            if trang["tep"] != tep_hien_tai:
                tep_hien_tai, loai_truoc = trang["tep"], None
                da_thay_cf, da_het_bctc = False, False
            cac_dong = cls.tach_dong_bao_cao(trang)
            so_trang = trang.get("trang", 0)
            loai = cls.phan_loai_trang(trang.get("van_ban", ""), loai_truoc, len(cac_dong), so_trang)
            # Thứ tự cố định BS -> IS -> CF -> thuyết minh: đã gặp thuyết minh sau CF thì mọi trang sau là thuyết minh
            # (tránh bảng vốn chủ sở hữu/thuế trong thuyết minh bị nhận nhầm là BS/IS).
            if da_het_bctc or so_trang > 30:
                loai = "TM"
            if loai == "CF":
                da_thay_cf = True
            elif loai == "TM" and da_thay_cf:
                da_het_bctc = True
            ket_qua.append((trang, loai, cac_dong if loai in LOAI_BAO_CAO else []))
            if loai is not None:
                loai_truoc = loai
        return ket_qua

    @classmethod
    def tao_financial_items(cls, cac_trang: list[dict], mapping: dict) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
        hang: list[dict] = []
        don_vi_theo_tep: dict[str, str] = {}
        chua_anh_xa: list[dict] = []

        for trang, loai, cac_dong in cls.phan_loai_cac_trang(cac_trang):
            if loai not in LOAI_BAO_CAO:
                continue
            tep = trang["tep"]
            don_vi_moi = cls.doc_don_vi(trang.get("van_ban", ""))
            if don_vi_moi:
                don_vi_theo_tep[tep] = don_vi_moi
            don_vi = don_vi_theo_tep.get(tep, "dong")
            ky = str(trang["ky"])
            ky_truoc = str(int(ky) - 1) if ky.isdigit() else ""
            tin_cay_ocr = trang.get("do_tin_cay_ocr")
            nam_tep = re.search(r"20\d{2}", tep)

            dem_ma: dict[tuple, int] = {}
            for d in cac_dong:
                anh_xa = NameMatcher.tra_cuu_mapping(mapping, loai, d["ma_so"], d["ten_goc"])
                if anh_xa["cach_khop"] == "khong_khop":
                    chua_anh_xa.append({"tep": tep, "trang": trang["trang"], "bao_cao": loai, "ma_so": d["ma_so"],
                                        "ten_goc": d["ten_goc"]})
                    continue
                ma_so_chuan = str(anh_xa.get("ma_so") or d["ma_so"]).strip()
                if ma_so_chuan.isdigit() and len(ma_so_chuan) == 1:
                    ma_so_chuan = ma_so_chuan.zfill(2)
                # Một số báo cáo (VNM, lưu chuyển tiền tệ) dùng trùng mã số cho nhiều dòng (02, 05, 36...):
                # đánh số thứ tự theo vị trí trong trang để ba nguồn trích vẫn khớp nhau
                thu_tu = dem_ma.get((loai, ma_so_chuan), 0) + 1
                dem_ma[(loai, ma_so_chuan)] = thu_tu
                ten_chi_tieu = anh_xa["ten_chuan"] if thu_tu == 1 else f"{anh_xa['ten_chuan']} #{thu_tu}"

                for ky_dung, so_goc in ((ky, d["so_nay"]), (ky_truoc, d["so_truoc"])):
                    if so_goc is None or not ky_dung:
                        continue
                    kq = NumberNormalizer.chuan_hoa(so_goc)
                    ly_do = [x for x in (kq.ly_do, anh_xa["ghi_chu"]) if x]
                    gia_tri = kq.gia_tri
                    # BCTC tính bằng đồng nên không có phần thập phân; chuỗi bị 'gộp' hoặc ra số lẻ là OCR hỏng:
                    # coi là lỗi (thiếu) thay vì bịa ra một con số sai.
                    if isinstance(gia_tri, float) and not float(gia_tri).is_integer():
                        ly_do.append("số thập phân bất thường trong BCTC tính bằng đồng, coi là lỗi OCR")
                        gia_tri = None
                    elif "gộp chuỗi số" in kq.ly_do:
                        ly_do.append("chuỗi số bị OCR dính dấu, không tin cậy nên không dùng")
                        gia_tri = None
                    tin_cay = min(kq.do_tin_cay if gia_tri is not None else 0.0, anh_xa["do_tin_cay"])
                    if tin_cay_ocr is not None:
                        tin_cay = min(tin_cay, float(tin_cay_ocr))
                    hang.append({
                        "ma_dn": trang["ma_dn"], "ky": ky_dung, "pham_vi": trang["pham_vi"], "bao_cao": loai,
                        "ma_so": ma_so_chuan, "ten_chi_tieu": ten_chi_tieu, "gia_tri_goc": so_goc,
                        "gia_tri_chuan": gia_tri, "don_vi": don_vi, "tep": tep, "trang": trang["trang"],
                        "do_tin_cay": round(tin_cay, 3), "co_loi": gia_tri is None,
                        "ly_do_sua": "; ".join(ly_do),
                        "uu_tien": 0 if nam_tep and nam_tep.group(0) == ky_dung else 1,
                    })

        tat_ca = pd.DataFrame(hang, columns=COT_FINANCIAL_ITEMS + ["uu_tien"])
        items = BalanceInferrer.chon_ung_vien(tat_ca)[COT_FINANCIAL_ITEMS].reset_index(drop=True)
        nhat_ky = items[items["ly_do_sua"] != ""][
            ["tep", "trang", "bao_cao", "ma_so", "gia_tri_goc", "gia_tri_chuan", "do_tin_cay", "ly_do_sua"]
        ].copy()
        return items, nhat_ky, pd.DataFrame(chua_anh_xa, columns=["tep", "trang", "bao_cao", "ma_so", "ten_goc"])


class NoteChunker:
    """Cắt phần thuyết minh thành các chunk sạch theo tiêu đề (đầu vào cho RAG)."""

    @classmethod
    def muc_do_tieu_de(cls, dong: str) -> int:
        """Nhận dạng dòng tiêu đề của thuyết minh. Trả về 1 (tiêu đề lớn, chữ in hoa), 2 (tiêu đề nhỏ) hoặc 0 (không phải)."""
        d = dong.strip()
        m = MAU_TIEU_DE_TM.match(d)
        if not m or NumberNormalizer.la_token_so(d.split()[-1]):
            return 0
        ten = m["ten"]
        chu_cai = [c for c in ten if c.isalpha()]
        if len(chu_cai) < 0.5 * len(ten.replace(" ", "")):
            return 0
        ti_le_hoa = sum(c.isupper() for c in chu_cai) / max(1, len(chu_cai))
        return 1 if ti_le_hoa >= 0.7 else 2

    @classmethod
    def _bo_dau_trang(cls, cac_trang_tm: list[dict]) -> set[str]:
        """Tìm các dòng đầu/cuối trang lặp lại ở >= 50% số trang (tên công ty, số trang...) để loại khỏi chunk."""
        if len(cac_trang_tm) < 4:
            return set()
        dem: dict[str, int] = {}
        for t in cac_trang_tm:
            for d in {x.strip() for x in StatementParser.chuan_hoa_van_ban(t["van_ban"]).splitlines() if x.strip()}:
                dem[d] = dem.get(d, 0) + 1
        nguong = 0.5 * len(cac_trang_tm)
        return {d for d, so in dem.items() if so >= nguong and len(d) < 100}

    @classmethod
    def _tach_chunk_dai(cls, van_ban: str) -> list[str]:
        """Tách một đoạn dài hơn CHUNK_TOI_DA thành nhiều phần, cắt ở ranh giới dòng."""
        if len(van_ban) <= CHUNK_TOI_DA:
            return [van_ban]
        cac_phan, hien_tai = [], ""
        for dong in van_ban.split("\n"):
            if hien_tai and len(hien_tai) + len(dong) + 1 > CHUNK_TOI_DA:
                cac_phan.append(hien_tai)
                hien_tai = ""
            hien_tai = f"{hien_tai}\n{dong}" if hien_tai else dong
        if hien_tai:
            cac_phan.append(hien_tai)
        return cac_phan

    @classmethod
    def cat_thuyet_minh(cls, cac_trang: list[dict]) -> list[dict]:
        """Cắt phần thuyết minh thành các chunk theo tiêu đề (không cắt cứng theo độ dài).

        - Chuyển văn bản về Unicode NFC, bỏ dòng đầu/cuối trang lặp và số trang đứng riêng.
        - Tiêu đề lớn (số + chữ in hoa) luôn mở chunk mới; tiêu đề nhỏ chỉ mở chunk mới khi chunk hiện tại đã dài.
        - Chunk quá dài được tách tiếp ở ranh giới dòng, tên mục thêm "(tiếp)".
        Mỗi chunk có đủ trang bắt đầu/kết thúc và tên tệp để truy ngược nguồn.
        """
        chunks: list[dict] = []
        theo_tep: dict[str, list[dict]] = {}
        for trang, loai, _ in StatementParser.phan_loai_cac_trang(cac_trang):
            if loai == "TM":
                theo_tep.setdefault(trang["tep"], []).append(trang)

        for tep, cac_trang_tm in theo_tep.items():
            dau_cuoi = cls._bo_dau_trang(cac_trang_tm)
            mau = cac_trang_tm[0]
            thu_tu = 0
            hien_tai: dict | None = None

            def dong_chunk(muc: str, bd: int, kt: int, dong_van_ban: list[str]) -> None:
                """Đóng một chunk: tách nếu quá dài, bỏ nếu quá ngắn rồi thêm vào danh sách kết quả."""
                nonlocal thu_tu
                noi_dung = "\n".join(dong_van_ban).strip()
                if len(noi_dung) < 40:
                    return
                for i, phan in enumerate(cls._tach_chunk_dai(noi_dung)):
                    thu_tu += 1
                    chunks.append({
                        "chunk_id": f"{mau['ma_dn']}-{mau['ky']}-{mau['pham_vi']}-{thu_tu:04d}",
                        "ma_dn": mau["ma_dn"], "ky": mau["ky"],
                        "muc_thuyet_minh": muc if i == 0 else f"{muc} (tiếp)",
                        "trang_bat_dau": bd, "trang_ket_thuc": kt, "tep": tep, "van_ban": phan,
                    })

            for trang in cac_trang_tm:
                for dong in StatementParser.chuan_hoa_van_ban(trang["van_ban"]).splitlines():
                    dong = unicodedata.normalize("NFC", dong).strip()
                    if not dong or dong in dau_cuoi or re.fullmatch(r"(?:trang\s*)?\d{1,3}", VietnameseText.bo_dau(dong)):
                        continue
                    muc = cls.muc_do_tieu_de(dong)
                    do_dai = len("\n".join(hien_tai["dong"])) if hien_tai else 0
                    mo_moi = hien_tai is None or muc == 1 or (muc == 2 and do_dai >= CHUNK_NGUONG_TACH_CAP_2)
                    if mo_moi:
                        if hien_tai:
                            dong_chunk(hien_tai["muc"], hien_tai["bd"], hien_tai["kt"], hien_tai["dong"])
                        hien_tai = {"muc": dong if muc else "Mở đầu", "bd": trang["trang"], "kt": trang["trang"],
                                    "dong": [dong]}
                    else:
                        hien_tai["dong"].append(dong)
                        hien_tai["kt"] = trang["trang"]
            if hien_tai:
                dong_chunk(hien_tai["muc"], hien_tai["bd"], hien_tai["kt"], hien_tai["dong"])
        return chunks


class MappingStore:
    """Đọc/ghi từ điển ánh xạ chỉ tiêu (config/vas_mapping.json)."""

    @staticmethod
    def mac_dinh() -> dict:
        return {"phien_ban": "3.0", "chi_tieu": {}}

    @staticmethod
    def ghi(duong_dan: Path, mapping: dict) -> None:
        duong_dan = Path(duong_dan)
        duong_dan.parent.mkdir(parents=True, exist_ok=True)
        duong_dan.write_text(json.dumps(mapping, ensure_ascii=False, indent=2), encoding="utf-8")

    @classmethod
    def nap(cls, duong_dan: Path | None) -> dict:
        if duong_dan and Path(duong_dan).exists():
            return json.loads(Path(duong_dan).read_text(encoding="utf-8"))
        log.warning("Chưa có %s, dùng từ điển mặc định", duong_dan)
        return cls.mac_dinh()


class LineItemMapper:
    """Từ điển đã nạp + bộ so khớp: đóng gói dữ liệu (mapping) cùng thao tác tra cứu."""

    def __init__(self, mapping: dict | None = None) -> None:
        self._mapping = mapping if mapping is not None else MappingStore.mac_dinh()

    @classmethod
    def tu_tep(cls, duong_dan: Path | None = None) -> "LineItemMapper":
        return cls(MappingStore.nap(duong_dan or MAPPING_PATH))

    @property
    def mapping(self) -> dict:
        return self._mapping

    def tra_cuu(self, loai: str, ma_so: str, ten_goc: str) -> dict:
        return NameMatcher.tra_cuu_mapping(self._mapping, loai, ma_so, ten_goc)


class CleanStep(PipelineStep):
    """pages.jsonl -> financial_items.csv + chunks.jsonl (+ nhật ký sửa số, dòng chưa ánh xạ, lỗi cân đối)."""

    ten_buoc = "clean"

    def execute(self, duong_pages: Path | None = None, duong_mapping: Path | None = None,
                thu_muc_ra: Path | None = None, suy_luan: bool = True, **_) -> dict:
        cac_trang = TableIO.doc_jsonl(Path(duong_pages or INTERIM_DIR / "pages.jsonl"))
        mapper = LineItemMapper.tu_tep(duong_mapping)
        items, _nhat_ky, chua_anh_xa = StatementParser.tao_financial_items(cac_trang, mapper.mapping)
        chunks = NoteChunker.cat_thuyet_minh(cac_trang)

        # suy_luan=True: bù các chỉ tiêu bị thiếu từ đẳng thức kế toán (gắn nhãn 'suy luận', độ tin cậy 0.5)
        loi_can_doi, items = BalanceInferrer.kiem_tra_can_doi_bctc(items, suy_luan=suy_luan)
        df_loi = pd.DataFrame(loi_can_doi, columns=["ma_dn", "ky", "pham_vi", "bao_cao", "loi"])
        nhat_ky = items[items["ly_do_sua"].fillna("") != ""][
            ["tep", "trang", "bao_cao", "ma_so", "gia_tri_goc", "gia_tri_chuan", "do_tin_cay", "ly_do_sua"]].copy()

        ra = Path(thu_muc_ra or PROCESSED_DIR)
        TableIO.ghi_csv(ra / "financial_items.csv", items, COT_FINANCIAL_ITEMS)
        TableIO.ghi_csv(ra / "ocr_fix_log.csv", nhat_ky)
        TableIO.ghi_csv(ra / "chua_anh_xa.csv", chua_anh_xa)
        TableIO.ghi_csv(ra / "loi_can_doi_bctc.csv", df_loi)
        TableIO.ghi_jsonl(ra / "chunks.jsonl", chunks)
        return {"so_dong_items": len(items), "so_loi": int(items["co_loi"].sum()) if len(items) else 0,
                "so_dong_sua": len(nhat_ky), "so_chua_anh_xa": len(chua_anh_xa),
                "so_loi_can_doi": len(loi_can_doi), "so_chunk": len(chunks)}
