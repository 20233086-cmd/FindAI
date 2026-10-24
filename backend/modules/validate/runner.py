"""Chạy trọn bước validate."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from core.schema import COT_CO_CAN_DOI, COT_RATIOS
from core.utils import doc_jsonl, ghi_csv, log
from modules.validate.can_doi import kiem_tra_can_doi, kiem_tra_dau_ky_cuoi_ky_truoc
from modules.validate.chi_so import tinh_chi_so
from modules.validate.do_chinh_xac import doc_dap_an, ghi_bao_cao_do_chinh_xac, so_sanh_voi_dap_an
from modules.validate.tra_cuu import doc_items

def chay_validate(duong_items: Path, thu_muc_ra: Path, duong_dap_an: Path | None = None,
                  duong_pages: Path | None = None) -> dict:
    """Chạy toàn bộ bước kiểm tra: co_can_doi.csv, ratios.csv và (nếu có đáp án chuẩn) bao_cao_do_chinh_xac.xlsx."""
    items = doc_items(duong_items)
    thu_muc_ra = Path(thu_muc_ra)
    can_doi = pd.concat([kiem_tra_can_doi(items), kiem_tra_dau_ky_cuoi_ky_truoc(items)], ignore_index=True)
    ghi_csv(thu_muc_ra / "co_can_doi.csv", can_doi, COT_CO_CAN_DOI)
    chi_so = tinh_chi_so(items)
    ghi_csv(thu_muc_ra / "ratios.csv", chi_so, COT_RATIOS)
    thong_ke = {"so_quy_tac": len(can_doi), "so_lech": int((can_doi["ket_qua"] == "lech").sum()),
                "so_thieu": int((can_doi["ket_qua"] == "thieu_du_lieu").sum()), "so_chi_so": len(chi_so)}
    if duong_dap_an and Path(duong_dap_an).exists():
        cac_trang = doc_jsonl(duong_pages) if duong_pages and Path(duong_pages).exists() else None
        ket_qua = so_sanh_voi_dap_an(items, doc_dap_an(duong_dap_an), cac_trang)
        ghi_bao_cao_do_chinh_xac(thu_muc_ra / "bao_cao_do_chinh_xac.xlsx", ket_qua)
        thong_ke["so_dong_dap_an"] = len(ket_qua["chi_tiet"])
        thong_ke["so_khop"] = int((ket_qua["chi_tiet"]["ket_qua"] == "khop").sum())
    else:
        log.warning("Chưa có đáp án chuẩn, bỏ qua bao_cao_do_chinh_xac.xlsx")
    return thong_ke
