"""
Bước 1 của pipeline: đọc PDF có chữ, PDF scan và Excel thành dữ liệu từng trang.

  Input : data/raw/{ma_dn}/{nam}/{ma_dn}_{nam}_{hop_nhat|rieng_le}_{loai}.pdf|xlsx (+ data/danh_muc_nguon.csv)
  Output: data/interim/pages.jsonl, data/interim/extract_log.csv

Thiết kế hướng đối tượng
  DocumentExtractor (ABC) ── PdfExtractor, ExcelExtractor      : mỗi định dạng một lớp, chọn qua ExtractorRegistry (đa hình)
  OcrEngine (ABC)         ── PaddleOcrEngine, TesseractOcrEngine, LazyOcr, OcrEngineFactory
  FileNameParser, SourceCatalog, UploadService, ExtractStep(PipelineStep)
"""
from __future__ import annotations

import os
import re
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, ClassVar

import pandas as pd
from pypdf import PdfReader

from core.base import PipelineStep
from core.config import DPI_OCR_MAC_DINH, NGUONG_KY_TU_TRANG_CO_CHU, RAW_DIR
from core.exceptions import InvalidInputError
from core.utils import TableIO, log
from modules.extract.schemas import FileInfo, PageResult

PDF_SUFFIX = {".pdf"}
EXCEL_SUFFIX = {".xlsx", ".xlsm", ".xls"}


# ---------------------------------------------------------------------------------------------------------------
# Tên tệp và danh mục nguồn
# ---------------------------------------------------------------------------------------------------------------
class FileNameParser:
    """Đọc quy ước đặt tên {ma_dn}_{nam}_{hop_nhat|rieng_le}_{loai}.pdf|xlsx."""

    MAU_TEN_TEP = re.compile(
        r"^(?P<ma_dn>[A-Za-z0-9]+)_(?P<nam>\d{4})_(?P<pham_vi>hop_nhat|rieng_le)(?:_(?P<loai>[A-Za-z0-9_]+))?"
        r"\.(?:pdf|xlsx|xlsm|xls)$", re.IGNORECASE)

    @classmethod
    def parse(cls, ten_tep: str) -> FileInfo:
        """Tách (mã doanh nghiệp, năm, phạm vi, loại). Ném ValueError nếu tên tệp không đúng quy ước."""
        m = cls.MAU_TEN_TEP.match(Path(ten_tep).name)
        if not m:
            raise ValueError(f"Tên tệp '{Path(ten_tep).name}' không đúng quy ước "
                             "{ma_dn}_{nam}_{hop_nhat|rieng_le}_{loai}.pdf|xlsx")
        return FileInfo(m["ma_dn"].upper(), m["nam"], m["pham_vi"].lower(), (m["loai"] or "bctc").lower())

    @classmethod
    def nam_bao_cao(cls, ten_tep: str) -> int | None:
        """Năm của báo cáo từ tên tệp; None nếu tên tệp không đúng quy ước."""
        try:
            return int(cls.parse(ten_tep).ky)
        except ValueError:
            return None

    @staticmethod
    def dat_ten(ma_dn: str, ky: str | int, pham_vi: str, suffix: str, loai: str = "bctc") -> str:
        return f"{str(ma_dn).upper()}_{ky}_{pham_vi}_{loai}{suffix.lower()}"


class SourceCatalog:
    """danh_muc_nguon.csv: {ten_tep: dòng}. Có thì ưu tiên hơn tên tệp."""

    def __init__(self, duong_dan: Path | None = None) -> None:
        self._dong: dict[str, dict] = {}
        if duong_dan and Path(duong_dan).exists():
            df = pd.read_csv(duong_dan, dtype=str).fillna("")
            self._dong = {r["ten_tep"]: r.to_dict() for _, r in df.iterrows() if r.get("ten_tep")}

    def thong_tin(self, duong_dan: Path) -> FileInfo:
        """Ưu tiên danh mục nguồn nếu có tệp; nếu không suy ra từ tên tệp."""
        dong = self._dong.get(duong_dan.name)
        if dong and dong.get("ma_dn") and dong.get("ky") and dong.get("pham_vi"):
            return FileInfo(dong["ma_dn"].upper(), str(dong["ky"]), dong["pham_vi"].lower())
        return FileNameParser.parse(duong_dan.name)


