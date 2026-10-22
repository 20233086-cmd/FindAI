"""Clean & Map: chuẩn hóa dữ liệu từ pages.jsonl thành financial_items.csv và chunks.jsonl."""
from __future__ import annotations

import csv
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Sequence

import pandas as pd


DEFAULT_ITEM_COLUMNS = [
    "ma_dn",
    "ky",
    "pham_vi",
    "bao_cao",
    "ma_so",
    "ten_chi_tieu",
    "gia_tri_goc",
    "gia_tri_chuan",
    "don_vi",
    "tep",
    "trang",
    "do_tin_cay",
    "co_loi",
    "ly_do_sua",
]

DEFAULT_CHUNK_COLUMNS = [
    "chunk_id",
    "ma_dn",
    "ky",
    "muc_thuyet_minh",
    "trang_bat_dau",
    "trang_ket_thuc",
    "tep",
    "van_ban",
]

DEFAULT_FIX_LOG_COLUMNS = [
    "tep",
    "trang",
    "ma_dn",
    "ky",
    "loai",
    "thong_bao",
]

DEFAULT_UNMAPPED_COLUMNS = [
    "ma_dn",
    "ky",
    "pham_vi",
    "tep",
    "trang",
    "noi_dung",
    "ly_do",
]


@dataclass(frozen=True)
class CleanConfig:
    """Cấu hình cho pipeline Clean & Map."""

    pages_path: Path
    output_dir: Path
    mapping_path: Path
    default_unit: str = "dong"


