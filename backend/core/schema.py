"""
Tên cột và quy ước dữ liệu CHUNG của cả nhóm.

Đổi tên cột ở đây là đổi cho toàn bộ pipeline, nên chỉ trưởng nhóm sửa và phải báo cả nhóm (xem docs/schema.md).
"""
from __future__ import annotations

# Các loại báo cáo tài chính: BS = cân đối kế toán, IS = kết quả kinh doanh, CF = lưu chuyển tiền tệ
LOAI_BAO_CAO = ("BS", "IS", "CF")

# Tên cột chốt trước cho từng tệp đầu ra (đổi ở đây là đổi cho cả nhóm)
COT_PAGES = ["ma_dn", "ky", "pham_vi", "tep", "trang", "nguon_trich", "van_ban", "bang_tho", "do_tin_cay_ocr"]
COT_FINANCIAL_ITEMS = [
    "ma_dn", "ky", "pham_vi", "bao_cao", "ma_so", "ten_chi_tieu", "gia_tri_goc",
    "gia_tri_chuan", "don_vi", "tep", "trang", "do_tin_cay", "co_loi", "ly_do_sua",
]
COT_CHUNKS = ["chunk_id", "ma_dn", "ky", "muc_thuyet_minh", "trang_bat_dau", "trang_ket_thuc", "tep", "van_ban"]
COT_CO_CAN_DOI = ["ma_dn", "ky", "pham_vi", "quy_tac", "chi_tieu", "gia_tri_a", "gia_tri_b",
                  "chenh_lech", "dung_sai", "ket_qua"]
COT_RATIOS = ["ma_dn", "ky", "pham_vi", "ten_chi_so", "gia_tri", "don_vi", "trang_thai",
              "ma_cong_thuc", "nguon_dau_vao", "ghi_chu"]
COT_DAP_AN = ["ma_dn", "ky", "pham_vi", "bao_cao", "ma_so", "ten_chi_tieu", "gia_tri_dap_an", "don_vi", "trang_goc"]
