"""Chạy trọn bước clean BCTC."""
from __future__ import annotations

from pathlib import Path
import pandas as pd

from core.schema import COT_FINANCIAL_ITEMS
from core.utils import doc_jsonl, ghi_csv, ghi_jsonl
from modules.clean.bao_cao import tao_financial_items
from modules.clean.chunker import cat_thuyet_minh
from modules.clean.mapping import nap_mapping
from modules.clean.kiem_tra_logic import kiem_tra_can_doi_bctc


def chay_clean(duong_pages: Path, duong_mapping: Path, thu_muc_ra: Path, suy_luan: bool = True) -> dict:
    cac_trang = doc_jsonl(duong_pages)
    mapping = nap_mapping(duong_mapping)
    items, nhat_ky, chua_anh_xa = tao_financial_items(cac_trang, mapping)
    chunks = cat_thuyet_minh(cac_trang)

    # Bật suy_luan=True để tự động bù các chỉ tiêu bị thiếu từ công thức kế toán
    danh_sach_loi_can_doi, items = kiem_tra_can_doi_bctc(items, suy_luan=suy_luan)
    df_loi_can_doi = pd.DataFrame(danh_sach_loi_can_doi, columns=["ma_dn", "ky", "pham_vi", "bao_cao", "loi"])

    nhat_ky = items[items["ly_do_sua"].fillna("") != ""][
        ["tep", "trang", "bao_cao", "ma_so", "gia_tri_goc", "gia_tri_chuan", "do_tin_cay", "ly_do_sua"]
    ].copy()

    thu_muc_ra = Path(thu_muc_ra)
    ghi_csv(thu_muc_ra / "financial_items.csv", items, COT_FINANCIAL_ITEMS)
    ghi_csv(thu_muc_ra / "ocr_fix_log.csv", nhat_ky)
    ghi_csv(thu_muc_ra / "chua_anh_xa.csv", chua_anh_xa)
    ghi_csv(thu_muc_ra / "loi_can_doi_bctc.csv", df_loi_can_doi)
    ghi_jsonl(thu_muc_ra / "chunks.jsonl", chunks)

    return {
        "so_dong_items": len(items),
        "so_loi": int(items["co_loi"].sum()) if len(items) else 0,
        "so_dong_sua": len(nhat_ky),
        "so_chua_anh_xa": len(chua_anh_xa),
        "so_loi_can_doi": len(danh_sach_loi_can_doi),
        "so_chunk": len(chunks),
    }