class FinancialCleaner:
    """Đọc pages.jsonl, map dữ liệu vào VAS, làm sạch số và sinh chunks cho RAG."""

    def __init__(self, config: CleanConfig):
        self.config = config
        self._mapping = self._load_mapping(config.mapping_path)
        self._vas_items = self._build_vas_index(self._mapping)

    @staticmethod
    def _normalize_text(value: Any) -> str:
        """Chuẩn hóa chuỗi để so khớp tên chỉ tiêu không phụ thuộc dấu/hoa/thường."""
        text = "" if value is None else str(value)
        text = text.lower()
        text = text.replace("–", "-").replace("—", "-")
        text = re.sub(r"[^a-z0-9\s-]", " ", text, flags=re.UNICODE)
        text = re.sub(r"\s+", " ", text).strip()
        return text

    @staticmethod
    def _coerce_int(value: Any) -> int | None:
        """Chuyển chuỗi số kiểu 1.234.567 thành số nguyên khi có thể."""
        if value is None:
            return None
        text = str(value).strip()
        if not text:
            return None
        cleaned = text.replace(" ", "")
        cleaned = cleaned.replace("(", "-").replace(")", "")
        cleaned = cleaned.replace("₫", "").replace("đ", "")
        cleaned = cleaned.replace("vnd", "").replace("usd", "")
        if not re.search(r"\d", cleaned):
            return None
        if "," in cleaned and "." in cleaned:
            if cleaned.rfind(",") > cleaned.rfind("."):
                cleaned = cleaned.replace(".", "").replace(",", ".")
            else:
                cleaned = cleaned.replace(",", "")
        elif "," in cleaned:
            if cleaned.count(",") > 1:
                cleaned = cleaned.replace(",", "")
            else:
                cleaned = cleaned.replace(",", ".")
        elif "." in cleaned:
            if cleaned.count(".") > 1:
                pieces = cleaned.split(".")
                if len(pieces) > 1 and len(pieces[-1]) <= 3:
                    cleaned = "".join(pieces)
        try:
            return int(float(cleaned))
        except ValueError:
            return None

    @staticmethod
    def _coerce_float(value: Any) -> float | None:
        """Chuyển chuỗi số sang float an toàn với dấu phân cách thập phân khác nhau."""
        if value is None:
            return None
        text = str(value).strip()
        if not text:
            return None
        cleaned = text.replace(" ", "")
        cleaned = cleaned.replace("(", "-").replace(")", "")
        cleaned = cleaned.replace("₫", "").replace("đ", "")
        cleaned = cleaned.replace("vnd", "").replace("usd", "")
        if not re.search(r"\d", cleaned):
            return None
        if "," in cleaned and "." in cleaned:
            if cleaned.rfind(",") > cleaned.rfind("."):
                cleaned = cleaned.replace(".", "").replace(",", ".")
            else:
                cleaned = cleaned.replace(",", "")
        elif "," in cleaned:
            if cleaned.count(",") > 1:
                cleaned = cleaned.replace(",", "")
            else:
                cleaned = cleaned.replace(",", ".")
        elif "." in cleaned and cleaned.count(".") > 1:
            parts = cleaned.split(".")
            if len(parts) > 1 and len(parts[-1]) <= 3:
                cleaned = "".join(parts)
        try:
            return float(cleaned)
        except ValueError:
            return None

    @staticmethod
    def _detect_unit(text: str) -> str:
        """Xác định đơn vị tiền nếu văn bản cho thấy rõ."""
        haystack = FinancialCleaner._normalize_text(text)
        if any(token in haystack for token in ["trieu", "triệu", "tr"]) :
            return "trieu_dong"
        if any(token in haystack for token in ["nghin", "ngàn", "k"]) :
            return "nghin_dong"
        if any(token in haystack for token in ["ty", "tỷ", "bil"]):
            return "ty_dong"
        return "dong"

    @staticmethod
    def _load_mapping(mapping_path: Path) -> dict[str, Any]:
        """Đọc cấu trúc vas_mapping.json."""
        with mapping_path.open("r", encoding="utf-8") as source:
            payload = json.load(source)
        return payload.get("chi_tieu", {})

    @staticmethod
    def _merge_numeric_candidates(candidates: Sequence[str]) -> str | None:
        """Chọn giá trị số phù hợp nhất từ danh sách tiền khả dĩ trong một chuỗi."""
        found: list[str] = []
        for candidate in candidates:
            text = str(candidate).strip()
            if not text:
                continue
            matches = re.findall(r"[-+]?\d[\d\s.,]*(?:\.\d+)?", text)
            for match in matches:
                cleaned = match.replace(" ", "")
                if cleaned:
                    found.append(cleaned)
        if not found:
            return None
        # Chọn token dài nhất, kiểu 1.234.567 > 1.234.
        return max(found, key=len)

    def _build_vas_index(self, mapping: dict[str, Any]) -> list[dict[str, Any]]:
        """Tạo index chuẩn hóa cho nhà ánh xạ VAS từ file cấu hình."""
        items: list[dict[str, Any]] = []
        for key, payload in mapping.items():
            if not isinstance(payload, dict):
                continue
            ma_so = str(payload.get("ma_so", "")).strip()
            bao_cao = str(payload.get("bao_cao", "")).strip()
            ten_chuan = str(payload.get("ten_chuan", "")).strip()
            ten_noi_bo = str(payload.get("ten_noi_bo", "")).strip()
            if not ma_so and not ten_chuan and not ten_noi_bo:
                continue
            normalized = {
                "key": key,
                "ma_so": ma_so,
                "bao_cao": bao_cao,
                "ten_chuan": ten_chuan,
                "ten_noi_bo": ten_noi_bo,
                "terms": [
                    value for value in [ma_so, ten_chuan, ten_noi_bo] if value and value.strip()
                ],
            }
            items.append(normalized)
        return items

    def _match_vas(self, text: str) -> dict[str, Any] | None:
        """Ánh xạ văn bản sang item VAS tối ưu nhất bằng dấu hiệu mã số và tên chuẩn."""
        haystack = self._normalize_text(text)
        if not haystack:
            return None
        best_match: dict[str, Any] | None = None
        best_score = -1
        for item in self._vas_items:
            score = 0
            for term in item["terms"]:
                norm_term = self._normalize_text(term)
                if not norm_term:
                    continue
                if norm_term in haystack:
                    score += 50
                if norm_term.replace(" ", "") in haystack.replace(" ", ""):
                    score += 25
                if term == item["ma_so"] and item["ma_so"]:
                    score += 100
            if score > best_score:
                best_score = score
                best_match = item
        if best_score < 50:
            return None
        return best_match

    @staticmethod
    def _split_lines(value: Any) -> list[str]:
        """Tách văn bản thành từng dòng để dễ map và đọc giá trị."""
        if value is None:
            return []
        if isinstance(value, str):
            chunks = re.split(r"[\r\n]+", value)
        else:
            chunks = [str(value)]
        return [part.strip() for part in chunks if str(part).strip()]

    def _iter_page_candidates(self, page_record: dict[str, Any]) -> Iterable[tuple[str, Any]]:
        """Trả về các chuỗi có thể chứa chỉ tiêu và giá trị, từ văn bản lẫn bảng thô."""
        for line in self._split_lines(page_record.get("van_ban", "")):
            yield line, "van_ban"
        for table in page_record.get("bang_tho", []) or []:
            if isinstance(table, dict):
                payload = table.items()
                for _, value in payload:
                    if isinstance(value, str):
                        yield str(value), "bang_tho"
                    elif isinstance(value, (list, tuple)):
                        for item in value:
                            if isinstance(item, str):
                                yield item, "bang_tho"
            elif isinstance(table, (list, tuple)):
                for row in table:
                    if isinstance(row, (list, tuple)):
                        for cell in row:
                            if cell is not None:
                                yield str(cell), "bang_tho"
                    elif row is not None:
                        yield str(row), "bang_tho"

    def _number_from_text(self, text: str) -> tuple[float | None, str | None]:
        """Trích số từ chuỗi, trả về giá trị số và đơn vị nếu nhận dạng được."""
        candidate = self._merge_numeric_candidates([text])
        if candidate is None:
            return None, None
        value = self._coerce_float(candidate)
        if value is None:
            return None, None
        return value, self._detect_unit(text)

    def _build_chunk(self, page_record: dict[str, Any], text: str, chunk_id: str, heading: str) -> dict[str, Any]:
        """Tạo một chunk cho RAG dựa trên từng đoạn văn bản trong trang."""
        return {
            "chunk_id": chunk_id,
            "ma_dn": page_record.get("ma_dn", ""),
            "ky": page_record.get("ky", ""),
            "muc_thuyet_minh": heading,
            "trang_bat_dau": page_record.get("trang", 1),
            "trang_ket_thuc": page_record.get("trang", 1),
            "tep": page_record.get("tep", ""),
            "van_ban": text,
        }

    def _chunks_for_page(self, page_record: dict[str, Any]) -> list[dict[str, Any]]:
        """Tạo chunk đơn giản theo đoạn văn bản và tiêu đề và giữ nguyên vị trí trang."""
        raw_text = page_record.get("van_ban", "") or ""
        paragraphs = [part.strip() for part in re.split(r"\n\s*\n+", raw_text) if part.strip()]
        if not paragraphs:
            return []
        chunks: list[dict[str, Any]] = []
        for index, paragraph in enumerate(paragraphs, start=1):
            heading = "phan_van_ban"
            if paragraph and len(paragraph.split()) <= 12:
                heading = paragraph[:80]
            chunks.append(
                self._build_chunk(
                    page_record,
                    paragraph,
                    f"{page_record.get('ma_dn','')}-{page_record.get('ky','')}-{page_record.get('trang',1)}-{index}",
                    heading,
                )
            )
        return chunks

    def _rows_from_page(self, page_record: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
        """Trích xuất các dòng financial_items, log sửa OCR và danh sách chưa ánh xạ."""
        items: list[dict[str, Any]] = []
        fix_logs: list[dict[str, Any]] = []
        unmapped: list[dict[str, Any]] = []
        page_number = int(page_record.get("trang", 1) or 1)
        page_text = page_record.get("van_ban", "") or ""
        for candidate_text, _source in self._iter_page_candidates(page_record):
            cleaned = candidate_text.strip()
            if not cleaned:
                continue
            match = self._match_vas(cleaned)
            if match is None:
                unmapped.append(
                    {
                        "ma_dn": page_record.get("ma_dn", ""),
                        "ky": page_record.get("ky", ""),
                        "pham_vi": page_record.get("pham_vi", ""),
                        "tep": page_record.get("tep", ""),
                        "trang": page_number,
                        "noi_dung": cleaned,
                        "ly_do": "Không khớp VAS",
                    }
                )
                continue

            value, unit = self._number_from_text(cleaned)
            if value is None:
                # Nếu không trích được số nhưng chuỗi khớp VAS, vẫn ghi lại để TV3 xem lại.
                fix_logs.append(
                    {
                        "tep": page_record.get("tep", ""),
                        "trang": page_number,
                        "ma_dn": page_record.get("ma_dn", ""),
                        "ky": page_record.get("ky", ""),
                        "loai": "khong_doc_duoc_so",
                        "thong_bao": f"{match.get('ten_chuan', '')}: {cleaned}",
                    }
                )
                continue

            record = {
                "ma_dn": page_record.get("ma_dn", ""),
                "ky": page_record.get("ky", ""),
                "pham_vi": page_record.get("pham_vi", ""),
                "bao_cao": match.get("bao_cao", ""),
                "ma_so": match.get("ma_so", ""),
                "ten_chi_tieu": match.get("ten_chuan", ""),
                "gia_tri_goc": cleaned,
                "gia_tri_chuan": float(value),
                "don_vi": unit or self.config.default_unit,
                "tep": page_record.get("tep", ""),
                "trang": page_number,
                "do_tin_cay": page_record.get("do_tin_cay_ocr") if page_record.get("do_tin_cay_ocr") is not None else 1.0,
                "co_loi": False,
                "ly_do_sua": "Khớp VAS và chuẩn hóa số",
            }
            items.append(record)

        # Nếu văn bản trang rất ít hoặc không khớp, vẫn giữ page-level log để TV3 kiểm tra.
        if not items and page_text.strip():
            fix_logs.append(
                {
                    "tep": page_record.get("tep", ""),
                    "trang": page_number,
                    "ma_dn": page_record.get("ma_dn", ""),
                    "ky": page_record.get("ky", ""),
                    "loai": "khong_tim_thay_chi_tieu",
                    "thong_bao": page_text[:200],
                }
            )
        return items, fix_logs, unmapped

    def run(self) -> dict[str, Any]:
        """Quét pages.jsonl, sinh financial_items.csv và chunks.jsonl."""
        pages_path = self.config.pages_path
        if not pages_path.exists():
            raise FileNotFoundError(f"Không tìm thấy file pages.jsonl: {pages_path}")

        self.config.output_dir.mkdir(parents=True, exist_ok=True)

        items: list[dict[str, Any]] = []
        chunks: list[dict[str, Any]] = []
        fix_logs: list[dict[str, Any]] = []
        unmapped_rows: list[dict[str, Any]] = []

        with pages_path.open("r", encoding="utf-8") as source:
            for line in source:
                line = line.strip()
                if not line:
                    continue
                page_record = json.loads(line)
                page_items, page_fix_logs, page_unmapped = self._rows_from_page(page_record)
                items.extend(page_items)
                fix_logs.extend(page_fix_logs)
                unmapped_rows.extend(page_unmapped)
                chunks.extend(self._chunks_for_page(page_record))

        items_df = pd.DataFrame(items, columns=DEFAULT_ITEM_COLUMNS)
        chunks_df = pd.DataFrame(chunks, columns=DEFAULT_CHUNK_COLUMNS)
        fix_df = pd.DataFrame(fix_logs, columns=DEFAULT_FIX_LOG_COLUMNS)
        unmapped_df = pd.DataFrame(unmapped_rows, columns=DEFAULT_UNMAPPED_COLUMNS)

        items_path = self.config.output_dir / "financial_items.csv"
        chunks_path = self.config.output_dir / "chunks.jsonl"
        ocr_fix_path = self.config.output_dir / "ocr_fix_log.csv"
        unmapped_path = self.config.output_dir / "chua_anh_xa.csv"

        items_df.to_csv(items_path, index=False, encoding="utf-8-sig", quoting=csv.QUOTE_MINIMAL)
        with chunks_path.open("w", encoding="utf-8") as writer:
            for row in chunks:
                writer.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")))
                writer.write("\n")
        fix_df.to_csv(ocr_fix_path, index=False, encoding="utf-8-sig", quoting=csv.QUOTE_MINIMAL)
        unmapped_df.to_csv(unmapped_path, index=False, encoding="utf-8-sig", quoting=csv.QUOTE_MINIMAL)

        stats = {
            "so_dong_financial_items": len(items_df.index),
            "so_dong_chunks": len(chunks_df.index),
            "so_dong_ocr_fix": len(fix_df.index),
            "so_dong_chua_anh_xa": len(unmapped_df.index),
        }
        return stats


def run_clean(
    pages_path: str | Path,
    output_dir: str | Path,
    mapping_path: str | Path,
    default_unit: str = "dong",
) -> dict[str, Any]:
    """Hàm tiện ích gọi pipeline Clean & Map từ CLI hoặc module khác."""
    config = CleanConfig(
        pages_path=Path(pages_path),
        output_dir=Path(output_dir),
        mapping_path=Path(mapping_path),
        default_unit=default_unit,
    )
    return FinancialCleaner(config).run()
