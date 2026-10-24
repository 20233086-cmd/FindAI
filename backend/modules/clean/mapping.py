"""
Ánh xạ chỉ tiêu theo vas_mapping.json với Fuzzy Matching.
"""
from __future__ import annotations

import json
import unicodedata
import re
from difflib import SequenceMatcher
from pathlib import Path

from core.utils import bo_dau, log

try:
    from rapidfuzz import fuzz
    HAS_RAPIDFUZZ = True
except ImportError:
    HAS_RAPIDFUZZ = False


def tao_mapping_mac_dinh() -> dict:
    return {
        "phien_ban": "3.0",
        "chi_tieu": {}
    }


def ghi_mapping(duong_dan: Path, mapping: dict) -> None:
    duong_dan.parent.mkdir(parents=True, exist_ok=True)
    duong_dan.write_text(json.dumps(mapping, ensure_ascii=False, indent=2), encoding="utf-8")


def nap_mapping(duong_dan: Path) -> dict:
    if duong_dan and Path(duong_dan).exists():
        return json.loads(Path(duong_dan).read_text(encoding="utf-8"))
    log.warning("Chưa có %s, dùng từ điển mặc định", duong_dan)
    return tao_mapping_mac_dinh()


def _chuan_hoa_ten(ten: str) -> str:
    if not ten:
        return ""
    s = ten.lower()
    s = unicodedata.normalize('NFD', s)
    s = re.sub(r'[\u0300-\u036f]', '', s).replace('đ', 'd')
    for _ in range(2):
        s = re.sub(r"^(?:[ivxabcd]{1,4}|\d{1,2})\s*[\.\-\)]\s*", "", s)
    s = re.sub(r"\([^)]*\)", " ", s)
    return re.sub(r"[^a-z0-9 ]+", " ", s).strip()


def do_tuong_dong_ten(a: str, b: str) -> float:
    ca, cb = _chuan_hoa_ten(a), _chuan_hoa_ten(b)
    if not ca or not cb:
        return 0.0
    if HAS_RAPIDFUZZ:
        return fuzz.token_sort_ratio(ca, cb) / 100.0
    return SequenceMatcher(None, ca, cb).ratio()


def tra_cuu_mapping(mapping: dict, loai: str, ma_so: str, ten_goc: str) -> dict:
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
        max_sim = max((do_tuong_dong_ten(ten_goc, t) for t in danh_sach_ten), default=1.0) if ten_goc else 1.0
        
        if max_sim < 0.35:
            ung_vien = {}
            for m2 in cac_chi_tieu.values():
                if m2.get("bao_cao") != loai or m2 is muc:
                    continue
                d = max((do_tuong_dong_ten(ten_goc, t) for t in [m2.get("ten_chuan", "")] + m2.get("ten_bien_the", [])),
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
            d = do_tuong_dong_ten(ten_goc, t)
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
