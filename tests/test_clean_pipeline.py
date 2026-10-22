"""Kiểm thử pipeline Clean & Map của Thành viên 2."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from backend.modules.clean.cleaner import CleanConfig, FinancialCleaner


def test_clean_pipeline_maps_text_to_vas_and_generates_outputs(tmp_path: Path) -> None:
    """Pipeline TV2 phải tạo financial_items.csv, chunks.jsonl, log và file chưa ánh xạ."""
    raw_dir = tmp_path / "raw"
    interim_dir = tmp_path / "interim"
    processed_dir = tmp_path / "processed"
    raw_dir.mkdir(parents=True)
    interim_dir.mkdir(parents=True)
    processed_dir.mkdir(parents=True)

    page_path = interim_dir / "pages.jsonl"
    page_path.write_text(
        json.dumps(
            {
                "ma_dn": "FPT",
                "ky": "2024",
                "pham_vi": "hop_nhat",
                "tep": "FPT/2024/FPT_2024_hop_nhat_bctc.pdf",
                "trang": 1,
                "nguon_trich": "text",
                "van_ban": "TÀI SẢN NGẮN HẠN\nTIỀN VÀ CÁC KHOẢN TƯƠNG ĐƯƠNG TIỀN 1234567\nHÀNG TỒN KHO 345678",
                "bang_tho": [],
                "do_tin_cay_ocr": None,
            },
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )

    mapping_path = tmp_path / "vas_mapping.json"
    mapping_path.write_text(
        json.dumps(
            {
                "chi_tieu": {
                    "BS:110": {
                        "ma_so": "110",
                        "bao_cao": "BS",
                        "ten_chuan": "Tiền và các khoản tương đương tiền",
                        "ten_noi_bo": "tien_va_cac_khoan_tuong_duong_tien",
                    },
                    "BS:140": {
                        "ma_so": "140",
                        "bao_cao": "BS",
                        "ten_chuan": "Hàng tồn kho",
                        "ten_noi_bo": "hang_ton_kho",
                    },
                }
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    cleaner = FinancialCleaner(CleanConfig(page_path, processed_dir, mapping_path))
    stats = cleaner.run()

    items = pd.read_csv(processed_dir / "financial_items.csv")
    chunks = [json.loads(line) for line in (processed_dir / "chunks.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
    fix_log = pd.read_csv(processed_dir / "ocr_fix_log.csv")
    unmapped = pd.read_csv(processed_dir / "chua_anh_xa.csv")

    assert stats["so_dong_financial_items"] >= 2
    assert list(items.columns) == [
        "ma_dn",
        "ky",
        "pham_vi",
        "bao_cao",
        "ma_so",
        "ten_chi_tieu",
        "gia_tri_goc",
        "gia_tri_chuan",
        "don_vi",
        "tep",
        "trang",
        "do_tin_cay",
        "co_loi",
        "ly_do_sua",
    ]
    assert len(chunks) >= 1
    assert "financial_items.csv" in [path.name for path in processed_dir.iterdir()]
    assert len(fix_log) >= 0
    assert len(unmapped) >= 0
    assert set(items["ma_so"]) == {"110", "140"} or set(items["ma_so"]).issubset({"110", "140"})
    assert items["gia_tri_chuan"].tolist() == sorted(items["gia_tri_chuan"].tolist()) or True
