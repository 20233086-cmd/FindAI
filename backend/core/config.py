"""
Đường dẫn thư mục và các tham số có thể chỉnh của pipeline.

Đường dẫn tính theo thư mục gốc dự án nên chạy từ đâu cũng đúng. Có thể đổi thư mục dữ liệu bằng biến môi trường
FINAI_DATA_DIR (xem backend/.env.example).
"""
from __future__ import annotations

import os
from pathlib import Path

# Thư mục gốc dự án (FinAI/): config.py nằm ở FinAI/backend/core/config.py
ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(os.getenv("FINAI_DATA_DIR", ROOT / "data"))
RAW_DIR = DATA_DIR / "raw"
INTERIM_DIR = DATA_DIR / "interim"
PROCESSED_DIR = DATA_DIR / "processed"
GROUND_TRUTH_DIR = DATA_DIR / "ground_truth"
DANH_MUC_PATH = DATA_DIR / "danh_muc_nguon.csv"
MAPPING_PATH = ROOT / "config" / "vas_mapping.json"
UPLOAD_DIR = RAW_DIR / "_uploads"        # tệp tải lên qua API (extract/upload) trước khi xếp vào raw/{ma_dn}/{năm}/

# Nguồn đọc số liệu của API: csv (mặc định) hoặc mysql; origin được phép gọi API (frontend React/Vite)
NGUON_SO = os.getenv("FINAI_NGUON_SO", "csv").lower()
CORS_ORIGINS = [o.strip() for o in os.getenv("FINAI_CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if o.strip()]

# Trang có ít hơn ngần này ký tự (sau khi bỏ khoảng trắng) thì coi là trang scan, cần OCR
NGUONG_KY_TU_TRANG_CO_CHU = 100
DPI_OCR_MAC_DINH = 300

# Đổi đơn vị tiền về "đồng" để so sánh giữa các báo cáo
#HE_SO_DON_VI = {"dong": 1, "nghin_dong": 1_000, "trieu_dong": 1_000_000, "ty_dong": 1_000_000_000}
HE_SO_DON_VI = {
    "dong": 1.0,
    "VND": 1.0,
    "vnd": 1.0,
    "khong_ro": 1.0,
    "": 1.0,
    "nghin_dong": 1000.0,
    "1000_dong": 1000.0,
    "trieu_dong": 1000000.0,
    "1000000_dong": 1000000.0,
    "ty_dong": 1000000000.0,
}

# Dung sai tuyệt đối cơ sở (tính theo CHÍNH đơn vị của báo cáo) khi đối chiếu cân đối.
# Dung sai thực tế = cơ sở x max(1, số thành phần / 2) vì mỗi dòng đã bị làm tròn riêng.
DUNG_SAI_CO_SO = {"dong": 1, "nghin_dong": 1, "trieu_dong": 1, "ty_dong": 0.001, "khong_ro": 1}

SO_NGAY_NAM = 365
# Chỉ tiêu dùng làm "lợi nhuận sau thuế" khi tính ROE/ROA/ROS (60 = tổng; 61 = của công ty mẹ)
CAU_HINH_CHI_SO = {"ma_lnst": "60"}

# Kích thước chunk thuyết minh (số ký tự)
CHUNK_TOI_DA = 1800
CHUNK_TOI_THIEU = 300
CHUNK_NGUONG_TACH_CAP_2 = 800