# ---------------------------------------------------------------------------------------------------------------
# OCR (đa hình theo engine)
# ---------------------------------------------------------------------------------------------------------------
class OcrEngine(ABC):
    """Một engine OCR: nhận ảnh PIL, trả (văn bản nhiều dòng, độ tin cậy trung bình hoặc None)."""

    ten: ClassVar[str] = "ocr"

    @abstractmethod
    def doc(self, anh) -> tuple[str, float | None]:
        ...

    def __call__(self, anh) -> tuple[str, float | None]:
        return self.doc(anh)


class OcrResultAdapter:
    """Đưa kết quả PaddleOCR 2.x/3.x về một dạng chung rồi gộp thành dòng theo toạ độ."""

    @staticmethod
    def chuan_hoa(ket_qua: Any) -> list[tuple[list, str, float]]:
        """[(hộp, chữ, điểm)] từ kết quả của các phiên bản PaddleOCR."""
        muc: list[tuple[list, str, float]] = []
        if not ket_qua:
            return muc
        for phan in ket_qua:
            if phan is None:
                continue
            try:                                   # PaddleOCR 3.x: đối tượng giống dict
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
            for dong in phan:                      # PaddleOCR 2.x: [hộp, (chữ, điểm)]
                try:
                    hop, (c, d) = dong
                    muc.append(([list(map(float, p)) for p in hop], str(c), float(d)))
                except (TypeError, ValueError):
                    continue
        return muc

    @staticmethod
    def gop_thanh_dong(muc: list[tuple[list, str, float]]) -> tuple[str, float | None]:
        """Gộp các đoạn chữ OCR thành từng dòng (trên xuống dưới, trái sang phải); ô cách nhau 2 dấu cách."""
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
        return van_ban, round(sum(t["diem"] for t in thong_tin) / len(thong_tin), 4)


class PaddleOcrEngine(OcrEngine):
    ten = "paddle"

    def __init__(self, ngon_ngu: str = "vi") -> None:
        from paddleocr import PaddleOCR
        self._bo_ocr = PaddleOCR(lang=ngon_ngu, enable_mkldnn=False, use_gpu=False, cpu_threads=1, show_log=False)

    def doc(self, anh) -> tuple[str, float | None]:
        import numpy as np
        mang = np.array(anh.convert("RGB"))
        ket_qua = self._bo_ocr.predict(mang) if hasattr(self._bo_ocr, "predict") else self._bo_ocr.ocr(mang, cls=True)
        return OcrResultAdapter.gop_thanh_dong(OcrResultAdapter.chuan_hoa(ket_qua))


class TesseractOcrEngine(OcrEngine):
    ten = "tesseract"

    def __init__(self, ngon_ngu: str | None = None) -> None:
        import pytesseract  # noqa: F401  # báo lỗi sớm nếu chưa cài
        self._ngon_ngu = ngon_ngu or os.getenv("FINAI_TESSERACT_LANG", "vie+eng")

    def doc(self, anh) -> tuple[str, float | None]:
        import pytesseract
        from pytesseract import Output
        du_lieu = pytesseract.image_to_data(anh.convert("RGB"), lang=self._ngon_ngu, config="--psm 6",
                                            output_type=Output.DICT)
        dong_theo_y: dict[tuple, list] = {}
        diem_tin_cay: list[float] = []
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
            khoa = (du_lieu.get("block_num", [0])[i], du_lieu.get("par_num", [0])[i], du_lieu.get("line_num", [0])[i])
            dong_theo_y.setdefault(khoa, []).append((du_lieu.get("left", [0])[i], chu))
        cac_dong = ["  ".join(chu for _, chu in sorted(items)) for _, items in sorted(dong_theo_y.items())]
        diem = round(sum(diem_tin_cay) / len(diem_tin_cay), 4) if diem_tin_cay else None
        return "\n".join(cac_dong), diem   # bản cũ nối bằng '\\n' dạng chữ nên cả trang thành một dòng


class OcrEngineFactory:
    """FINAI_OCR_BACKEND=auto (mặc định): ưu tiên PaddleOCR, chưa cài thì dùng Tesseract; hoặc ép paddle|tesseract."""

    @staticmethod
    def create(ngon_ngu: str = "vi") -> OcrEngine:
        backend = os.getenv("FINAI_OCR_BACKEND", "auto").strip().lower()
        if backend not in {"auto", "paddle", "tesseract"}:
            raise ValueError("FINAI_OCR_BACKEND chỉ nhận auto, paddle hoặc tesseract")
        if backend in {"auto", "paddle"}:
            try:
                return PaddleOcrEngine(ngon_ngu)
            except Exception as loi:  # noqa: BLE001
                if backend == "paddle":
                    raise RuntimeError("Không khởi tạo được PaddleOCR. Kiểm tra cài đặt/mô hình hoặc chọn "
                                       "FINAI_OCR_BACKEND=tesseract.") from loi
        try:
            return TesseractOcrEngine()
        except ImportError as loi:
            raise RuntimeError("Không có engine OCR. Cài PaddleOCR (pip install paddleocr paddlepaddle) "
                               "hoặc Tesseract + pytesseract (pip install pytesseract).") from loi


