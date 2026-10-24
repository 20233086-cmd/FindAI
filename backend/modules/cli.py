"""
Dòng lệnh chạy pipeline xử lý dữ liệu BCTC (giai đoạn 1).

Chạy từ thư mục backend/:
  python cli.py tao-mapping
  python cli.py extract
  python cli.py clean
  python cli.py validate --dap-an ../data/ground_truth/FPT_GroundTruth.xlsx
  python cli.py chay-het --dap-an ../data/ground_truth/FPT_GroundTruth.xlsx
  python cli.py tao-mau-dap-an --ma-dn FPT --ky 2023 2024 2025
  python cli.py lay-mau --dap-an ../data/ground_truth/FPT_GroundTruth.xlsx
Mọi đường dẫn mặc định lấy từ core/config.py.
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from core.config import DANH_MUC_PATH, GROUND_TRUTH_DIR, INTERIM_DIR, MAPPING_PATH, PROCESSED_DIR, RAW_DIR
from core.utils import log
from modules.clean.mapping import ghi_mapping, nap_mapping, tao_mapping_mac_dinh
from modules.clean.runner import chay_clean
from modules.extract.extractor import trich_xuat_thu_muc
from modules.validate.do_chinh_xac import chon_mau_kiem_tra_cheo, doc_dap_an, tao_mau_dap_an
from modules.validate.runner import chay_validate


def _tao_parser() -> argparse.ArgumentParser:
    """Dựng bộ đọc tham số dòng lệnh cho các lệnh: tao-mapping, extract, clean, validate, chay-het, tao-mau-dap-an, lay-mau."""
    p = argparse.ArgumentParser(description="Pipeline xử lý dữ liệu BCTC cho FinAI (giai đoạn 1)")
    sub = p.add_subparsers(dest="lenh", required=True)
    mac_dinh = {"raw": str(RAW_DIR), "interim": str(INTERIM_DIR), "processed": str(PROCESSED_DIR),
                "mapping": str(MAPPING_PATH), "danh_muc": str(DANH_MUC_PATH)}

    sp = sub.add_parser("tao-mapping", help="Tạo vas_mapping.json mặc định để chỉnh sửa")
    sp.add_argument("--mapping", default=mac_dinh["mapping"])
    sp.add_argument("--ghi-de", action="store_true", help="Cho phép ghi đè tệp đã có")

    sp = sub.add_parser("extract", help="Bước 1: PDF -> pages.jsonl")
    sp.add_argument("--raw", default=mac_dinh["raw"])
    sp.add_argument("--out", default=mac_dinh["interim"])
    sp.add_argument("--danh-muc", default=mac_dinh["danh_muc"])

    sp = sub.add_parser("clean", help="Bước 2: pages.jsonl -> financial_items.csv, chunks.jsonl")
    sp.add_argument("--pages", default=f"{mac_dinh['interim']}/pages.jsonl")
    sp.add_argument("--mapping", default=mac_dinh["mapping"])
    sp.add_argument("--out", default=mac_dinh["processed"])

    sp = sub.add_parser("validate", help="Bước 3: kiểm tra cân đối, chỉ số, độ chính xác")
    sp.add_argument("--items", default=f"{mac_dinh['processed']}/financial_items.csv")
    sp.add_argument("--out", default=mac_dinh["processed"])
    sp.add_argument("--dap-an", default=None)
    sp.add_argument("--pages", default=f"{mac_dinh['interim']}/pages.jsonl")

    sp = sub.add_parser("chay-het", help="Chạy lần lượt extract, clean, validate")
    sp.add_argument("--raw", default=mac_dinh["raw"])
    sp.add_argument("--interim", default=mac_dinh["interim"])
    sp.add_argument("--out", default=mac_dinh["processed"])
    sp.add_argument("--mapping", default=mac_dinh["mapping"])
    sp.add_argument("--danh-muc", default=mac_dinh["danh_muc"])
    sp.add_argument("--dap-an", default=None)

    sp = sub.add_parser("tao-mau-dap-an", help="Tạo bảng Excel trống để nhập đáp án chuẩn")
    sp.add_argument("--ma-dn", required=True)
    sp.add_argument("--ky", nargs="+", required=True)
    sp.add_argument("--pham-vi", default="hop_nhat", choices=["hop_nhat", "rieng_le"])
    sp.add_argument("--mapping", default=mac_dinh["mapping"])
    sp.add_argument("--out", default=str(GROUND_TRUTH_DIR / "FPT_GroundTruth_mau.xlsx"))

    sp = sub.add_parser("lay-mau", help="Chọn mẫu kiểm tra chéo từ đáp án chuẩn")
    sp.add_argument("--dap-an", required=True)
    sp.add_argument("--ti-le", type=float, default=0.15)
    sp.add_argument("--out", default=str(GROUND_TRUTH_DIR / "mau_kiem_tra_cheo.xlsx"))
    return p


def main(argv: list[str] | None = None) -> int:
    """Điểm vào của chương trình: đọc tham số rồi gọi đúng bước xử lý. Trả về mã thoát (0 là thành công)."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    a = _tao_parser().parse_args(argv)
    if a.lenh == "tao-mapping":
        duong = Path(a.mapping)
        if duong.exists() and not a.ghi_de:
            log.error("%s đã tồn tại, thêm --ghi-de nếu muốn ghi đè", duong)
            return 1
        ghi_mapping(duong, tao_mapping_mac_dinh())
        log.info("Đã tạo %s", duong)
    elif a.lenh == "extract":
        log.info("Kết quả extract: %s", trich_xuat_thu_muc(Path(a.raw), Path(a.out), Path(a.danh_muc)))
    elif a.lenh == "clean":
        log.info("Kết quả clean: %s", chay_clean(Path(a.pages), Path(a.mapping), Path(a.out)))
    elif a.lenh == "validate":
        log.info("Kết quả validate: %s", chay_validate(Path(a.items), Path(a.out),
                                                      Path(a.dap_an) if a.dap_an else None, Path(a.pages)))
    elif a.lenh == "chay-het":
        log.info("Extract: %s", trich_xuat_thu_muc(Path(a.raw), Path(a.interim), Path(a.danh_muc)))
        log.info("Clean: %s", chay_clean(Path(a.interim) / "pages.jsonl", Path(a.mapping), Path(a.out)))
        log.info("Validate: %s", chay_validate(Path(a.out) / "financial_items.csv", Path(a.out),
                                              Path(a.dap_an) if a.dap_an else None, Path(a.interim) / "pages.jsonl"))
    elif a.lenh == "tao-mau-dap-an":
        n = tao_mau_dap_an(Path(a.out), nap_mapping(Path(a.mapping)), a.ma_dn, a.ky, a.pham_vi)
        log.info("Đã tạo %s (%d dòng)", a.out, n)
    elif a.lenh == "lay-mau":
        mau = chon_mau_kiem_tra_cheo(doc_dap_an(Path(a.dap_an)), a.ti_le)
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        mau.to_excel(a.out, index=False)
        log.info("Đã chọn %d dòng kiểm tra chéo -> %s", len(mau), a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
