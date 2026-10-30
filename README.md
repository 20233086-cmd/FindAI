# FinAI - Trợ lý ảo phân tích tài chính quy mô nhỏ

Cuộc thi Data Centric AI 2026 - Trường Đại học Công nghệ Đông Á. Nguyên mẫu đọc báo cáo tài chính (BCTC) tiếng Việt,
làm sạch và kiểm tra dữ liệu, tính chỉ số bằng công thức xác định, rồi (giai đoạn 2) hỏi đáp có trích dẫn, mô phỏng kịch bản
và tóm tắt điều hành. Trọng tâm là **chất lượng dữ liệu đầu vào**, không phải huấn luyện mô hình: giai đoạn 1 không dùng LLM.

## Trạng thái hiện tại
| Phần | Trạng thái |
|---|---|
| Extract, Clean & Map, Validate (giai đoạn 1) | Đã viết và kiểm thử bằng **dữ liệu giả lập**; **chưa chạy trên BCTC thật** của FPT; phần OCR (PaddleOCR) chưa chạy thử |
| API (`backend/main.py`) | Khung đọc kết quả pipeline, có kiểm thử |
| Frontend Streamlit | Khung, chưa chạy thử với Streamlit |
| RAG, mô phỏng kịch bản, tóm tắt điều hành, cảnh báo, cơ sở dữ liệu | **Chưa triển khai** (chỉ có khung và mô tả input/output) |
| `config/vas_mapping.json` | Bản khởi tạo theo mẫu Thông tư 200, **cần đối chiếu từng mã số với báo cáo thực tế** |

## Cấu trúc thư mục
```
FinAI/
├── README.md
├── .gitignore
├── pytest.ini
├── backend/                      # Python 3.11+
│   ├── main.py                   # API FastAPI (đọc kết quả pipeline)
│   ├── cli.py                    # dòng lệnh chạy pipeline
│   ├── dependencies.py           # hàm dùng chung cho API
│   ├── requirements.txt
│   ├── .env.example
│   ├── core/                     # dùng chung cho cả nhóm
│   │   ├── schema.py             # tên cột đã chốt (chỉ trưởng nhóm sửa)
│   │   ├── config.py             # đường dẫn, ngưỡng, dung sai
│   │   ├── utils.py              # bỏ dấu, đọc/ghi jsonl, csv
│   │   └── llm.py                # [khung] kết nối LLM
│   ├── database/                 # [khung] MySQL, giai đoạn 2
│   └── modules/
│       ├── extract/              # THÀNH VIÊN 1: PDF/scan -> pages.jsonl
│       ├── clean/                # THÀNH VIÊN 2: sửa số, ánh xạ VAS, financial_items, chunks
│       ├── validate/             # THÀNH VIÊN 3: cân đối, chỉ số, đáp án chuẩn, độ chính xác
│       ├── rag/                  # [khung] hỏi đáp có trích dẫn
│       ├── scenario/             # [khung] mô phỏng 3 biến
│       ├── summary/              # [khung] tóm tắt điều hành
│       └── alerts/               # [khung] cảnh báo theo quy tắc
├── frontend/                     # Streamlit
│   ├── app.py
│   ├── pages/                    # 6 trang (2 trang có nội dung, 4 trang khung)
│   ├── utils/api_client.py
│   ├── img/
│   └── requirements.txt
├── config/vas_mapping.json       # từ điển ánh xạ chỉ tiêu (Thông tư 200)
├── data/
│   ├── raw/                      # PDF gốc (KHÔNG đưa lên git)
│   ├── interim/                  # pages.jsonl (KHÔNG đưa lên git)
│   ├── processed/                # kết quả cuối (KHÔNG đưa lên git)
│   ├── ground_truth/             # đáp án chuẩn nhập tay (đưa lên git)
│   └── samples/                  # dữ liệu mẫu GIẢ LẬP để chạy thử
├── docs/schema.md                # cấu trúc dữ liệu đã chốt
└── tests/                        # pytest
```

## Cài đặt
```
python -m venv .venv
.venv\Scripts\activate            # Windows;  macOS/Linux: source .venv/bin/activate
pip install -r backend/requirements.txt
pip install -r frontend/requirements.txt
cp backend/.env.example backend/.env      # chỉnh nếu cần
```
PDF scan cần thêm: `pip install paddleocr paddlepaddle` (nặng, tải mô hình lần đầu).
## Chạy backend
```powershell
cd backend
uvicorn main:app --reload --port 8000
```
## Chạy giao diện

Mở terminal tại thư mục chứa `index.html`, chạy:

```powershell
python -m http.server 5500
```

Sau đó mở `http://localhost:5500`.
## Chạy thử trên dữ liệu mẫu giả lập
```
cd backend
python cli.py chay-het --raw ../data/samples --interim ../data/interim --out ../data/processed --dap-an ../data/samples/TEST_GroundTruth_2024.xlsx
```
Kết quả nằm ở `data/interim` và `data/processed`. Chạy kiểm thử từ thư mục gốc: `pytest`.

## Chạy với dữ liệu thật
1. Đặt PDF vào `data/raw/FPT/2024/` theo quy ước tên `FPT_2024_hop_nhat_bctc.pdf` (xem `docs/schema.md`).
2. `cd backend`, rồi `python cli.py extract`, `python cli.py clean`, `python cli.py validate --dap-an ../data/ground_truth/FPT_GroundTruth.xlsx`.
3. Tạo bảng đáp án chuẩn trống: `python cli.py tao-mau-dap-an --ma-dn FPT --ky 2023 2024 2025`; chọn mẫu kiểm tra chéo 15%: `python cli.py lay-mau --dap-an <tệp>`.
4. API: `uvicorn main:app --reload --port 8000` (tài liệu tại `/docs`). Giao diện: `cd frontend && streamlit run app.py`.

## Quy ước làm việc
- **Mỗi người làm trong thư mục của mình** (extract / clean / validate) để ít xung đột khi gộp code.
- Nhánh git: `main` (ổn định), `tv1-extract`, `tv2-clean`, `tv3-validate`; gộp vào `main` qua pull request, người khác xem lại.
- Không sửa `core/schema.py` khi chưa báo trưởng nhóm. Không đưa PDF thật, `.env`, khóa API lên git.
- Mỗi hàm có chú thích tiếng Việt; thêm kiểm thử trong `tests/` cho mọi quy tắc mới.
- Đáp án chuẩn nhập từ **báo cáo gốc**; chia dữ liệu dùng để chỉnh code và dữ liệu dùng để đánh giá ngay từ đầu (ví dụ FPT 2023 để chỉnh, các năm và doanh nghiệp còn lại để đánh giá).
