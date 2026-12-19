# FinAI – Trợ lý ảo phân tích tài chính quy mô nhỏ

Pipeline `extract → clean → validate` biến BCTC (PDF/Excel) thành dữ liệu chuẩn, rồi phục vụ phân tích tỷ số, DuPont,
đối sánh, cảnh báo sớm (Altman Z'', Beneish M), mô phỏng kịch bản, tóm tắt điều hành và hỏi đáp tiếng Việt qua API
+ giao diện React.

## Cấu trúc
```
FinAI/
├─ backend/
│  ├─ main.py            # CHỈ tạo app + gắn router (không khai báo API)
│  ├─ cli.py             # python cli.py pipeline | nap-vector
│  ├─ core/              # config, schema, exceptions, base (lớp trừu tượng), audit, llm, formatting, dependencies
│  │  └─ database/       # connection, repository (CSV / MySQL)  <- đã chuyển vào core
│  └─ modules/<tên>/     # __init__.py, services.py, routers.py, schemas.py
│     extract clean validate catalog system pipeline standards analysis risk alerts scenario summary rag
├─ frontend/             # React 18 + Vite (api/ là lớp BaseApi -> 11 lớp con)
├─ config/vas_mapping.json
├─ data/{raw,interim,processed,ground_truth,samples}
├─ docs/API.md           # 22 API đã chốt (nguồn chung của backend và frontend)
└─ tests/                # pytest (backend), vitest nằm trong frontend/
```
`clean` là bước nội bộ của pipeline nên không có `routers.py`.

## OOP
- **Đóng gói**: thuộc tính private + property, truy cập dữ liệu chỉ qua `DataRepository`.
- **Kế thừa / đa hình**: `PipelineStep` (Extract/Clean/Validate), `Analyzer`, `DocumentExtractor` (Pdf/Excel) + `ExtractorRegistry`,
  `OcrEngine` (Paddle/Tesseract), `ConsistencyCheck`, `RatioGroup`, `RiskModel` (Altman/Beneish), `AlertRule`, `ScenarioDriver`,
  `SummarySection`, `AccountingStandard` (VAS/IFRS/US GAAP), `DataRepository` (Csv/Mysql), `LLMClient`, `EmbeddingModel`.
  Thêm biến thể mới = thêm một lớp con và đăng ký, không sửa nơi dùng.

## Chạy
```bash
cd backend && pip install -r requirements.txt && cp .env.example .env
python cli.py pipeline                 # hoặc POST /api/v1/pipeline/run
uvicorn main:app --reload --port 8000  # tài liệu: http://localhost:8000/docs
cd ../frontend && npm install && npm run dev   # http://localhost:5173
cd ../backend && pytest                # 40 test
```
Biến môi trường chính: `FINAI_DATA_DIR`, `FINAI_NGUON_SO` (csv|mysql), `FINAI_CORS_ORIGINS`, `OLLAMA_HOST`, `FINAI_EMBED_BACKEND`.

## Giới hạn hiện tại (nói thẳng)
- IFRS / US GAAP mới là **khung ánh xạ nhãn**, chưa có bộ quy tắc điều chỉnh số liệu đầy đủ; VAS là đầy đủ.
- OCR (PaddleOCR/Tesseract), LLM (Ollama) và ChromaDB/sentence-transformers là phụ thuộc tùy chọn; thiếu thì API vẫn chạy
  (hỏi đáp trả số liệu có cấu trúc, embedding rơi về `hash` chỉ để thử nghiệm).
- Test backend dùng dữ liệu tổng hợp. Test end-to-end từ PDF thật (bản cũ dùng reportlab) **chưa được chuyển** sang cấu trúc mới.
- Frontend đã build và qua test đơn vị; chưa kiểm thử giao diện thủ công với backend chạy dữ liệu thật.
- Đã sửa lỗi cũ: `(1.234)` bị đọc thành −1; Tesseract nối dòng bằng `"\\n"` chữ; endpoint z-m-score dùng công thức giả.