class LazyOcr(OcrEngine):
    """Khởi tạo OCR muộn: chỉ nạp engine khi gặp trang scan đầu tiên (PDF toàn chữ thì không tốn thời gian nạp)."""

    def __init__(self, nha_may=OcrEngineFactory.create) -> None:
        self._nha_may = nha_may
        self._engine: OcrEngine | None = None

    def doc(self, anh) -> tuple[str, float | None]:
        if self._engine is None:
            self._engine = self._nha_may()
        return self._engine(anh)


# ---------------------------------------------------------------------------------------------------------------
# Trình đọc tài liệu (đa hình theo định dạng)
# ---------------------------------------------------------------------------------------------------------------
class DocumentExtractor(ABC):
    """Đọc một tệp báo cáo thành danh sách 'trang' theo schema COT_PAGES. Lớp con khai báo suffix mình đọc được."""

    suffixes: ClassVar[set[str]] = set()
    dinh_dang: ClassVar[str] = ""

    def ho_tro(self, duong_dan: Path) -> bool:
        return duong_dan.suffix.lower() in self.suffixes

    @abstractmethod
    def extract(self, duong_dan: Path, thong_tin: FileInfo) -> PageResult:
        ...

    @staticmethod
    def _trang_trong(duong_dan: Path, thong_tin: FileInfo, so_trang: int, nguon: str) -> dict:
        return {"ma_dn": thong_tin.ma_dn, "ky": thong_tin.ky, "pham_vi": thong_tin.pham_vi, "tep": duong_dan.name,
                "trang": so_trang, "nguon_trich": nguon, "van_ban": "", "bang_tho": [], "do_tin_cay_ocr": None}

    @staticmethod
    def lam_sach_bang(cac_bang: list | None) -> list[list[list[str]]]:
        """Chuẩn hóa bảng: ô None thành chuỗi rỗng, gọn khoảng trắng, bỏ hàng trống hoàn toàn."""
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


class PdfExtractor(DocumentExtractor):
    """PDF: trang có lớp chữ lấy bằng pdfplumber; trang scan chạy OCR; trang lỗi vẫn ghi một dòng 'loi'."""

    suffixes = PDF_SUFFIX
    dinh_dang = "pdf"

    def __init__(self, ocr: OcrEngine | None = None, dpi: int = DPI_OCR_MAC_DINH) -> None:
        self._ocr = ocr
        self._dpi = dpi

    @staticmethod
    def trang_co_chu(van_ban: str) -> bool:
        """Trang có lớp chữ (đủ số ký tự) hay không. Trang không có chữ sẽ được chuyển sang OCR."""
        return len(re.sub(r"\s+", "", van_ban or "")) >= NGUONG_KY_TU_TRANG_CO_CHU

    def extract(self, duong_dan: Path, thong_tin: FileInfo) -> PageResult:
        import pdfplumber

        kq = PageResult()
        try:
            tong_so_trang = len(PdfReader(str(duong_dan)).pages)
        except Exception:  # noqa: BLE001
            tong_so_trang = 0
        try:
            with pdfplumber.open(str(duong_dan)) as pdf:
                so_trang_doc = len(pdf.pages)
                for so_trang in range(1, max(tong_so_trang, so_trang_doc) + 1):
                    dong = self._trang_trong(duong_dan, thong_tin, so_trang, "text")
                    trang = None
                    try:
                        if so_trang > so_trang_doc:
                            raise RuntimeError("pdfplumber không đọc được trang này")
                        trang = pdf.pages[so_trang - 1]
                        van_ban = trang.extract_text() or ""
                        if self.trang_co_chu(van_ban):
                            dong["van_ban"] = van_ban
                            dong["bang_tho"] = self.lam_sach_bang(trang.extract_tables())
                        else:
                            if self._ocr is None:
                                raise RuntimeError("trang scan nhưng chưa có hàm OCR")
                            anh = trang.to_image(resolution=self._dpi).original
                            van_ban_ocr, diem = self._ocr(anh)
                            dong.update(nguon_trich="ocr", van_ban=van_ban_ocr, do_tin_cay_ocr=diem)
                    except Exception as loi:  # noqa: BLE001
                        dong["nguon_trich"] = "loi"
                        kq.loi.append({"tep": duong_dan.name, "trang": so_trang, "loi": f"{type(loi).__name__}: {loi}"})
                    finally:
                        try:
                            trang.close()
                        except Exception:  # noqa: BLE001
                            pass
                    kq.trang.append(dong)
        except Exception as exc:  # noqa: BLE001
            log.error("Không mở được PDF %s bằng pdfplumber: %s", duong_dan.name, exc)
        return kq


