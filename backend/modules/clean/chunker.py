# -*- coding: utf-8 -*-
"""
Cắt phần thuyết minh thành các chunk sạch theo tiêu đề (để làm RAG).

  Input : data/interim/pages.jsonl
  Output: data/processed/chunks.jsonl
"""
from __future__ import annotations

import re
import unicodedata

from core.config import CHUNK_NGUONG_TACH_CAP_2, CHUNK_TOI_DA
from core.utils import bo_dau
from modules.clean.bao_cao import chuan_hoa_van_ban, phan_loai_cac_trang
from modules.clean.chuan_hoa_so import la_token_so

# ---- B5. Cắt thuyết minh thành chunk ----------------------------------------

MAU_TIEU_DE_TM = re.compile(r"^(?:[IVX]{1,4}\.|\d{1,2}(?:\.\d{1,2}){0,2}\.?)\s+(?P<ten>\S.{2,110})$")


def muc_do_tieu_de(dong: str) -> int:
    """Nhận dạng dòng tiêu đề của thuyết minh. Trả về 1 (tiêu đề lớn, chữ in hoa), 2 (tiêu đề nhỏ) hoặc 0 (không phải)."""
    d = dong.strip()
    m = MAU_TIEU_DE_TM.match(d)
    if not m or la_token_so(d.split()[-1]):
        return 0
    ten = m["ten"]
    chu_cai = [c for c in ten if c.isalpha()]
    if len(chu_cai) < 0.5 * len(ten.replace(" ", "")):
        return 0
    ti_le_hoa = sum(c.isupper() for c in chu_cai) / max(1, len(chu_cai))
    return 1 if ti_le_hoa >= 0.7 else 2


def _bo_dau_trang(cac_trang_tm: list[dict]) -> set[str]:
    """Tìm các dòng đầu/cuối trang lặp lại ở >= 50% số trang (tên công ty, số trang...) để loại khỏi chunk."""
    if len(cac_trang_tm) < 4:
        return set()
    dem: dict[str, int] = {}
    for t in cac_trang_tm:
        for d in {x.strip() for x in chuan_hoa_van_ban(t["van_ban"]).splitlines() if x.strip()}:
            dem[d] = dem.get(d, 0) + 1
    nguong = 0.5 * len(cac_trang_tm)
    return {d for d, so in dem.items() if so >= nguong and len(d) < 100}


def _tach_chunk_dai(van_ban: str) -> list[str]:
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


def cat_thuyet_minh(cac_trang: list[dict]) -> list[dict]:
    """Cắt phần thuyết minh thành các chunk theo tiêu đề (không cắt cứng theo độ dài).

    - Chuyển văn bản về Unicode NFC, bỏ dòng đầu/cuối trang lặp và số trang đứng riêng.
    - Tiêu đề lớn (số + chữ in hoa) luôn mở chunk mới; tiêu đề nhỏ chỉ mở chunk mới khi chunk hiện tại đã dài.
    - Chunk quá dài được tách tiếp ở ranh giới dòng, tên mục thêm "(tiếp)".
    Mỗi chunk có đủ trang bắt đầu/kết thúc và tên tệp để truy ngược nguồn.
    """
    chunks: list[dict] = []
    theo_tep: dict[str, list[dict]] = {}
    for trang, loai, _ in phan_loai_cac_trang(cac_trang):
        if loai == "TM":
            theo_tep.setdefault(trang["tep"], []).append(trang)

    for tep, cac_trang_tm in theo_tep.items():
        dau_cuoi = _bo_dau_trang(cac_trang_tm)
        mau = cac_trang_tm[0]
        thu_tu = 0
        hien_tai: dict | None = None

        def dong_chunk(muc: str, bd: int, kt: int, dong_van_ban: list[str]) -> None:
            """Đóng một chunk: tách nếu quá dài, bỏ nếu quá ngắn rồi thêm vào danh sách kết quả."""
            nonlocal thu_tu
            noi_dung = "\n".join(dong_van_ban).strip()
            if len(noi_dung) < 40:
                return
            for i, phan in enumerate(_tach_chunk_dai(noi_dung)):
                thu_tu += 1
                chunks.append({
                    "chunk_id": f"{mau['ma_dn']}-{mau['ky']}-{mau['pham_vi']}-{thu_tu:04d}",
                    "ma_dn": mau["ma_dn"], "ky": mau["ky"],
                    "muc_thuyet_minh": muc if i == 0 else f"{muc} (tiếp)",
                    "trang_bat_dau": bd, "trang_ket_thuc": kt, "tep": tep, "van_ban": phan,
                })

        for trang in cac_trang_tm:
            for dong in chuan_hoa_van_ban(trang["van_ban"]).splitlines():
                dong = unicodedata.normalize("NFC", dong).strip()
                if not dong or dong in dau_cuoi or re.fullmatch(r"(?:trang\s*)?\d{1,3}", bo_dau(dong)):
                    continue
                muc = muc_do_tieu_de(dong)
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
