"""Sửa lỗi OCR và chuẩn hóa chuỗi số trong BCTC."""
from __future__ import annotations

import re
from dataclasses import dataclass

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


def la_token_so(chuoi: str) -> bool:
    """Chuỗi có giống một con số trong BCTC không (kể cả dấu gạch '-' nghĩa là 0)."""
    s = (chuoi or "").strip()
    if s in KY_TU_GACH:
        return True
    return bool(MAU_TOKEN_SO.match(s)) and bool(re.search(r"\d", s))


def _nhom_hop_le(cac_phan: list[str]) -> bool:
    """Kiểm tra cách nhóm hàng nghìn: nhóm đầu 1-4 chữ số, các nhóm sau từ 3-4 chữ số."""
    if not cac_phan or not cac_phan[0].isdigit():
        return False
    return (1 <= len(cac_phan[0]) <= 4 
            and all(3 <= len(p) <= 4 and p.isdigit() for p in cac_phan[1:] if p))


def chuan_hoa_so(chuoi: str | None) -> KetQuaSo:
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
    if s.startswith("(") and s.endswith(")") and s.count(".") == 1 and len(s.split(".")[1]) > 3:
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
                if _nhom_hop_le(cac_phan):
                    gia_tri = int("".join(cac_phan))
                    ly_do.append("dấu phân cách lẫn lộn, coi tất cả là phân cách hàng nghìn")
                    do_tin_cay = min(do_tin_cay, 0.6)
        else:
            cac_phan = s.split(dau_cuoi)
            if len(cac_phan) >= 3:
                if _nhom_hop_le(cac_phan):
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