class ExcelExtractor(DocumentExtractor):
    """Excel: mỗi sheet thành một 'trang'; mỗi hàng thành một dòng chữ (ô cách nhau 2 dấu cách) để bước clean
    dùng chung bộ tách dòng với PDF, kèm bảng thô để giữ ranh giới cột."""

    suffixes = EXCEL_SUFFIX
    dinh_dang = "excel"

    @staticmethod
    def _chuoi_o(o) -> str:
        if o is None or (isinstance(o, float) and pd.isna(o)):
            return ""
        if isinstance(o, float) and o.is_integer():
            return f"{int(o):,}".replace(",", ".")      # 1234567.0 -> 1.234.567 (đúng quy ước số Việt Nam)
        return re.sub(r"\s+", " ", str(o)).strip()

    def extract(self, duong_dan: Path, thong_tin: FileInfo) -> PageResult:
        kq = PageResult()
        try:
            cac_sheet = pd.read_excel(duong_dan, sheet_name=None, header=None, dtype=object)
        except Exception as loi:  # noqa: BLE001
            kq.loi.append({"tep": duong_dan.name, "trang": 0, "loi": f"{type(loi).__name__}: {loi}"})
            return kq
        for so_trang, (ten_sheet, df) in enumerate(cac_sheet.items(), start=1):
            dong = self._trang_trong(duong_dan, thong_tin, so_trang, "excel")
            hang_chuoi = [[self._chuoi_o(o) for o in r] for r in df.itertuples(index=False)]
            hang_chuoi = [h for h in hang_chuoi if any(h)]
            dong["van_ban"] = "\n".join("  ".join(o for o in h if o) for h in hang_chuoi)
            dong["bang_tho"] = [hang_chuoi] if hang_chuoi else []
            dong["do_tin_cay_ocr"] = None
            kq.trang.append(dong)
        return kq


class ExtractorRegistry:
    """Chọn lớp đọc theo đuôi tệp (đa hình): thêm định dạng mới chỉ cần đăng ký thêm một DocumentExtractor."""

    def __init__(self, cac_extractor: list[DocumentExtractor]) -> None:
        self._ds = list(cac_extractor)

    def chon(self, duong_dan: Path) -> DocumentExtractor:
        for e in self._ds:
            if e.ho_tro(duong_dan):
                return e
        raise ValueError(f"Chưa hỗ trợ định dạng '{duong_dan.suffix}' ({duong_dan.name})")

    @classmethod
    def mac_dinh(cls, ocr: OcrEngine | None = None) -> "ExtractorRegistry":
        return cls([PdfExtractor(ocr or LazyOcr()), ExcelExtractor()])


# ---------------------------------------------------------------------------------------------------------------
# Tải lên và bước pipeline
# ---------------------------------------------------------------------------------------------------------------
class UploadService:
    """Nhận tệp tải lên qua API: kiểm tra, đặt tên chuẩn và xếp vào data/raw/{ma_dn}/{năm}/."""

    DUNG_LUONG_TOI_DA = 100 * 1024 * 1024

    def __init__(self, thu_muc_raw: Path | None = None) -> None:
        self._raw = Path(thu_muc_raw or RAW_DIR)

    def luu(self, ten_goc: str, noi_dung_tep, ma_dn: str, ky: str, pham_vi: str = "hop_nhat") -> dict:
        suffix = Path(ten_goc or "").suffix.lower()
        if suffix not in PDF_SUFFIX | EXCEL_SUFFIX:
            raise InvalidInputError("Chỉ nhận tệp .pdf hoặc .xlsx/.xls")
        ma_dn = (ma_dn or "").strip().upper()
        if not re.fullmatch(r"[A-Z0-9]{1,10}", ma_dn):
            raise InvalidInputError("Mã doanh nghiệp chỉ gồm chữ/số (tối đa 10 ký tự)")
        if not re.fullmatch(r"20\d{2}", str(ky).strip()):
            raise InvalidInputError("Năm báo cáo không hợp lệ (ví dụ 2024)")
        if pham_vi not in ("hop_nhat", "rieng_le"):
            raise InvalidInputError("pham_vi phải là hop_nhat hoặc rieng_le")
        ten_moi = FileNameParser.dat_ten(ma_dn, ky, pham_vi, suffix)
        dich = self._raw / ma_dn / str(ky).strip() / ten_moi
        dich.parent.mkdir(parents=True, exist_ok=True)
        tong = 0
        with dich.open("wb") as f:
            while True:
                khoi = noi_dung_tep.read(1024 * 1024)
                if not khoi:
                    break
                tong += len(khoi)
                if tong > self.DUNG_LUONG_TOI_DA:
                    f.close()
                    dich.unlink(missing_ok=True)
                    raise InvalidInputError("Tệp vượt quá 100 MB")
                f.write(khoi)
        return {"ten_tep": ten_moi, "dinh_dang": "pdf" if suffix in PDF_SUFFIX else "excel", "kich_thuoc": tong,
                "ma_dn": ma_dn, "ky": str(ky).strip(), "pham_vi": pham_vi}

    def liet_ke(self) -> list[dict]:
        ra = []
        for p in sorted(self._raw.rglob("*")):
            if not p.is_file() or p.suffix.lower() not in PDF_SUFFIX | EXCEL_SUFFIX:
                continue
            try:
                tt = FileNameParser.parse(p.name)
            except ValueError:
                continue
            ra.append({"ten_tep": p.name, "ma_dn": tt.ma_dn, "ky": tt.ky, "pham_vi": tt.pham_vi,
                       "dinh_dang": "pdf" if p.suffix.lower() in PDF_SUFFIX else "excel", "kich_thuoc": p.stat().st_size})
        return ra


