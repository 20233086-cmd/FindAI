# Cấu trúc dữ liệu (chốt cho cả nhóm)

Tên cột được định nghĩa tại `backend/core/schema.py`. **Không tự đổi tên cột**: nếu cần đổi, trưởng nhóm sửa `schema.py`
và báo cả nhóm. Tệp này được tạo từ `schema.py`.

## Quy ước chung
- Mã doanh nghiệp `ma_dn` viết hoa (ví dụ `FPT`); kỳ `ky` là năm 4 chữ số (`2024`); `pham_vi` là `hop_nhat` hoặc `rieng_le`.
- Loại báo cáo `bao_cao`: `BS` (cân đối kế toán), `IS` (kết quả kinh doanh), `CF` (lưu chuyển tiền tệ).
- Khóa chỉ tiêu là **mã số theo Thông tư 200** (ví dụ BS 270 = tổng tài sản). Mã số của IS và CF có thể trùng nhau
  nên luôn đi kèm `bao_cao`.
- Đơn vị tiền `don_vi`: `dong`, `nghin_dong`, `trieu_dong`, `ty_dong`, hoặc `khong_ro` nếu báo cáo không ghi.
- Mã hóa tệp: UTF-8 (CSV ghi có BOM để Excel mở đúng tiếng Việt).

## Quy ước đặt tên tệp PDF (bắt buộc)
`{ma_dn}_{nam}_{hop_nhat|rieng_le}_{loai}.pdf`, ví dụ `FPT_2024_hop_nhat_bctc.pdf`, đặt trong `data/raw/{ma_dn}/{nam}/`.
Nếu có `data/danh_muc_nguon.csv` (cột `ma_dn, ky, pham_vi, loai_bao_cao, url, ngay_truy_cap, ten_tep`) thì thông tin trong đó được ưu tiên.

## Luồng và người phụ trách
| Bước | Thư mục | Đọc | Ghi |
|---|---|---|---|
| Extract (Thành viên 1) | `backend/modules/extract` | `data/raw/**/*.pdf` | `data/interim/pages.jsonl`, `extract_log.csv` |
| Clean & Map (Thành viên 2) | `backend/modules/clean` | `pages.jsonl`, `config/vas_mapping.json` | `data/processed/financial_items.csv`, `chunks.jsonl`, `ocr_fix_log.csv`, `chua_anh_xa.csv` |
| Validate (Thành viên 3) | `backend/modules/validate` | `financial_items.csv`, đáp án chuẩn | `co_can_doi.csv`, `ratios.csv`, `bao_cao_do_chinh_xac.xlsx` |

## Các tệp

### data/interim/pages.jsonl
Mỗi dòng một trang PDF. `nguon_trich` là `text` (có lớp chữ), `ocr` (trang scan) hoặc `loi`. `bang_tho` là danh sách bảng pdfplumber bóc được; `do_tin_cay_ocr` chỉ có với trang OCR.

Các cột (đúng thứ tự): `ma_dn`, `ky`, `pham_vi`, `tep`, `trang`, `nguon_trich`, `van_ban`, `bang_tho`, `do_tin_cay_ocr`

### data/processed/financial_items.csv
Số liệu BCTC chuẩn hóa. Mỗi dòng báo cáo sinh tối đa 2 bản ghi: kỳ báo cáo và kỳ liền trước (cột bên cạnh). `gia_tri_goc` giữ nguyên chuỗi gốc; `gia_tri_chuan` là số; `ly_do_sua` ghi lý do mọi lần sửa; `co_loi` = True khi không đọc được số.

Các cột (đúng thứ tự): `ma_dn`, `ky`, `pham_vi`, `bao_cao`, `ma_so`, `ten_chi_tieu`, `gia_tri_goc`, `gia_tri_chuan`, `don_vi`, `tep`, `trang`, `do_tin_cay`, `co_loi`, `ly_do_sua`

### data/processed/chunks.jsonl
Các đoạn thuyết minh cắt theo tiêu đề, dùng làm đầu vào RAG. `trang_bat_dau`/`trang_ket_thuc` để truy ngược nguồn.

Các cột (đúng thứ tự): `chunk_id`, `ma_dn`, `ky`, `muc_thuyet_minh`, `trang_bat_dau`, `trang_ket_thuc`, `tep`, `van_ban`

### data/processed/co_can_doi.csv
Kết quả kiểm tra cân đối. `ket_qua`: `dat`, `lech`, `thieu_du_lieu`. Engine chỉ ghi nhận sai lệch, **không tự sửa số**. (Có thêm cột `pham_vi` so với bản đầu để không lẫn hợp nhất/riêng lẻ.)

Các cột (đúng thứ tự): `ma_dn`, `ky`, `pham_vi`, `quy_tac`, `chi_tieu`, `gia_tri_a`, `gia_tri_b`, `chenh_lech`, `dung_sai`, `ket_qua`

### data/processed/ratios.csv
Chỉ số tài chính. `trang_thai`: `tinh_duoc`, `uoc_tinh` (dùng giả định, xem `ghi_chu`), `khong_xac_dinh` (thiếu dữ liệu hoặc mẫu số bằng 0).

Các cột (đúng thứ tự): `ma_dn`, `ky`, `pham_vi`, `ten_chi_so`, `gia_tri`, `don_vi`, `trang_thai`, `ma_cong_thuc`, `nguon_dau_vao`, `ghi_chu`

### data/ground_truth/FPT_GroundTruth.xlsx
Đáp án chuẩn do Thành viên 3 nhập từ **báo cáo gốc**, không lấy từ kết quả OCR. Kiểm tra chéo 15% (`cli.py lay-mau`): Thành viên 1 xác nhận số liệu, Thành viên 2 xác nhận câu hỏi và trích dẫn.

Các cột (đúng thứ tự): `ma_dn`, `ky`, `pham_vi`, `bao_cao`, `ma_so`, `ten_chi_tieu`, `gia_tri_dap_an`, `don_vi`, `trang_goc`
