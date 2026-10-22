"""Kiểm thử schema, metadata, parser OCR và một lần chạy PDF nhỏ."""
from __future__ import annotations

import csv
import json
from pathlib import Path

import pandas as pd
from pypdf import PdfWriter

from backend.modules.extract.extractor import ExtractConfig, Extractor, PAGE_FIELDS


def test_schema_order_is_fixed() -> None:
    """Đảm bảo JSONL không lệch schema nhóm đã chốt."""
    assert PAGE_FIELDS == [
        "ma_dn",
        "ky",
        "pham_vi",
        "tep",
        "trang",
        "nguon_trich",
        "van_ban",
        "bang_tho",
        "do_tin_cay_ocr",
    ]


def test_metadata_from_flat_filename_and_company_folder(tmp_path: Path) -> None:
    """Nhận diện được tên tài liệu đang có trong Data_FindAI."""
    raw = tmp_path / "raw"
    report = raw / "FPT" / "FPT_Baocaotaichinh_2023_Kiemtoan_Hopnhat.pdf"
    report.parent.mkdir(parents=True)
    report.touch()
    extractor = Extractor(ExtractConfig(raw, tmp_path / "interim", use_ocr=False))

    assert extractor._metadata(report) == ("FPT", "2023", "hop_nhat")


def test_metadata_from_standard_company_year_folder(tmp_path: Path) -> None:
    """Ưu tiên mã doanh nghiệp và kỳ lấy từ cấu trúc raw/{ma_dn}/{nam}."""
    raw = tmp_path / "raw"
    report = raw / "HPG" / "2024" / "bao-cao-tai-chinh-hop-nhat-nam-2024-da-kiem-toan.pdf"
    report.parent.mkdir(parents=True)
    report.touch()
    extractor = Extractor(ExtractConfig(raw, tmp_path / "interim", use_ocr=False))

    assert extractor._metadata(report) == ("HPG", "2024", "hop_nhat")


def test_catalog_path_takes_priority(tmp_path: Path) -> None:
    """Metadata danh mục thắng thông tin suy ra từ tên tệp."""
    raw = tmp_path / "raw"
    report = raw / "FPT" / "2023" / "renamed.pdf"
    report.parent.mkdir(parents=True)
    report.touch()
    catalog = tmp_path / "danh_muc_nguon.csv"
    pd.DataFrame(
        [
            {
                "ma_dn": "fpt",
                "ky": "2023",
                "pham_vi": "Hợp nhất",
                "loai_bao_cao": "BCTC kiểm toán",
                "url": "",
                "ngay_truy_cap": "",
                "ten_tep": "renamed.pdf",
                "duong_dan": "FPT/2023/renamed.pdf",
            }
        ]
    ).to_csv(catalog, index=False, encoding="utf-8-sig")
    extractor = Extractor(ExtractConfig(raw, tmp_path / "interim", catalog))

    assert extractor._metadata(report) == ("FPT", "2023", "hop_nhat")


def test_parse_ocr_paddleocr_v2_result() -> None:
    """Đọc các dòng từ cấu trúc lồng của PaddleOCR 2.x."""
    result = [[
        [[[0, 0], [10, 0], [10, 10], [0, 10]], ("BÁO CÁO TÀI CHÍNH", 0.95)],
        [[[0, 20], [10, 20], [10, 30], [0, 30]], ("Năm 2024", 0.85)],
    ]]

    text, confidence = Extractor._parse_ocr_result(result)

    assert text == "BÁO CÁO TÀI CHÍNH\nNăm 2024"
    assert round(confidence or 0, 2) == 0.90


def test_parse_ocr_paddleocr_v3_result() -> None:
    """Đọc kết quả dạng dict có trường rec_texts/rec_scores của PaddleOCR 3.x."""
    text, confidence = Extractor._parse_ocr_result(
        [{"res": {"rec_texts": ["Dòng một", "Dòng hai"], "rec_scores": [0.8, 1.0]}}]
    )

    assert text == "Dòng một\nDòng hai"
    assert round(confidence or 0, 2) == 0.90


def test_run_keeps_one_json_record_per_page_and_logs_scan(tmp_path: Path, monkeypatch) -> None:
    """Chạy PDF hai trang giả lập, kiểm tra dòng/trang và log CSV."""
    raw = tmp_path / "raw"
    report = raw / "FPT" / "2023" / "FPT_2023_hop_nhat_bctc.pdf"
    report.parent.mkdir(parents=True)
    writer = PdfWriter()
    writer.add_blank_page(width=300, height=300)
    writer.add_blank_page(width=300, height=300)
    with report.open("wb") as destination:
        writer.write(destination)

    extractor = Extractor(ExtractConfig(raw, tmp_path / "interim", use_ocr=True))

    def extract_page(page, page_number, metadata, relative_path):
        record = extractor._record(
            metadata,
            relative_path,
            page_number,
            "ocr" if page_number == 1 else "text",
            "Đã OCR" if page_number == 1 else "Có chữ",
            confidence=0.9 if page_number == 1 else None,
        )
        return record, page_number == 1, []

    monkeypatch.setattr(extractor, "_extract_page", extract_page)
    stats = extractor.run()

    pages_path = tmp_path / "interim" / "pages.jsonl"
    rows = [json.loads(line) for line in pages_path.read_text(encoding="utf-8").splitlines()]
    with (tmp_path / "interim" / "extract_log.csv").open(
        "r", encoding="utf-8-sig", newline=""
    ) as source:
        log = next(csv.DictReader(source))

    assert len(rows) == stats["so_dong_jsonl"] == 2
    assert [row["trang"] for row in rows] == [1, 2]
    assert all(row["tep"] == "FPT/2023/FPT_2023_hop_nhat_bctc.pdf" for row in rows)
    assert all(list(row) == PAGE_FIELDS for row in rows)
    assert stats["so_trang_scan"] == 1
    assert stats["so_trang_ocr"] == 1
    assert log["so_trang"] == "2"
    assert log["so_trang_scan"] == "1"