class ExtractStep(PipelineStep):
    """Quét data/raw, đọc mọi PDF/Excel, ghi pages.jsonl và extract_log.csv (checkpoint sau mỗi tệp)."""

    ten_buoc = "extract"

    def __init__(self, registry: ExtractorRegistry | None = None) -> None:
        super().__init__()
        self._registry = registry or ExtractorRegistry.mac_dinh()

    def execute(self, thu_muc_raw: Path | None = None, thu_muc_ra: Path | None = None,
                duong_danh_muc: Path | None = None, **_) -> dict:
        from core.config import DANH_MUC_PATH, INTERIM_DIR
        thu_muc_raw, thu_muc_ra = Path(thu_muc_raw or RAW_DIR), Path(thu_muc_ra or INTERIM_DIR)
        danh_muc = SourceCatalog(duong_danh_muc or DANH_MUC_PATH)
        cac_tep = sorted(p for p in Path(thu_muc_raw).rglob("*") if p.suffix.lower() in PDF_SUFFIX | EXCEL_SUFFIX)
        if not cac_tep:
            raise FileNotFoundError(f"Không thấy tệp PDF/Excel nào trong {thu_muc_raw}")

        tat_ca_trang: list[dict] = []
        nhat_ky: list[dict] = []
        for tep in cac_tep:
            try:
                thong_tin = danh_muc.thong_tin(tep)
                reader = self._registry.chon(tep)
            except ValueError as loi:
                self.log.error("Bỏ qua %s: %s", tep.name, loi)
                nhat_ky.append({"tep": tep.name, "ghi_chu": f"bỏ qua: {loi}"})
                continue
            self.log.info("Đang đọc %s ...", tep.name)
            kq = reader.extract(tep, thong_tin)
            tat_ca_trang.extend(kq.trang)
            nhat_ky.append({
                "tep": tep.name, **thong_tin.as_dict(), "so_trang_pdf": len(kq.trang), "so_dong_ghi": len(kq.trang),
                "so_trang_text": sum(t["nguon_trich"] in ("text", "excel") for t in kq.trang),
                "so_trang_ocr": sum(t["nguon_trich"] == "ocr" for t in kq.trang),
                "so_trang_loi": len(kq.loi),
                "trang_loi": "; ".join(f"{e['trang']}: {e['loi']}" for e in kq.loi), "ghi_chu": ""})
            # Checkpoint sau mỗi tệp: nếu tệp sau lỗi/bị dừng, dữ liệu đã xử lý vẫn nằm trên đĩa.
            TableIO.ghi_jsonl(thu_muc_ra / "pages.jsonl", tat_ca_trang)
            TableIO.ghi_csv(thu_muc_ra / "extract_log.csv", pd.DataFrame(nhat_ky))
        return {"so_tep": len(cac_tep), "so_trang": len(tat_ca_trang),
                "so_trang_ocr": sum(t["nguon_trich"] == "ocr" for t in tat_ca_trang),
                "so_trang_loi": sum(t["nguon_trich"] == "loi" for t in tat_ca_trang)}
