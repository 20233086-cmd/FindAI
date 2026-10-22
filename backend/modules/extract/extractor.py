"""Trích xuất nguyên trạng nội dung PDF thành một bản ghi cho mỗi trang."""
from __future__ import annotations

import csv
import json
import logging
import math
import os
import re
import tempfile
import unicodedata
import collections
import collections.abc
from dataclasses import dataclass
from importlib import metadata as importlib_metadata
from pathlib import Path
from typing import Any, Optional

import pandas as pd
import pdfplumber
from pypdf import PdfReader

LOGGER = logging.getLogger(__name__)

# Thứ tự trường đã được chốt trong docs/schema.md; không tự ý thêm trường.
PAGE_FIELDS = [
    "ma_dn",
    "ky",
    "pham_vi",
    "tep",
    "trang",
    "nguon_trich",
    "van_ban",
    "bang_tho",
    "do_tin_cay_ocr",
]
LOG_FIELDS = [
    "tep",
    "so_trang",
    "so_trang_scan",
    "so_trang_ocr",
    "so_trang_loi",
    "trang_loi",
    "thong_bao",
]
CATALOG_REQUIRED = {
    "ma_dn",
    "ky",
    "loai_bao_cao",
    "url",
    "ngay_truy_cap",
    "ten_tep",
}


@dataclass(frozen=True)
class ExtractConfig:
    """Đường dẫn và thiết lập trích xuất; OCR chỉ khởi tạo khi gặp trang scan."""

    raw_dir: Path
    interim_dir: Path
    catalog_path: Optional[Path] = None
    use_ocr: bool = True
    text_min_chars: int = 1
    render_dpi: int = 220
    language: str = "vi"


