"""Kiểm thử API FastAPI đọc kết quả pipeline (dùng thư mục tạm, không chạm vào data/ thật)."""
from __future__ import annotations

import pandas as pd
import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")
from fastapi.testclient import TestClient  # noqa: E402

from dependencies import lay_thu_muc_xu_ly  # noqa: E402
from main import app  # noqa: E402


@pytest.fixture()
def khach(tmp_path):
    """Tạo bảng kết quả mẫu trong thư mục tạm và trỏ API vào đó."""
    pd.DataFrame([
        {"ma_dn": "TEST", "ky": "2024", "bao_cao": "BS", "ma_so": "270", "gia_tri_chuan": 3_700_000_000},
        {"ma_dn": "TEST", "ky": "2023", "bao_cao": "BS", "ma_so": "270", "gia_tri_chuan": 3_395_000_000},
        {"ma_dn": "ABC", "ky": "2024", "bao_cao": "IS", "ma_so": "10", "gia_tri_chuan": 1},
    ]).to_csv(tmp_path / "financial_items.csv", index=False)
    pd.DataFrame([{"ma_dn": "TEST", "ky": "2024", "ten_chi_so": "roe", "gia_tri": None, "ghi_chu": "thiếu số đầu kỳ"}]
                 ).to_csv(tmp_path / "ratios.csv", index=False)
    app.dependency_overrides[lay_thu_muc_xu_ly] = lambda: tmp_path
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_health(khach):
    """API sống."""
    assert khach.get("/health").json() == {"trang_thai": "ok"}


def test_items_loc_theo_doanh_nghiep_va_ky(khach):
    """Lọc đúng theo mã doanh nghiệp và kỳ; mã số vẫn là chuỗi."""
    du_lieu = khach.get("/api/items", params={"ma_dn": "TEST", "ky": "2024"}).json()
    assert len(du_lieu) == 1 and du_lieu[0]["ma_so"] == "270"
    assert len(khach.get("/api/items").json()) == 3


def test_ratios_nan_thanh_null(khach):
    """Giá trị trống trả về null (không phải NaN làm hỏng JSON)."""
    du_lieu = khach.get("/api/ratios").json()
    assert du_lieu[0]["gia_tri"] is None and du_lieu[0]["ghi_chu"] == "thiếu số đầu kỳ"


def test_chua_co_tep_tra_404(khach):
    """Chưa chạy pipeline (thiếu co_can_doi.csv) thì trả 404 kèm hướng dẫn."""
    phan_hoi = khach.get("/api/can-doi")
    assert phan_hoi.status_code == 404 and "chay-het" in phan_hoi.json()["detail"]

