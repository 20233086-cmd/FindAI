"""
Truy cập dữ liệu đã xử lý (financial_items, ratios, co_can_doi) cho API/chatbot/tóm tắt.

  DataRepository  (ABC)  : giao diện + các phép tra cứu dùng chung (lay_gia_tri, lay_chi_so, danh_muc...).
  CsvRepository          : đọc CSV trong thư mục processed (mặc định) - có cache theo thời điểm sửa tệp.
  MysqlRepository        : kế thừa CsvRepository, chỉ ghi đè nguồn financial_items (bảng phải nạp từ cùng CSV).

Mọi nơi (API, chatbot, trang web) dùng đúng MỘT nguồn số liệu. Dòng co_loi=True và giá trị rỗng luôn bị loại:
không đưa số OCR hỏng vào ngữ cảnh.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path

import pandas as pd

from core.config import HE_SO_DON_VI, NGUON_SO, PROCESSED_DIR
from core.exceptions import DataNotReadyError
from core.utils import AccountCode


class DataRepository(ABC):
    """Giao diện kho dữ liệu: lớp con chỉ cần nói 'đọc bảng ở đâu', phần tra cứu dùng chung nằm ở lớp này."""

    TEN_DOANH_NGHIEP = {"VNM": "Công ty Cổ phần Sữa Việt Nam", "FPT": "Công ty Cổ phần FPT"}
    BI_DANH = {"vinamilk": "VNM", "sữa việt nam": "VNM", "fpt": "FPT"}
    LOAI_BAO_CAO_TEN = {"BS": "Bảng cân đối kế toán", "IS": "Báo cáo kết quả kinh doanh",
                        "CF": "Báo cáo lưu chuyển tiền tệ"}

    # ---- phần lớp con phải cài đặt -------------------------------------------------
    @abstractmethod
    def _bang_items(self, ma_dn: str | None, ky: str | None) -> pd.DataFrame:
        """financial_items thô (chưa lọc lỗi)."""

    @abstractmethod
    def _bang(self, ten_tep: str) -> pd.DataFrame:
        """Một bảng kết quả bất kỳ của pipeline (ratios.csv, co_can_doi.csv...)."""

    @abstractmethod
    def co_tep(self, ten_tep: str) -> bool:
        """Tệp kết quả đã có chưa."""

    # ---- tra cứu dùng chung ---------------------------------------------------------
    def items(self, ma_dn: str | None = None, ky: int | str | None = None) -> pd.DataFrame:
        """Các dòng financial_items hợp lệ (không lỗi, có giá trị), đã chuẩn hóa mã số, lọc theo doanh nghiệp/kỳ."""
        ky_s = None if ky in (None, "") else str(ky).strip()
        df = self._bang_items(str(ma_dn).upper().strip() if ma_dn else None, ky_s)
        df["co_loi"] = df["co_loi"].astype(str).str.lower().isin(["true", "1"])
        df["gia_tri_chuan"] = pd.to_numeric(df["gia_tri_chuan"], errors="coerce")
        df = df[(~df["co_loi"]) & df["gia_tri_chuan"].notna()].copy()
        df["ma_dn"] = df["ma_dn"].astype(str).str.upper().str.strip()
        df["ky"] = df["ky"].astype(str).str.replace(r"\.0$", "", regex=True).str.strip()
        df["ma_so_chuan"] = df["ma_so"].map(AccountCode.chuan)
        # giá trị quy về đồng (gia_tri_chuan giữ nguyên đơn vị của báo cáo); EPS không nhân hệ số
        he_so = df["don_vi"].map(lambda u: HE_SO_DON_VI.get(str(u).strip(), 1.0))
        khong_doi = (df["bao_cao"] == "IS") & df["ma_so_chuan"].isin(["70", "71"])
        df["gia_tri_dong"] = df["gia_tri_chuan"] * he_so.where(~khong_doi, 1.0)
        if ma_dn:
            df = df[df["ma_dn"] == str(ma_dn).upper().strip()]
        if ky_s:
            df = df[df["ky"] == ky_s]
        return df

    def items_tho(self) -> pd.DataFrame:
        """financial_items đúng như pipeline ghi (kể cả dòng lỗi) - dành cho API liệt kê."""
        return self._bang("financial_items.csv")

    def ratios(self) -> pd.DataFrame:
        df = self._bang("ratios.csv")
        df["ma_dn"] = df["ma_dn"].astype(str).str.upper().str.strip()
        df["ky"] = df["ky"].astype(str).str.replace(r"\.0$", "", regex=True)
        return df

    def can_doi(self) -> pd.DataFrame:
        df = self._bang("co_can_doi.csv")
        df["ma_dn"] = df["ma_dn"].astype(str).str.upper().str.strip()
        df["ky"] = df["ky"].astype(str).str.replace(r"\.0$", "", regex=True)
        return df

    def danh_muc(self) -> dict[str, list[int]]:
        """{ma_dn: [các kỳ có dữ liệu]} theo financial_items."""
        df = self.items()
        return {dn: sorted({int(k) for k in g["ky"] if k.isdigit()}) for dn, g in df.groupby("ma_dn")}

    @staticmethod
    def lay_gia_tri(items: pd.DataFrame, bao_cao: str, ma_so: str, thu_tu: int = 1, dong: bool = False) -> float | None:
        """Giá trị của một mã số (dong=True: đã quy về đồng); thu_tu=2 cho dòng trùng mã thứ hai ('02#2')."""
        cot = "gia_tri_dong" if dong else "gia_tri_chuan"
        d = items[(items["bao_cao"] == bao_cao) & (items["ma_so_chuan"] == AccountCode.chuan(ma_so))]
        if thu_tu > 1:
            d = d[d["ten_chi_tieu"].astype(str).str.endswith(f" #{thu_tu}")]
        else:
            d = d[~d["ten_chi_tieu"].astype(str).str.contains(r" #\d+$", regex=True)]
        return None if d.empty else float(d.sort_values("do_tin_cay", ascending=False).iloc[0][cot])

    def chi_so_ky(self, ma_dn: str, ky: int | str) -> dict[str, dict]:
        """{ten_chi_so: {gia_tri, trang_thai, don_vi, ghi_chu}} của một kỳ; chỉ gồm chỉ số có giá trị."""
        r = self.ratios()
        r = r[(r["ma_dn"] == str(ma_dn).upper()) & (r["ky"] == str(ky)) & r["gia_tri"].notna()]
        return {x.ten_chi_so: {"gia_tri": float(x.gia_tri), "trang_thai": x.trang_thai, "don_vi": x.don_vi,
                               "ghi_chu": "" if pd.isna(x.ghi_chu) else str(x.ghi_chu)} for x in r.itertuples()}

    @classmethod
    def ten_doanh_nghiep(cls, ma_dn: str) -> str:
        return cls.TEN_DOANH_NGHIEP.get(str(ma_dn).upper(), str(ma_dn).upper())


class CsvRepository(DataRepository):
    """Đọc CSV trong thư mục processed; cache theo (đường dẫn, thời điểm sửa) nên đổi tệp thì tự đọc lại."""

    _cache: dict[tuple[str, float], pd.DataFrame] = {}

    def __init__(self, thu_muc: Path | None = None) -> None:
        self._thu_muc = Path(thu_muc or PROCESSED_DIR)

    @property
    def thu_muc(self) -> Path:
        return self._thu_muc

    def co_tep(self, ten_tep: str) -> bool:
        return (self._thu_muc / ten_tep).exists()

    def _bang(self, ten_tep: str) -> pd.DataFrame:
        duong = self._thu_muc / ten_tep
        if not duong.exists():
            raise DataNotReadyError(f"Chưa có {ten_tep}. Hãy chạy pipeline trước: python cli.py chay-het")
        khoa = (str(duong), duong.stat().st_mtime)
        if khoa not in CsvRepository._cache:
            if len(CsvRepository._cache) > 16:
                CsvRepository._cache.clear()
            CsvRepository._cache[khoa] = pd.read_csv(duong, dtype={"ma_so": str, "ky": str, "ma_dn": str})
        return CsvRepository._cache[khoa].copy()

    def _bang_items(self, ma_dn: str | None, ky: str | None) -> pd.DataFrame:
        return self._bang("financial_items.csv")


class MysqlRepository(CsvRepository):
    """financial_items đọc từ MySQL (bảng phải được nạp từ cùng CSV, nếu không hai nguồn lệch nhau)."""

    def _bang_items(self, ma_dn: str | None, ky: str | None) -> pd.DataFrame:
        if not (ma_dn and ky):
            return super()._bang_items(ma_dn, ky)
        from sqlalchemy import text
        from core.database.connection import mysql

        sql = text("SELECT ma_dn, ky, pham_vi, bao_cao, ma_so, ten_chi_tieu, gia_tri_chuan, don_vi, tep, trang, "
                   "do_tin_cay, co_loi FROM financial_items "
                   "WHERE UPPER(TRIM(ma_dn)) = :dn AND TRIM(CAST(ky AS CHAR)) = :ky")
        return pd.read_sql(sql, con=mysql.engine, params={"dn": ma_dn.upper(), "ky": str(ky)})


class RepositoryFactory:
    """Chọn lớp kho theo cấu hình (đa hình): người gọi chỉ biết DataRepository."""

    @staticmethod
    def create(thu_muc: Path | None = None, nguon: str | None = None) -> DataRepository:
        return MysqlRepository(thu_muc) if (nguon or NGUON_SO) == "mysql" else CsvRepository(thu_muc)
