# Đặc tả Pipeline — Giai đoạn 1 (Data Only)

## Phạm vi
- Doanh nghiệp: FPT và VNM.
- Kỳ: 2023, 2024, 2025.
- Loại: BCTC hợp nhất đã kiểm toán.
- Đầu vào: PDF gốc trong `data/raw/{ma_dn}/{nam}/`.
- Không nằm trong giai đoạn này: RAG, chatbot, UI, mô phỏng kịch bản, LLM tạo nhận định.

## Sơ đồ xử lý

```text
6 PDF gốc (FPT/VNM, 2023-2025)
        |
        v
Bước 1 — Extract
PDF text layer nếu có; nếu trang scan thì OCR
        |
        v
data/interim/pages.jsonl + extract_log.csv
        |
        v
Bước 2 — Clean & Map
Làm sạch chuỗi số có kiểm soát -> phân loại BS/IS/CF
-> ánh xạ theo vas_mapping.json -> ghi log sửa và dòng chưa ánh xạ
        |
        v
data/processed/financial_items.csv
ocr_fix_log.csv + chua_anh_xa.csv + chunks.jsonl
        |
        v
Bước 3 — Validate
Kiểm tra phương trình kế toán/quy tắc chéo
+ so sánh với Ground Truth độc lập
        |
        v
co_can_doi.csv + bao_cao_do_chinh_xac.xlsx
```

## Định nghĩa đầu ra
- `pages.jsonl`: một dòng JSON cho mỗi trang, giữ `ma_dn`, `ky`, `tep`, `trang`, `nguon_trich`, `van_ban`, `bang_tho`, `do_tin_cay_ocr`.
- `financial_items.csv`: mỗi dòng là một chỉ tiêu được ánh xạ; giữ cả chuỗi gốc, giá trị chuẩn, đơn vị, trang nguồn, độ tin cậy và lý do sửa.
- `chua_anh_xa.csv`: các dòng nghi là chỉ tiêu nhưng chưa khớp từ điển. Không tự bỏ các dòng này.
- `ocr_fix_log.csv`: dấu vết chỉnh ký tự OCR và chuẩn hóa số.
- `co_can_doi.csv`: kết quả từng quy tắc `dat`, `lech`, `thieu_du_lieu`; không tự sửa để ép cân.
- `bao_cao_do_chinh_xac.xlsx`: đối chiếu theo từng chỉ tiêu với đáp án do người nhập độc lập từ báo cáo gốc.

## Ground Truth và đánh giá
1. Dùng `data/ground_truth/GroundTruth_FPT_VNM_2023_2025_TEMPLATE.xlsx` làm mẫu chung cho cả hai doanh nghiệp.
2. Nhập số trực tiếp từ báo cáo PDF gốc, ghi đúng đơn vị và số trang; không sao chép từ `financial_items.csv`.
3. Để đánh giá công bằng, chọn một phần dữ liệu làm tập phát triển để chỉnh mapping/logic; giữ lại các năm/doanh nghiệp khác làm tập đánh giá. Không báo độ chính xác trên dữ liệu đã dùng để sửa quy tắc như thể đó là kiểm thử độc lập.
4. Báo cáo tối thiểu: số dòng Ground Truth; tỷ lệ khớp; tỷ lệ sai; tỷ lệ thiếu; sai lệch tuyệt đối/trung bình; kết quả tách theo doanh nghiệp, năm, loại báo cáo, nguồn OCR và độ tin cậy.
5. Cân đối kế toán chỉ là kiểm tra hợp lý, không chứng minh từng số liệu OCR là đúng. Cần rà soát thủ công các chỉ tiêu trọng yếu và các dòng OCR có độ tin cậy thấp.

## Lưu ý chuẩn hóa
- Dấu ngoặc `(1.234)` biểu thị số âm trong định dạng báo cáo phù hợp; dấu gạch thường biểu thị 0 chỉ khi ngữ cảnh báo cáo xác nhận quy ước này.
- Không xóa toàn bộ dấu `.` hoặc `,`. Quy tắc hiện tại ưu tiên định dạng số Việt Nam; trường hợp mơ hồ phải giữ nguyên chuỗi gốc, ghi lý do/độ tin cậy thấp và đưa vào rà soát.
- Không nhầm mã số giữa BS, IS và CF; khóa phải bao gồm cả `bao_cao` và `ma_so`.
- `vas_mapping.json` là bộ quy chiếu khởi tạo theo Thông tư 200, không tự chứng minh tương đương đầy đủ giữa VAS, IFRS và US GAAP. Phải xác minh theo biểu mẫu và tên chỉ tiêu thực tế trên báo cáo hợp nhất FPT/VNM.
- Các mã có hậu tố chữ (ví dụ `411a`) được phép tồn tại; không ép toàn bộ mã chỉ tiêu thành số nguyên.

## OCR
Các PDF hiện tại không có lớp văn bản trích xuất được ở các trang được kiểm tra, nên cần OCR. Mặc định pipeline chọn PaddleOCR nếu có; nếu không có sẽ thử Tesseract. Với Tesseract, cài chương trình Tesseract riêng và dữ liệu ngôn ngữ `vie` + `eng`. OCR bảng tài chính có thể nhầm số, cột và dấu âm; luôn dùng Ground Truth và kiểm tra trang gốc.

## Lệnh chạy
Từ thư mục gốc:
```powershell
python -m venv .venv
.venv\\Scripts\\Activate.ps1
pip install -r backend/requirements.txt
cd backend
python cli.py extract
python cli.py clean
python cli.py validate --dap-an ../data/ground_truth/GroundTruth_FPT_VNM_2023_2025.xlsx
```
Lệnh `validate` chỉ dùng để đo độ chính xác sau khi sao chép template thành `GroundTruth_FPT_VNM_2023_2025.xlsx` và nhập đáp án thực tế của cả FPT/VNM từ PDF gốc. Không dùng template còn trống để tuyên bố độ chính xác.
