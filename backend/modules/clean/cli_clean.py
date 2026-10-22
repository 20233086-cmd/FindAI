"""Lệnh giao diện dòng lệnh cho pipeline Clean & Map của Thành viên 2."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from backend.modules.clean import run_clean


def main() -> None:
    """Đọc tham số CLI, chạy Clean & Map và in thống kê JSON."""
    parser = argparse.ArgumentParser(
        description="FinAI: chuẩn hóa pages.jsonl và ánh xạ VAS sang financial_items.csv"
    )
    parser.add_argument("--pages", default="data/interim/pages.jsonl", help="Đường dẫn file pages.jsonl")
    parser.add_argument("--out", default="data/processed", help="Thư mục ghi output")
    parser.add_argument(
        "--mapping",
        default="config/vas_mapping.json",
        help="File JSON chứa từ điển VAS theo Thông tư 200",
    )
    parser.add_argument("--unit", default="dong", help="Đơn vị mặc định nếu không nhận diện được")
    args = parser.parse_args()

    stats = run_clean(
        pages_path=args.pages,
        output_dir=args.out,
        mapping_path=args.mapping,
        default_unit=args.unit,
    )
    print(json.dumps(stats, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