class Extractor:
    """Đọc PDF bằng pdfplumber, đếm trang bằng pypdf và giữ nguyên nguồn."""

    def __init__(self, config: ExtractConfig):
        self.config = config
        self._ocr_engine: Any = None
        self._ocr_version: Optional[int] = None
        self._ocr_init_error: Optional[str] = None
        self._catalog_by_name: dict[str, dict[str, str]] = {}
        self._ambiguous_catalog_names: set[str] = set()
        self._catalog_by_path: dict[str, dict[str, str]] = {}
        if config.catalog_path and config.catalog_path.is_file():
            self._load_catalog(config.catalog_path)
        elif config.catalog_path:
            LOGGER.info("Không thấy danh mục %s; sẽ suy ra metadata từ đường dẫn/tên tệp.", config.catalog_path)

    def _load_catalog(self, path: Path) -> None:
        """Đọc danh mục CSV UTF-8 hoặc UTF-8-BOM; pham_vi/duong_dan là tùy chọn."""
        try:
            table = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
        except Exception as exc:
            raise ValueError(f"Không đọc được danh mục nguồn {path}: {exc}") from exc
        table.columns = [str(column).strip() for column in table.columns]

        headers = {str(column).strip() for column in table.columns}
        missing = CATALOG_REQUIRED - headers
        if missing:
            raise ValueError(
                "Danh mục nguồn thiếu cột bắt buộc: " + ", ".join(sorted(missing))
            )

        for raw_row in table.to_dict(orient="records"):
            row = {
                str(key).strip(): ("" if value is None else str(value).strip())
                for key, value in raw_row.items()
            }
            filename = Path(row.get("ten_tep", "")).name.casefold()
            if filename:
                if filename in self._catalog_by_name:
                    self._ambiguous_catalog_names.add(filename)
                else:
                    self._catalog_by_name[filename] = row

            normalized_path = row.get("duong_dan", "").replace("\\", "/").strip("./").casefold()
            if normalized_path:
                if normalized_path in self._catalog_by_path:
                    raise ValueError(f"Danh mục nguồn có duong_dan bị trùng: {normalized_path}")
                self._catalog_by_path[normalized_path] = row

    @staticmethod
    def _ascii(value: str) -> str:
        """Bỏ dấu để nhận diện các cách ghi phạm vi báo cáo trong danh mục."""
        normalized = unicodedata.normalize("NFKD", value)
        return "".join(character for character in normalized if not unicodedata.combining(character))

    def _catalog_row(self, relative_path: str) -> Optional[dict[str, str]]:
        """Tìm dòng danh mục theo đường dẫn tương đối trước, rồi mới theo tên tệp."""
        normalized_path = relative_path.replace("\\", "/").strip("./").casefold()
        row = self._catalog_by_path.get(normalized_path)
        if row is not None:
            return row

        filename = Path(relative_path).name.casefold()
        if filename in self._ambiguous_catalog_names:
            raise ValueError(
                f"Tên tệp {Path(relative_path).name!r} xuất hiện nhiều lần trong danh mục; "
                "hãy thêm cột duong_dan để phân biệt."
            )
        return self._catalog_by_name.get(filename)

    def _metadata(self, pdf_path: Path) -> tuple[str, str, str]:
        """Lấy mã doanh nghiệp, kỳ và phạm vi từ danh mục hoặc đường dẫn/tên PDF."""
        relative_path = pdf_path.relative_to(self.config.raw_dir.resolve()).as_posix()
        row = self._catalog_row(relative_path) or {}
        parts = Path(relative_path).parts

        ma_dn = row.get("ma_dn", "").strip().upper()
        if not ma_dn:
            # Hỗ trợ cả data/raw/FPT/2024/file.pdf lẫn Data_FindAI/FPT/file.pdf.
            if len(parts) >= 3 and re.fullmatch(r"20\d{2}", parts[1]):
                ma_dn = parts[0].strip().upper()
            elif len(parts) >= 2:
                ma_dn = parts[0].strip().upper()
            else:
                prefix = re.match(r"([A-Za-z][A-Za-z0-9.-]*)[_-]", pdf_path.stem)
                ma_dn = prefix.group(1).upper() if prefix else ""

        ky = row.get("ky", "").strip()
        if not ky:
            year_directory = next(
                (part for part in parts[:-1] if re.fullmatch(r"20\d{2}", part)),
                "",
            )
            year_match = re.search(r"(?<!\d)(20\d{2})(?!\d)", pdf_path.stem)
            ky = year_directory or (year_match.group(1) if year_match else "")

        raw_scope = row.get("pham_vi", "").strip()
        normalized_scope = re.sub(r"[^a-z]", "", self._ascii(raw_scope).lower())
        filename = re.sub(r"[^a-z]", "", self._ascii(pdf_path.stem).lower())
        if "hopnhat" in normalized_scope or "consolidated" in normalized_scope:
            pham_vi = "hop_nhat"
        elif "riengle" in normalized_scope or "separate" in normalized_scope:
            pham_vi = "rieng_le"
        elif raw_scope:
            raise ValueError(f"pham_vi không hợp lệ trong danh mục nguồn: {raw_scope!r}")
        elif "riengle" in filename or "separate" in filename:
            pham_vi = "rieng_le"
        elif "hopnhat" in filename or "consolidated" in filename:
            pham_vi = "hop_nhat"
        else:
            # Nhiệm vụ này chỉ nhận BCTC hợp nhất khi tên tệp không nói khác.
            pham_vi = "hop_nhat"

        if not ma_dn or not re.fullmatch(r"20\d{2}", ky):
            raise ValueError(
                f"Không xác định được ma_dn/ky cho {relative_path}. "
                "Đặt PDF dưới raw/{ma_dn}/{nam}/ hoặc bổ sung danh_muc_nguon.csv."
            )
        return ma_dn, ky, pham_vi

    @staticmethod
    def _page_count(pdf_path: Path) -> int:
        """Đếm trang độc lập với bước trích xuất để không mất trang khi PDF lỗi."""
        with pdf_path.open("rb") as source:
            reader = PdfReader(source, strict=False)
            if reader.is_encrypted:
                try:
                    reader.decrypt("")
                except Exception as exc:
                    raise ValueError("PDF được mã hóa và không mở được bằng mật khẩu rỗng") from exc
                if reader.is_encrypted:
                    raise ValueError("PDF được mã hóa; cần bản PDF không khóa để trích xuất")
            return len(reader.pages)

    def _get_ocr(self) -> Any:
        """Khởi tạo PaddleOCR phù hợp API 2.x/3.x khi thực sự cần OCR."""
        if self._ocr_engine is not None:
            return self._ocr_engine
        if self._ocr_init_error:
            raise RuntimeError(self._ocr_init_error)

        # Một số phụ thuộc PaddleOCR 2.x vẫn tham chiếu alias đã chuyển sang collections.abc.
        for legacy_name in ("Mapping", "MutableMapping", "Sequence", "Iterable"):
            if not hasattr(collections, legacy_name):
                setattr(collections, legacy_name, getattr(collections.abc, legacy_name))

        try:
            from paddleocr import PaddleOCR
        except ImportError as exc:
            message = (
                "Gặp trang scan nhưng chưa cài PaddleOCR/PaddlePaddle. "
                "Xem README_TV1_EXTRACT.md để cài đúng bộ cho macOS Intel."
            )
            self._ocr_init_error = message
            raise RuntimeError(message) from exc

        try:
            try:
                version = importlib_metadata.version("paddleocr")
                match = re.match(r"\s*(\d+)", version)
                self._ocr_version = int(match.group(1)) if match else None
            except importlib_metadata.PackageNotFoundError:
                self._ocr_version = None

            if self._ocr_version is not None and self._ocr_version >= 3:
                self._ocr_engine = PaddleOCR(
                    lang=self.config.language,
                    use_doc_orientation_classify=False,
                    use_doc_unwarping=False,
                    use_textline_orientation=False,
                )
            else:
                self._ocr_engine = PaddleOCR(
                    use_angle_cls=True,
                    lang=self.config.language,
                    show_log=False,
                )
        except Exception as exc:
            message = f"Không khởi tạo được PaddleOCR: {type(exc).__name__}: {exc}"
            self._ocr_init_error = message
            raise RuntimeError(message) from exc
        return self._ocr_engine

    @staticmethod
    def _parse_ocr_result(result: Any) -> tuple[str, Optional[float]]:
        """Chuyển kết quả PaddleOCR 2.x/3.x thành văn bản và điểm tin cậy trung bình."""
        texts: list[str] = []
        confidences: list[float] = []

        def add_text(value: Any, score: Any = None) -> None:
            if value is not None and str(value).strip():
                texts.append(str(value).strip())
                try:
                    confidence = float(score)
                    if math.isfinite(confidence):
                        confidences.append(confidence)
                except (TypeError, ValueError):
                    pass

        def walk(value: Any) -> None:
            if value is None:
                return
            if isinstance(value, dict):
                # Kết quả v3 thường bọc dữ liệu trong khóa "res".
                rec_texts = value.get("rec_texts")
                rec_scores = value.get("rec_scores")
                if isinstance(rec_texts, (list, tuple)):
                    for index, text in enumerate(rec_texts):
                        score = rec_scores[index] if isinstance(rec_scores, (list, tuple)) and index < len(rec_scores) else None
                        add_text(text, score)
                for key, nested in value.items():
                    if key not in {"rec_texts", "rec_scores"}:
                        walk(nested)
                return

            # OCRResult của PaddleOCR 3.x có thể cung cấp JSON/thuộc tính thay vì dict.
            json_value = getattr(value, "json", None)
            if json_value is not None:
                try:
                    json_value = json_value() if callable(json_value) else json_value
                    if isinstance(json_value, str):
                        json_value = json.loads(json_value)
                    walk(json_value)
                    return
                except (TypeError, ValueError, json.JSONDecodeError):
                    pass
            object_texts = getattr(value, "rec_texts", None)
            if isinstance(object_texts, (list, tuple)):
                object_scores = getattr(value, "rec_scores", None)
                for index, text in enumerate(object_texts):
                    score = object_scores[index] if isinstance(object_scores, (list, tuple)) and index < len(object_scores) else None
                    add_text(text, score)
                return

            if isinstance(value, (list, tuple)):
                # Dòng OCR v2 có dạng [tọa_độ, (văn_bản, độ_tin_cậy)].
                if (
                    len(value) >= 2
                    and isinstance(value[1], (list, tuple))
                    and len(value[1]) >= 2
                    and isinstance(value[1][0], str)
                ):
                    add_text(value[1][0], value[1][1])
                else:
                    for nested in value:
                        walk(nested)

        walk(result)
        confidence = sum(confidences) / len(confidences) if confidences else None
        return "\n".join(texts), confidence

    def _ocr_page(self, page: Any) -> tuple[str, Optional[float]]:
        """Render một trang scan rồi OCR; ảnh chỉ giữ trong bộ nhớ khi xử lý trang đó."""
        engine = self._get_ocr()
        image = page.to_image(resolution=self.config.render_dpi).original
        try:
            import numpy as np
        except ImportError as exc:
            raise RuntimeError("OCR cần numpy; hãy cài các thư viện extract.") from exc
        # API PaddleOCR nhận ảnh dạng BGR (cùng quy ước với cv2.imread).
        image_array = np.asarray(image.convert("RGB"))[:, :, ::-1].copy()

        if self._ocr_version is not None and self._ocr_version >= 3 and hasattr(engine, "predict"):
            try:
                result = engine.predict(image_array)
            except TypeError:
                result = engine.predict(input=image_array)
        elif hasattr(engine, "ocr"):
            try:
                result = engine.ocr(image_array, cls=True)
            except TypeError:
                result = engine.ocr(image_array)
        elif hasattr(engine, "predict"):
            result = engine.predict(image_array)
        else:
            raise RuntimeError("API PaddleOCR hiện tại không có ocr() hoặc predict().")
        return self._parse_ocr_result(result)

    @staticmethod
    def _safe_json(value: Any) -> Any:
        """Chuyển bảng thô sang kiểu JSON mà không đổi nội dung ô."""
        if value is None or isinstance(value, (str, int, bool)):
            return value
        if isinstance(value, float):
            return value if math.isfinite(value) else None
        if isinstance(value, (list, tuple)):
            return [Extractor._safe_json(item) for item in value]
        if isinstance(value, dict):
            return {str(key): Extractor._safe_json(item) for key, item in value.items()}
        return str(value)

    @staticmethod
    def _record(
        metadata: tuple[str, str, str],
        relative_path: str,
        page_number: int,
        source: str,
        text: str = "",
        tables: Optional[list[Any]] = None,
        confidence: Optional[float] = None,
    ) -> dict[str, Any]:
        """Tạo một bản ghi đúng thứ tự schema, kể cả khi trang bị lỗi."""
        ma_dn, ky, pham_vi = metadata
        raw_record = {
            "ma_dn": ma_dn,
            "ky": ky,
            "pham_vi": pham_vi,
            "tep": relative_path,
            "trang": page_number,
            "nguon_trich": source,
            "van_ban": text,
            "bang_tho": tables if tables is not None else [],
            "do_tin_cay_ocr": confidence,
        }
        return {field: raw_record[field] for field in PAGE_FIELDS}

    def _extract_page(
        self,
        page: Any,
        page_number: int,
        metadata: tuple[str, str, str],
        relative_path: str,
    ) -> tuple[dict[str, Any], bool, list[str]]:
        """Trích chữ và bảng; chỉ OCR khi lớp chữ vắng mặt, không sửa số liệu."""
        errors: list[str] = []
        tables: list[Any] = []
        try:
            text = page.extract_text(layout=False) or ""
        except Exception as exc:
            text = ""
            errors.append(f"Không trích được lớp chữ: {type(exc).__name__}: {exc}")

        try:
            tables = [self._safe_json(table) for table in (page.extract_tables() or [])]
        except Exception as exc:
            errors.append(f"Không trích được bảng: {type(exc).__name__}: {exc}")

        if len(text.strip()) >= self.config.text_min_chars:
            return self._record(metadata, relative_path, page_number, "text", text, tables), False, errors

        # Trang không có lớp chữ được xem là trang scan; luôn ghi lại trạng thái này.
        if not self.config.use_ocr:
            errors.append("Trang scan nhưng pipeline được chạy với --no-ocr")
            return self._record(metadata, relative_path, page_number, "loi", tables=tables), True, errors

        try:
            ocr_text, confidence = self._ocr_page(page)
        except Exception as exc:
            errors.append(f"OCR thất bại: {type(exc).__name__}: {exc}")
            return self._record(metadata, relative_path, page_number, "loi", tables=tables), True, errors

        if not ocr_text.strip():
            errors.append("OCR không nhận dạng được văn bản trên trang")
        return (
            self._record(metadata, relative_path, page_number, "ocr", ocr_text, tables, confidence),
            True,
            errors,
        )

    @staticmethod
    def _write_record(output: Any, record: dict[str, Any]) -> None:
        """Ghi đúng một JSON object trên một dòng, không chuẩn hóa giá trị."""
        output.write(json.dumps(record, ensure_ascii=False, separators=(",", ":"), allow_nan=False))
        output.write("\n")

    @staticmethod
    def _new_temp_path(directory: Path, prefix: str) -> Path:
        """Tạo tệp tạm cùng thư mục để thay đầu ra theo cách nguyên tử."""
        handle, name = tempfile.mkstemp(prefix=prefix, suffix=".tmp", dir=directory)
        os.close(handle)
        return Path(name)

    def run(self) -> dict[str, int]:
        """Quét PDF, ghi pages.jsonl/extract_log.csv và trả số liệu kiểm đếm."""
        raw_dir = self.config.raw_dir.expanduser().resolve()
        interim_dir = self.config.interim_dir.expanduser().resolve()
        if not raw_dir.is_dir():
            raise FileNotFoundError(f"Không tìm thấy thư mục PDF đầu vào: {raw_dir}")

        pdf_files = sorted(
            (path for path in raw_dir.rglob("*") if path.is_file() and path.suffix.casefold() == ".pdf"),
            key=lambda path: path.as_posix().casefold(),
        )
        interim_dir.mkdir(parents=True, exist_ok=True)
        pages_path = interim_dir / "pages.jsonl"
        log_path = interim_dir / "extract_log.csv"
        pages_temp = self._new_temp_path(interim_dir, ".pages-")
        log_temp = self._new_temp_path(interim_dir, ".extract-log-")

        total_pages = 0
        total_scan = 0
        total_ocr = 0
        total_errors = 0
        log_rows: list[dict[str, Any]] = []

        try:
            with pages_temp.open("w", encoding="utf-8", newline="\n") as output:
                for pdf_path in pdf_files:
                    relative_path = pdf_path.relative_to(raw_dir).as_posix()
                    file_errors: dict[int, list[str]] = {}
                    notices: list[str] = []
                    written_pages: set[int] = set()
                    page_count = 0
                    scan_count = 0
                    ocr_count = 0

                    try:
                        page_count = self._page_count(pdf_path)
                    except Exception as exc:
                        message = f"Không đếm/mở được số trang: {type(exc).__name__}: {exc}"
                        LOGGER.exception("Không đọc được PDF %s", relative_path)
                        log_rows.append(
                            {
                                "tep": relative_path,
                                "so_trang": 0,
                                "so_trang_scan": 0,
                                "so_trang_ocr": 0,
                                "so_trang_loi": 0,
                                "trang_loi": "toan_tep",
                                "thong_bao": message,
                            }
                        )
                        continue

                    try:
                        metadata = self._metadata(pdf_path)
                    except Exception as exc:
                        metadata = ("", "", "")
                        notices.append(f"Metadata: {type(exc).__name__}: {exc}")
                        for page_number in range(1, page_count + 1):
                            file_errors.setdefault(page_number, []).append("Không xác định được metadata")

                    try:
                        with pdfplumber.open(pdf_path) as pdf:
                            pages = pdf.pages
                            if len(pages) != page_count:
                                notices.append(
                                    f"pypdf đếm {page_count} trang, pdfplumber đọc {len(pages)} trang"
                                )
                            for page_number in range(1, page_count + 1):
                                if page_number > len(pages):
                                    record = self._record(metadata, relative_path, page_number, "loi")
                                    file_errors.setdefault(page_number, []).append(
                                        "pdfplumber không đọc được trang này"
                                    )
                                else:
                                    page = pages[page_number - 1]
                                    try:
                                        record, was_scan, page_messages = self._extract_page(
                                            page, page_number, metadata, relative_path
                                        )
                                    except Exception as exc:
                                        record = self._record(metadata, relative_path, page_number, "loi")
                                        was_scan = False
                                        page_messages = [
                                            f"Lỗi trang: {type(exc).__name__}: {exc}"
                                        ]
                                    finally:
                                        # Giải phóng cache layout từng trang để giảm RAM trên máy cũ.
                                        try:
                                            page.close()
                                        except Exception:
                                            pass
                                    if was_scan:
                                        scan_count += 1
                                    if record["nguon_trich"] == "ocr":
                                        ocr_count += 1
                                    if page_messages:
                                        file_errors.setdefault(page_number, []).extend(page_messages)
                                self._write_record(output, record)
                                written_pages.add(page_number)
                                total_pages += 1
                    except Exception as exc:
                        notices.append(f"pdfplumber: {type(exc).__name__}: {exc}")
                        LOGGER.exception("Không trích được PDF %s bằng pdfplumber", relative_path)
                        # pypdf đã đếm được trang; vẫn ghi placeholder để không mất dòng trang.
                        for page_number in range(1, page_count + 1):
                            if page_number in written_pages:
                                continue
                            record = self._record(metadata, relative_path, page_number, "loi")
                            file_errors.setdefault(page_number, []).append(
                                "Không mở hoặc trích được trang bằng pdfplumber"
                            )
                            self._write_record(output, record)
                            written_pages.add(page_number)
                            total_pages += 1

                    total_scan += scan_count
                    total_ocr += ocr_count
                    total_errors += len(file_errors)
                    log_rows.append(
                        {
                            "tep": relative_path,
                            "so_trang": page_count,
                            "so_trang_scan": scan_count,
                            "so_trang_ocr": ocr_count,
                            "so_trang_loi": len(file_errors),
                            "trang_loi": ";".join(str(page) for page in sorted(file_errors)),
                            "thong_bao": " | ".join(
                                notices
                                + [
                                    f"trang {page}: {'; '.join(messages)}"
                                    for page, messages in sorted(file_errors.items())
                                ]
                            ),
                        }
                    )

            # pandas được dùng để giữ thứ tự cột và ghi CSV UTF-8-BOM cho Excel.
            pd.DataFrame(log_rows, columns=LOG_FIELDS).to_csv(
                log_temp,
                index=False,
                encoding="utf-8-sig",
                quoting=csv.QUOTE_MINIMAL,
            )
            os.replace(pages_temp, pages_path)
            os.replace(log_temp, log_path)
        finally:
            pages_temp.unlink(missing_ok=True)
            log_temp.unlink(missing_ok=True)

        with pages_path.open("r", encoding="utf-8") as source:
            jsonl_rows = sum(1 for line in source if line.strip())
        return {
            "so_tep_pdf": len(pdf_files),
            "so_trang": total_pages,
            "so_trang_scan": total_scan,
            "so_trang_ocr": total_ocr,
            "so_trang_loi": total_errors,
            "so_dong_jsonl": jsonl_rows,
        }


def run_extract(
    raw_dir: str | Path,
    interim_dir: str | Path,
    catalog_path: str | Path | None = None,
    use_ocr: bool = True,
    render_dpi: int = 220,
    language: str = "vi",
) -> dict[str, int]:
    """Hàm tiện ích để CLI hoặc backend gọi pipeline Extract."""
    config = ExtractConfig(
        raw_dir=Path(raw_dir),
        interim_dir=Path(interim_dir),
        catalog_path=Path(catalog_path) if catalog_path else None,
        use_ocr=use_ocr,
        render_dpi=render_dpi,
        language=language,
    )
    return Extractor(config).run()
