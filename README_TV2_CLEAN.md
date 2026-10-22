# FinAI — Thành viên 2: Clean & Map từ `pages.jsonl` thành `financial_items.csv`

Gói này chỉ làm phần làm sạch và ánh xạ dữ liệu tài chính từ đầu ra của TV1. TV2 không sửa hoặc thay đổi phần trích xuất của TV1. Input đầu vào là `data/interim/pages.jsonl` chứa một dòng cho mỗi trang PDF, trong đó `van_ban` và `bang_tho` được giữ nguyên theo kết quả của `pdfplumber`/OCR. TV2 có trách nhiệm:

- trích số liệu tài chính từ văn bản/bảng thô;
- chuẩn hóa số liệu (đổi dấu, tách nghìn, xử lý dấu chấm/phẩy, đơn vị tiền tệ);
- ánh xạ chỉ tiêu sang mã VAS theo `config/vas_mapping.json`;
- xuất `financial_items.csv` để TV3 đọc tiếp;
- sinh `chunks.jsonl` phục vụ RAG sau này;
- ghi các log khi OCR/đọc số chưa rõ hoặc không map được.

TV2 không tính chỉ số tài chính, không làm valid/cân đối, không sửa dữ liệu do TV3 làm. Các bước đó thuộc về TV3.

## Tệp cần ghép vào dự án FinAI

Sao chép các tệp sau vào gốc repository FinAI:

```text
backend/modules/clean/__init__.py
backend/modules/clean/cleaner.py
backend/modules/clean/cli_clean.py
tests/test_clean_pipeline.py
```

Không ghi đè `backend/core/schema.py`, `backend/modules/extract/*`, `backend/cli.py` hay module Validate. Nếu dự án đã có `backend/modules/clean`, ghép các tệp trong thư mục đó và kiểm tra thứ tự cột/định nghĩa dữ liệu với `docs/schema.md`.

## Đầu vào

Pipeline TV2 đọc đầu ra do TV1 tạo:

```text
data/interim/pages.jsonl
```

Mỗi dòng JSON chứa ít nhất các trường:

```json
{
  "ma_dn": "FPT",
  "ky": "2024",
  "pham_vi": "hop_nhat",
  "tep": "FPT/2024/FPT_2024_hop_nhat_bctc.pdf",
  "trang": 1,
  "nguon_trich": "text",
  "van_ban": "TIỀN VÀ CÁC KHOẢN TƯƠNG ĐƯƠNG TIỀN 1234567",
  "bang_tho": [],
  "do_tin_cay_ocr": null
}
```

TV2 đọc thêm tệp ánh xạ:

```text
config/vas_mapping.json
```

File này chứa mapping từ chỉ tiêu theo Thông tư 200 sang định dạng chuẩn của dự án (mã số, tên chuẩn, tên nội bộ, nhóm tài sản).

## Cài đặt

Từ gốc repository:

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS/Linux
# source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install pandas
```

Nếu đang ở môi trường đã có TV1/TV2/TV3 chung thì không cần cài thêm gì ngoài các package cơ bản. Mỗi gói cần giữ module riêng để không xung đột.

## Chạy

Từ gốc repository:

```bash
python -m backend.modules.clean.cli_clean \
  --pages data/interim/pages.jsonl \
  --out data/processed \
  --mapping config/vas_mapping.json
```

Ví dụ nhanh:

```bash
python -m backend.modules.clean.cli_clean --help
```

Hoặc gọi từ Python:

```python
from backend.modules.clean import run_clean

stats = run_clean(
    pages_path="data/interim/pages.jsonl",
    output_dir="data/processed",
    mapping_path="config/vas_mapping.json",
    default_unit="dong",
)
print(stats)
```

## Đầu ra

Pipeline TV2 sinh ra các tệp sau trong `data/processed/`:

### 1) `financial_items.csv`

Mỗi dòng là một chỉ tiêu tài chính đã map về VAS và chuẩn hóa số. Các trường theo đúng thứ tự sau:

```text
ma_dn, ky, pham_vi, bao_cao, ma_so, ten_chi_tieu, gia_tri_goc, gia_tri_chuan, don_vi, tep, trang, do_tin_cay, co_loi, ly_do_sua
```

- `gia_tri_goc`: giá trị nguyên văn từ báo cáo (bất chấp OCR/đọc sai)
- `gia_tri_chuan`: số sau khi chuẩn hóa
- `don_vi`: `dong`, `nghin_dong`, `trieu_dong`, `ty_dong`
- `co_loi`: `False` nếu đọc và map ổn, `True` khi phát hiện dấu hiệu lỗi
- `ly_do_sua`: ghi lý do kỹ thuật xử lý dữ liệu

### 2) `chunks.jsonl`

Mỗi dòng là một đoạn văn bản cắt theo nội dung trang để dùng cho RAG sau này. Cấu trúc:

```text
chunk_id, ma_dn, ky, muc_thuyet_minh, trang_bat_dau, trang_ket_thuc, tep, van_ban
```

### 3) `ocr_fix_log.csv`

Ghi các trường hợp mà TV2 phát hiện văn bản có thể chưa rõ hoặc số không đọc được rõ ràng:

```text
tep, trang, ma_dn, ky, loai, thong_bao
```

### 4) `chua_anh_xa.csv`

Ghi các chuỗi không map được vào VAS và cần người xem xét thêm.

```text
ma_dn, ky, pham_vi, tep, trang, noi_dung, ly_do
```

## Quy tắc làm việc của TV2

- Không chạm vào phần trích xuất của TV1; TV1 giữ nguyên `pages.jsonl`.
- Chỉ làm sạch và chuẩn hóa dữ liệu tài chính từ `van_ban` / `bang_tho`.
- Mỗi giá trị được ánh xạ phải có `ma_so` và `ten_chi_tieu` theo VAS.
- Nếu không map được, phải ghi vào `chua_anh_xa.csv` thay vì “bóp” gán sai.
- Nếu số không đọc được rõ, ghi vào `ocr_fix_log.csv` để TV3 kiểm tra lại.
- Không tính ratio / cân đối / độ chính xác. Đó là TV3.

## Kiểm thử

Từ gốc repository:

```bash
python -m pytest tests/test_clean_pipeline.py -q
```

Kiểm thử đang bao phủ các tình huống:

- đọc `pages.jsonl`;
- map sang VAS tương ứng;
- sinh file output;
- tạo chunks;
- không làm sai schema đầu ra.

## Lưu ý

- Nếu file `pages.jsonl` không tồn tại, TV2 báo lỗi rõ ràng: `FileNotFoundError`.
- Nếu `vas_mapping.json` sai hoặc thiếu trường, pipeline sẽ báo lỗi và dừng rõ ràng để sửa dữ liệu.
- TV2 chỉ là tầng chuẩn hóa đầu vào cho TV3, không phải tầng đánh giá cuối cùng.

## Mục tiêu hoàn thành của TV2

Khi TV2 hoàn thành, TV3 chỉ cần làm các bước:

- đọc `financial_items.csv`;
- kiểm tra cân đối;
- tính chỉ số;
- đối chiếu với đáp án chuẩn;
- sinh báo cáo độ chính xác.

Khi đó, cả pipeline từ PDF → dữ liệu chuẩn → phân tích tài chính đã hoàn thiện theo hướng thiết kế của dự án.
