"""
Đọc PDF có chữ và PDF scan thành dữ liệu từng trang (chữ + bảng thô), giữ nguồn, chưa sửa gì.
  Input : data/raw/{ma_dn}/{nam}/{ma_dn}_{nam}_{hop_nhat|rieng_le}_{loai}.pdf (+ data/danh_muc_nguon.csv)
  Output: data/interim/pages.jsonl, data/interim/extract_log.csv
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Callable

from pypdf import PdfReader
import pandas as pd

from core.config import DPI_OCR_MAC_DINH, NGUONG_KY_TU_TRANG_CO_CHU
from core.utils import ghi_csv, ghi_jsonl, log

# Mẫu tên tệp: {ma_dn}_{nam}_{hop_nhat|rieng_le}_{loai}.pdf
MAU_TEN_TEP = re.compile(
    r"^(?P<ma_dn>[A-Za-z0-9]+)_(?P<nam>\d{4})_(?P<pham_vi>hop_nhat|rieng_le)(?:_(?P<loai>[A-Za-z0-9_]+))?\.pdf$",
    re.IGNORECASE,
)


def doc_ten_tep(ten_tep: str) -> dict:
    """Tách thông tin (mã doanh nghiệp, năm, phạm vi, loại) từ tên tệp PDF theo quy ước đặt tên.

    Ném ValueError nếu tên tệp không đúng quy ước.
    """
    stem = Path(ten_tep).stem
    m = MAU_TEN_TEP.match(Path(ten_tep).name)
    if not m:
        raise ValueError(
            f"Tên tệp '{Path(ten_tep).name}' không đúng quy ước {{ma_dn}}_{{nam}}_{{hop_nhat|rieng_le}}_{{loai}}.pdf"
        )
    if m:
        return {
            "ma_dn": m["ma_dn"].upper(),
            "ky": m["nam"],
            "pham_vi": m["pham_vi"].lower(),
            "loai": (m["loai"] or "bctc").lower(),
        }

    # Tìm mã doanh nghiệp (các chữ cái đứng đầu)
    match_dn = re.match(r"^([A-Za-z0-9]+)", stem)
    ma_dn = match_dn.group(1).upper() if match_dn else "UNKNOWN"
    
    # Tìm năm (4 chữ số 20xx)
    match_nam = re.search(r"(20\d{2})", stem)
    ky = match_nam.group(1) if match_nam else "2023"
    
    # Tìm phạm vi
    stem_lower = stem.lower()
    if "rieng" in stem_lower or "separate" in stem_lower:
        pham_vi = "rieng_le"
    else:
        pham_vi = "hop_nhat"
        
    return {"ma_dn": ma_dn, "ky": ky, "pham_vi": pham_vi, "loai": "bctc"}
    


def nam_bao_cao(ten_tep: str) -> int | None:
    """Lấy năm của báo cáo từ tên tệp; trả về None nếu tên tệp không đúng quy ước."""
    try:
        return int(doc_ten_tep(ten_tep)["ky"])
    except ValueError:
        return None


def doc_danh_muc(duong_dan: Path | None) -> dict[str, dict]:
    """Đọc danh_muc_nguon.csv thành từ điển {ten_tep: dòng}. Không có tệp thì trả về {}.

    Các cột mong đợi: ma_dn, ky, pham_vi, loai_bao_cao, url, ngay_truy_cap, ten_tep.
    """
    if not duong_dan or not Path(duong_dan).exists():
        return {}
    df = pd.read_csv(duong_dan, dtype=str).fillna("")
    return {r["ten_tep"]: r.to_dict() for _, r in df.iterrows() if r.get("ten_tep")}


def xac_dinh_thong_tin_tep(duong_dan: Path, danh_muc: dict[str, dict]) -> dict:
    """Xác định (ma_dn, ky, pham_vi) của một tệp PDF.

    Ưu tiên danh_muc_nguon.csv nếu tệp có trong đó; nếu không thì suy ra từ tên tệp.
    """
    dong = danh_muc.get(duong_dan.name)
    if dong and dong.get("ma_dn") and dong.get("ky") and dong.get("pham_vi"):
        return {"ma_dn": dong["ma_dn"].upper(), "ky": str(dong["ky"]), "pham_vi": dong["pham_vi"].lower()}
    return doc_ten_tep(duong_dan.name)


def trang_co_chu(van_ban: str) -> bool:
    """Trang có lớp chữ hay không (đủ số ký tự). Trang không có chữ sẽ được chuyển sang OCR."""
    return len(re.sub(r"\s+", "", van_ban or "")) >= NGUONG_KY_TU_TRANG_CO_CHU


def lam_sach_bang(cac_bang: list | None) -> list[list[list[str]]]:
    """Chuẩn hóa các bảng pdfplumber trả về: ô None thành chuỗi rỗng, gọn khoảng trắng, bỏ hàng trống hoàn toàn."""
    ket_qua = []
    for bang in cac_bang or []:
        bang_sach = []
        for hang in bang:
            o_sach = ["" if o is None else re.sub(r"\s+", " ", str(o)).strip() for o in hang]
            if any(o_sach):
                bang_sach.append(o_sach)
        if bang_sach:
            ket_qua.append(bang_sach)
    return ket_qua


def _chuan_hoa_ket_qua_ocr(ket_qua: Any) -> list[tuple[list, str, float]]:
    """Đưa kết quả của các phiên bản PaddleOCR (2.x và 3.x) về một dạng chung: [(hộp, chữ, điểm)]."""
    muc: list[tuple[list, str, float]] = []
    if not ket_qua:
        return muc
    for phan in ket_qua:
        if phan is None:
            continue
        # PaddleOCR 3.x: đối tượng giống dict có rec_texts / rec_scores / rec_polys
        try:
            chu = phan["rec_texts"]
            diem = phan["rec_scores"]
            hop = None
            for khoa in ("rec_polys", "dt_polys"):
                try:
                    hop = phan[khoa]
                    break
                except (KeyError, TypeError):
                    continue
            for i, c in enumerate(chu):
                h = [list(map(float, p)) for p in hop[i]] if hop is not None else [[0, i], [1, i], [1, i + 1], [0, i + 1]]
                muc.append((h, str(c), float(diem[i])))
            continue
        except (KeyError, TypeError, IndexError):
            pass
        # PaddleOCR 2.x: danh sách [hộp, (chữ, điểm)]
        for dong in phan:
            try:
                hop, (c, d) = dong
                muc.append(([list(map(float, p)) for p in hop], str(c), float(d)))
            except (TypeError, ValueError):
                continue
    return muc


def _gop_thanh_dong(muc: list[tuple[list, str, float]]) -> tuple[str, float | None]:
    """Gộp các đoạn chữ OCR thành từng dòng theo toạ độ (trên xuống dưới, trái sang phải).

    Trả về (văn bản nhiều dòng, độ tin cậy trung bình). Các ô cách nhau 2 dấu cách để giữ ranh giới cột.
    """
    if not muc:
        return "", None
    thong_tin = []
    for hop, chu, diem in muc:
        ys = [p[1] for p in hop]
        xs = [p[0] for p in hop]
        thong_tin.append({"y": sum(ys) / len(ys), "x": min(xs), "cao": max(ys) - min(ys), "chu": chu, "diem": diem})
    thong_tin.sort(key=lambda t: (t["y"], t["x"]))
    cac_dong: list[list[dict]] = []
    for t in thong_tin:
        if cac_dong:
            y_dong = sum(u["y"] for u in cac_dong[-1]) / len(cac_dong[-1])
            if abs(t["y"] - y_dong) <= max(4.0, 0.6 * t["cao"]):
                cac_dong[-1].append(t)
                continue
        cac_dong.append([t])
    van_ban = "\n".join("  ".join(u["chu"] for u in sorted(dong, key=lambda u: u["x"])) for dong in cac_dong)
    diem_tb = sum(t["diem"] for t in thong_tin) / len(thong_tin)
    return van_ban, round(diem_tb, 4)


def khoi_tao_ocr(ngon_ngu: str = "vi") -> Callable[[Any], tuple[str, float | None]]:
    """Khởi tạo OCR miễn phí.

    FINAI_OCR_BACKEND=auto (mặc định): ưu tiên PaddleOCR; nếu chưa cài thì dùng Tesseract.
    FINAI_OCR_BACKEND=paddle hoặc tesseract: ép chọn một engine.
    Lưu ý: Tesseract cần cài chương trình hệ thống và gói ngôn ngữ vie, eng.
    """
    import os

    backend = os.getenv("FINAI_OCR_BACKEND", "auto").strip().lower()
    if backend not in {"auto", "paddle", "tesseract"}:
        raise ValueError("FINAI_OCR_BACKEND chỉ nhận auto, paddle hoặc tesseract")

    if backend in {"auto", "paddle"}:
        try:
            from paddleocr import PaddleOCR
            import numpy as np
            bo_ocr = PaddleOCR(
                lang=ngon_ngu,
                enable_mkldnn=False,
                use_gpu=False,
                cpu_threads=1,
                show_log=False,
            )

            def ham_paddle(anh):
                mang = np.array(anh.convert("RGB"))
                if hasattr(bo_ocr, "predict"):
                    ket_qua = bo_ocr.predict(mang)
                else:
                    ket_qua = bo_ocr.ocr(mang, cls=True)
                return _gop_thanh_dong(_chuan_hoa_ket_qua_ocr(ket_qua))
            return ham_paddle
        except Exception as loi:
            if backend == "paddle":
                raise RuntimeError(
                    "Không khởi tạo được PaddleOCR. Kiểm tra cài đặt/mô hình hoặc chọn "
                    "FINAI_OCR_BACKEND=tesseract."
                ) from loi

    try:
        import pytesseract
        from pytesseract import Output
    except ImportError as loi:
        raise RuntimeError(
            "Không có engine OCR. Cài PaddleOCR (pip install paddleocr paddlepaddle) "
            "hoặc Tesseract + pytesseract (pip install pytesseract)."
        ) from loi

    ngon_ngu_tesseract = os.getenv("FINAI_TESSERACT_LANG", "vie+eng")

    def ham_tesseract(anh):
        du_lieu = pytesseract.image_to_data(
            anh.convert("RGB"), lang=ngon_ngu_tesseract, config="--psm 6",
            output_type=Output.DICT
        )
        dong_theo_y = {}
        diem_tin_cay = []
        for i, chu in enumerate(du_lieu.get("text", [])):
            chu = str(chu).strip()
            if not chu:
                continue
            try:
                conf = float(du_lieu["conf"][i])
            except (ValueError, TypeError, KeyError):
                conf = -1
            if conf >= 0:
                diem_tin_cay.append(conf / 100.0)
            key = (du_lieu.get("block_num", [0])[i], du_lieu.get("par_num", [0])[i],
                   du_lieu.get("line_num", [0])[i])
            dong_theo_y.setdefault(key, []).append((du_lieu.get("left", [0])[i], chu))
        cac_dong = ["  ".join(chu for _, chu in sorted(items)) for _, items in sorted(dong_theo_y.items())]
        van_ban = "\\n".join(cac_dong)
        diem = round(sum(diem_tin_cay) / len(diem_tin_cay), 4) if diem_tin_cay else None
        return van_ban, diem

    return ham_tesseract


class BoOCRLuoi:
    """Khởi tạo OCR muộn: chỉ nạp PaddleOCR khi gặp trang scan đầu tiên (PDF toàn chữ thì không tốn thời gian nạp)."""

    def __init__(self, khoi_tao: Callable[[], Callable] = khoi_tao_ocr):
        self._khoi_tao = khoi_tao
        self._ham = None

    def __call__(self, anh):
        if self._ham is None:
            self._ham = self._khoi_tao()
        return self._ham(anh)


def trich_xuat_pdf(duong_dan: Path, thong_tin: dict, ham_ocr: Callable | None = None,
                   dpi: int = DPI_OCR_MAC_DINH) -> tuple[list[dict], list[dict]]:
    """Đọc một tệp PDF thành danh sách dữ liệu từng trang.

    - Trang có lớp chữ: lấy chữ và bảng bằng pdfplumber (nguon_trich = "text").
    - Trang không có chữ (scan): chạy OCR (nguon_trich = "ocr"), bảng để trống, bảng sẽ được dựng lại từ các dòng chữ ở bước clean.
    - Trang lỗi: vẫn ghi một dòng (nguon_trich = "loi") để số dòng luôn bằng số trang PDF.

    Trả về (danh sách trang, danh sách lỗi).
    """
    import pdfplumber

    cac_trang: list[dict] = []
    cac_loi: list[dict] = []
    # Đếm số trang thực tế bằng pypdf trước để đảm bảo không mất dòng
    try:
        reader = PdfReader(str(duong_dan))
        tong_so_trang = len(reader.pages)
    except Exception:
        tong_so_trang = 0

    try:
        with pdfplumber.open(str(duong_dan)) as pdf:
            so_trang_doc = len(pdf.pages)
            for so_trang in range(1, max(tong_so_trang, so_trang_doc) + 1):
                dong = {
                    "ma_dn": thong_tin["ma_dn"], "ky": thong_tin["ky"], "pham_vi": thong_tin["pham_vi"],
                    "tep": duong_dan.name, "trang": so_trang, "nguon_trich": "text",
                    "van_ban": "", "bang_tho": [], "do_tin_cay_ocr": None,
                }
                try:
                    if so_trang > so_trang_doc:
                        raise RuntimeError("pdfplumber không đọc được trang này")
                    
                    trang = pdf.pages[so_trang - 1]
                    van_ban = trang.extract_text() or ""
                    if trang_co_chu(van_ban):
                        dong["van_ban"] = van_ban
                        dong["bang_tho"] = lam_sach_bang(trang.extract_tables())
                    else:
                        if ham_ocr is None:
                            raise RuntimeError("trang scan nhưng chưa có hàm OCR")
                        anh = trang.to_image(resolution=dpi).original
                        van_ban_ocr, diem = ham_ocr(anh)
                        dong["nguon_trich"] = "ocr"
                        dong["van_ban"] = van_ban_ocr
                        dong["do_tin_cay_ocr"] = diem
                except Exception as loi:
                    dong["nguon_trich"] = "loi"
                    cac_loi.append({"tep": duong_dan.name, "trang": so_trang, "loi": f"{type(loi).__name__}: {loi}"})
                finally:
                    # Giải phóng bộ nhớ layout từng trang
                    try:
                        trang.close()
                    except Exception:
                        pass
                cac_trang.append(dong)
    except Exception as exc:
        log.error("Không mở được PDF %s bằng pdfplumber: %s", duong_dan.name, exc)
    
    return cac_trang, cac_loi


def trich_xuat_thu_muc(thu_muc_raw: Path, thu_muc_ra: Path, duong_danh_muc: Path | None = None,
                       ham_ocr: Callable | None = None) -> dict:
    """Quét toàn bộ thư mục data/raw, trích xuất mọi PDF, ghi pages.jsonl và extract_log.csv.

    Trả về thống kê (số tệp, số trang, số trang scan, số trang lỗi).
    """
    danh_muc = doc_danh_muc(duong_danh_muc)
    cac_pdf = sorted(Path(thu_muc_raw).rglob("*.pdf"))
    if not cac_pdf:
        raise FileNotFoundError(f"Không thấy tệp PDF nào trong {thu_muc_raw}")
    if ham_ocr is None:
        ham_ocr = BoOCRLuoi()

    tat_ca_trang: list[dict] = []
    nhat_ky: list[dict] = []
    for pdf in cac_pdf:
        try:
            thong_tin = xac_dinh_thong_tin_tep(pdf, danh_muc)
        except ValueError as loi:
            log.error("Bỏ qua %s: %s", pdf.name, loi)
            nhat_ky.append({"tep": pdf.name, "ghi_chu": f"bỏ qua: {loi}"})
            continue
        log.info("Đang đọc %s ...", pdf.name)
        trang, loi_trang = trich_xuat_pdf(pdf, thong_tin, ham_ocr)
        tat_ca_trang.extend(trang)
        nhat_ky.append({
            "tep": pdf.name, **thong_tin, "so_trang_pdf": len(trang), "so_dong_ghi": len(trang),
            "so_trang_text": sum(t["nguon_trich"] == "text" for t in trang),
            "so_trang_ocr": sum(t["nguon_trich"] == "ocr" for t in trang),
            "so_trang_loi": len(loi_trang),
            "trang_loi": "; ".join(f"{e['trang']}: {e['loi']}" for e in loi_trang), "ghi_chu": "",
        })
        # Checkpoint sau mỗi PDF: nếu tệp sau bị lỗi hoặc quá trình bị dừng,
        # dữ liệu các PDF đã xử lý trước đó vẫn được ghi ra đĩa.
        ghi_jsonl(Path(thu_muc_ra) / "pages.jsonl", tat_ca_trang)
        ghi_csv(Path(thu_muc_ra) / "extract_log.csv", pd.DataFrame(nhat_ky))
    so_dong = len(tat_ca_trang)
    return {"so_tep": len(cac_pdf), "so_trang": so_dong,
            "so_trang_ocr": sum(t["nguon_trich"] == "ocr" for t in tat_ca_trang),
            "so_trang_loi": sum(t["nguon_trich"] == "loi" for t in tat_ca_trang)}
