from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class DuPontFactor(BaseModel):
    ma: str
    ten: str
    gia_tri: float | None = None
    gia_tri_truoc: float | None = None
    thay_doi_tuong_doi: float | None = None
    dong_gop_vao_roe: float | None = None


class DriverInfo(BaseModel):
    ma: str
    ten: str
    nhan_xet: str


class DuPontResponse(BaseModel):
    ma_dn: str
    ky: int
    roe: float | None = None
    roe_truoc: float | None = None
    nhan_to: list[DuPontFactor]
    dong_luc_chinh: DriverInfo | None = None
    ghi_chu: str = ""


class TrendRow(BaseModel):
    ma_so: str
    ten_chi_tieu: str
    gia_tri: float | None = None
    gia_tri_truoc: float | None = None
    chenh_lech: float | None = None
    ty_le_thay_doi: float | None = None


class StructureBase(BaseModel):
    ma_so: str
    ten: str
    gia_tri: float


class StructureRow(BaseModel):
    ma_so: str
    ten_chi_tieu: str
    gia_tri: float
    ty_trong: float | None = None


class StructureResponse(BaseModel):
    co_so: StructureBase
    dong: list[StructureRow]


class BenchmarkRow(BaseModel):
    ten_chi_so: str
    nhom: Literal["sinh_loi", "thanh_khoan", "don_bay", "van_hanh", "tang_truong", "dong_tien"]
    gia_tri: float | None = None
    trung_binh_peers: float | None = None
    chenh_lech: float | None = None
    xep_hang: int | None = None
    tren_tong: int
    danh_gia: Literal["tot_hon", "kem_hon", "tuong_duong", "khong_so_sanh"]


class BenchmarkResponse(BaseModel):
    ma_dn: str
    ky: int
    peers: list[str]
    chi_so: list[BenchmarkRow]
