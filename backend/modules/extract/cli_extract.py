"""Lệnh chạy độc lập cho pipeline Extract của Thành viên 1."""
from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

from backend.modules.extract import run_extract


def main() -> None:
    """Đọc tham số CLI, chạy Extract và in thống kê JSON."""
    parser = argparse.ArgumentParser(
        description="FinAI: trích xuất từng trang PDF thành pages.jsonl"
    )
    parser.add_argument("--raw", default="data/raw", help="Thư mục chứa PDF đầu vào")
    parser.add_argument("--interim", default="data/interim", help="Thư mục ghi kết quả")
    parser.add_argument(
        "--catalog",
        default="data/danh_muc_nguon.csv",
        help="Danh mục nguồn CSV; nếu không có sẽ suy ra metadata từ tên/đường dẫn",
    )
    parser.add_argument("--no-ocr", action="store_true", help="Không OCR trang scan")
    parser.add_argument("--dpi", type=int, default=220, help="Độ phân giải render trang scan")
    parser.add_argument("--lang", default="vi", help="Ngôn ngữ PaddleOCR, mặc định vi")
    parser.add_argument("--verbose", action="store_true", help="Hiện log chi tiết")
    args = parser.parse_args()
    if args.dpi < 72:
        parser.error("--dpi phải từ 72 trở lên")

    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(levelname)s: %(message)s",
    )
    catalog_path = Path(args.catalog)
    stats = run_extract(
        raw_dir=args.raw,
        interim_dir=args.interim,
        catalog_path=catalog_path if catalog_path.is_file() else None,
        use_ocr=not args.no_ocr,
        render_dpi=args.dpi,
        language=args.lang,
    )
    print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
