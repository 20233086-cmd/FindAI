"""
API FinAI (FastAPI). Hiện chỉ ĐỌC các bảng kết quả do pipeline sinh ra ở data/processed để frontend hiển thị.

Chạy (từ thư mục backend/):  uvicorn main:app --reload --port 8000
Tài liệu API tự sinh:        http://localhost:8000/docs
Các chức năng giai đoạn 2 (hỏi đáp RAG, mô phỏng kịch bản, tóm tắt điều hành, cảnh báo) sẽ thêm router ở modules/.
"""
from __future__ import annotations

from pathlib import Path

from fastapi import Depends, FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware

from dependencies import doc_bang_csv, lay_thu_muc_xu_ly, loc_bang, sang_json

app = FastAPI(title="FinAI API", version="0.1.0",
              description="Trợ lý ảo phân tích tài chính quy mô nhỏ - API đọc kết quả pipeline xử lý BCTC")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:8501"], allow_methods=["GET"], allow_headers=["*"])


@app.get("/health")
def kiem_tra_song() -> dict:
    """Kiểm tra API đang chạy."""
    return {"trang_thai": "ok"}


@app.get("/api/items")
def lay_items(ma_dn: str | None = Query(None), ky: str | None = Query(None), bao_cao: str | None = Query(None),
              thu_muc: Path = Depends(lay_thu_muc_xu_ly)) -> list[dict]:
    """Số liệu BCTC chuẩn hóa (financial_items), lọc theo doanh nghiệp, kỳ, loại báo cáo (BS/IS/CF)."""
    df = loc_bang(doc_bang_csv(thu_muc, "financial_items.csv"), ma_dn=ma_dn, ky=ky, bao_cao=bao_cao)
    return sang_json(df)


@app.get("/api/ratios")
def lay_chi_so(ma_dn: str | None = Query(None), ky: str | None = Query(None),
               thu_muc: Path = Depends(lay_thu_muc_xu_ly)) -> list[dict]:
    """Bộ chỉ số tài chính (ratios), lọc theo doanh nghiệp và kỳ."""
    return sang_json(loc_bang(doc_bang_csv(thu_muc, "ratios.csv"), ma_dn=ma_dn, ky=ky))


@app.get("/api/can-doi")
def lay_can_doi(ma_dn: str | None = Query(None), ky: str | None = Query(None), ket_qua: str | None = Query(None),
                thu_muc: Path = Depends(lay_thu_muc_xu_ly)) -> list[dict]:
    """Kết quả kiểm tra cân đối (co_can_doi), lọc theo kết quả: dat | lech | thieu_du_lieu."""
    return sang_json(loc_bang(doc_bang_csv(thu_muc, "co_can_doi.csv"), ma_dn=ma_dn, ky=ky, ket_qua=ket_qua))

