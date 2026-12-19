"""API tải lên và liệt kê tệp báo cáo."""
from __future__ import annotations

from fastapi import APIRouter, File, Form, UploadFile

from modules.extract.schemas import FileItem, UploadResponse
from modules.extract.services import UploadService

router = APIRouter(prefix="/extract", tags=["extract"])
_dich_vu = UploadService()


@router.post("/upload", response_model=UploadResponse)
def tai_len(file: UploadFile = File(...), ma_dn: str = Form(...), ky: str = Form(...),
            pham_vi: str = Form("hop_nhat")) -> dict:
    """Tải lên PDF / Excel BCTC; tệp được đặt tên chuẩn và xếp vào data/raw/{ma_dn}/{năm}/."""
    return _dich_vu.luu(file.filename or "", file.file, ma_dn, ky, pham_vi)


@router.get("/files", response_model=list[FileItem])
def danh_sach_tep() -> list[dict]:
    """Danh sách tệp báo cáo đang có trong data/raw."""
    return _dich_vu.liet_ke()
