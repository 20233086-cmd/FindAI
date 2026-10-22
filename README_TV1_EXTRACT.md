# FinAI — Thành viên 1: Extract PDF thành `pages.jsonl`

Gói này chỉ đọc từng trang PDF, giữ nội dung thô và nguồn. PDF có lớp chữ được đọc bằng `pdfplumber`, đồng thời lấy bảng thô; trang không có lớp chữ được render và gửi qua PaddleOCR. `pypdf` đếm trang độc lập để mỗi trang đã đếm được luôn có một dòng JSONL, kể cả khi một trang hoặc cả bước mở bằng `pdfplumber` gặp lỗi. `pandas` đọc danh mục nguồn và ghi CSV log.

TV1 **không sửa số, đổi dấu, quy đổi đơn vị, ánh xạ VAS, làm sạch, chia chunks hay tính chỉ số**. Những bước đó thuộc TV2/TV3. `van_ban` và `bang_tho` được giữ nguyên theo kết quả thư viện; OCR có thể nhận dạng sai và cần người dùng kiểm tra.

## Tệp cần ghép vào dự án FinAI

Sao chép các tệp sau vào gốc repository FinAI:

```text
backend/modules/extract/__init__.py
backend/modules/extract/extractor.py
backend/modules/extract/cli_extract.py
requirements-extract.txt
requirements-extract-ocr-intel-mac.txt
requirements-extract-dev.txt
tests/test_extract_pipeline.py
```

Không ghi đè `backend/core/schema.py`, `backend/cli.py` hay module Clean/Validate. Nếu dự án đã có `backend/modules/extract`, ghép các tệp trong thư mục đó và kiểm tra `PAGE_FIELDS` với schema nhóm.

## Đầu vào

Mặc định pipeline đọc đệ quy PDF dưới `data/raw/`, ví dụ:

```text
data/raw/FPT/2023/FPT_2023_hop_nhat_bctc.pdf
data/raw/FPT/2024/FPT_2024_hop_nhat_bctc.pdf
```

Pipeline cũng nhận cấu trúc thư mục phẳng theo mã doanh nghiệp và nhận diện các tên đã có trong bộ dữ liệu, ví dụ `Data_FindAI/FPT/FPT_Baocaotaichinh_2023_Kiemtoan_Hopnhat.pdf`. Với tên bất thường, nên bổ sung danh mục nguồn.

Pipeline xử lý mọi PDF bên trong `--raw`. Nếu thư mục `Data_FindAI` đang chứa nhiều doanh nghiệp hơn mẫu FPT và 2–3 doanh nghiệp cùng ngành đã chọn, hãy tạo thư mục đầu vào chỉ chứa các doanh nghiệp được giao trước khi chạy.

Danh mục `data/danh_muc_nguon.csv` chấp nhận các cột bắt buộc `ma_dn,ky,loai_bao_cao,url,ngay_truy_cap,ten_tep`. `pham_vi` và `duong_dan` là tùy chọn. Nếu có nhiều PDF trùng tên, hãy thêm `duong_dan` tương đối từ `--raw` để tránh ghép nhầm nguồn. CSV đọc được cả UTF-8 và UTF-8-BOM.

## Cài trên MacBook Pro Intel

Kiểm tra kiến trúc Python bằng `python3 -c "import platform; print(platform.machine())"`; máy Intel cần in `x86_64`. Tạo môi trường riêng và cài các thư viện Extract:

```bash
python3.11 --version
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements-extract.txt
```

Python 3.11 x86_64 được dùng cho toàn bộ ví dụ dưới đây để đúng cấu hình backend của dự án và chạy được OCR. Nếu `python3.11` chưa có, cài CPython 3.11 x86_64 trước. Python 3.12 vẫn dùng được phần trích chữ/bảng, nhưng bộ PaddleOCR 2.7.3 ở đây cần NumPy dưới 1.24, nên không cài OCR vào môi trường Python 3.12.

Để bật OCR trên Intel Mac, cài thêm bộ tương thích:

```bash
python -m pip install -r requirements-extract-ocr-intel-mac.txt
python -c "import paddle; import paddleocr; print('PaddleOCR OK')"
```

Bộ OCR cần tải nhiều thư viện lớn và mô hình OCR sẽ tải ở lần chạy đầu. Trên máy i5 đời 2015, OCR CPU có thể chậm; tăng/giảm DPI bằng `--dpi` để cân bằng thời gian và khả năng đọc chữ nhỏ. PaddleOCR 2.7.3 dùng gói OpenCV có wheel macOS Intel yêu cầu macOS 10.15 trở lên.

## Chạy

Từ gốc repository:

```bash
python -m backend.modules.extract.cli_extract \
  --raw data/raw \
  --interim data/interim \
  --catalog data/danh_muc_nguon.csv
```

Với bộ PDF phẳng được cung cấp, có thể truyền thư mục chứa các thư mục mã doanh nghiệp:

```bash
python -m backend.modules.extract.cli_extract \
  --raw "/đường/dẫn/Data_FindAI" \
  --interim data/interim
```

Nếu chỉ muốn chạy thử phần có lớp chữ mà chưa cài PaddleOCR, thêm `--no-ocr`. Trang scan vẫn có dòng JSONL, `nguon_trich=loi` và được tính vào log lỗi.

## Đầu ra và kiểm tra nghiệm thu

`data/interim/pages.jsonl`: một dòng cho mỗi trang PDF đọc được, với thứ tự trường đã chốt:

`ma_dn, ky, pham_vi, tep, trang, nguon_trich, van_ban, bang_tho, do_tin_cay_ocr`

- `tep` là đường dẫn tương đối từ thư mục `--raw`.
- `trang` đếm từ 1.
- `nguon_trich` là `text`, `ocr` hoặc `loi`.
- `bang_tho` là danh sách bảng pdfplumber trích được; các ô không bị sửa.
- `do_tin_cay_ocr` là điểm trung bình OCR khi thư viện trả về, trường hợp khác là `null`.

`data/interim/extract_log.csv` ghi mỗi tệp một dòng, gồm tổng trang, trang scan, trang OCR thành công, trang lỗi, số trang lỗi và thông báo. CSV có BOM để Excel hiển thị tiếng Việt.

Với PDF mà `pypdf` đếm được số trang, số JSONL sẽ bằng tổng trang của tất cả PDF, kể cả trang lỗi OCR. Nếu bản thân PDF hỏng hoặc bị khóa đến mức `pypdf` không thể đếm trang, pipeline ghi lỗi toàn tệp trong log nhưng không thể tạo dòng theo từng trang chưa đếm được. Sửa/đổi tệp đó rồi chạy lại.

Kiểm thử gói Extract:

```bash
python -m pip install -r requirements-extract-dev.txt
python -m pytest tests/test_extract_pipeline.py -q
```

Kiểm tra lệnh CLI:

```bash
python -m backend.modules.extract.cli_extract --help
```
