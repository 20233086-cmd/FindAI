"""
Điều phối extract -> clean -> validate (chạy nền, trạng thái an toàn đa luồng).

PipelineRunner giữ danh sách PipelineStep (đa hình): thêm bước mới chỉ cần thêm một lớp PipelineStep.
"""
from __future__ import annotations

import threading
from datetime import datetime
from pathlib import Path

from core.base import BaseService, PipelineStep
from core.config import INTERIM_DIR, MAPPING_PATH, PROCESSED_DIR, RAW_DIR
from core.exceptions import ConflictError
from modules.clean.services import CleanStep
from modules.extract.services import ExtractStep
from modules.validate.services import ValidateStep


class PipelineState:
    """Trạng thái lần chạy gần nhất; mọi truy cập qua khóa."""

    def __init__(self) -> None:
        self._khoa = threading.Lock()
        self._d = self._moi()

    @staticmethod
    def _moi() -> dict:
        return {"trang_thai": "chua_chay", "buoc_hien_tai": None, "bat_dau": None, "ket_thuc": None,
                "thong_ke": {}, "loi": None}

    def bat_dau(self) -> str:
        with self._khoa:
            if self._d["trang_thai"] == "dang_chay":
                raise ConflictError("Pipeline đang chạy, hãy đợi lần chạy hiện tại kết thúc.")
            t = datetime.now().isoformat(timespec="seconds")
            self._d = {**self._moi(), "trang_thai": "dang_chay", "bat_dau": t}
            return t

    def cap_nhat(self, **kw) -> None:
        with self._khoa:
            self._d.update(kw)

    def them_thong_ke(self, buoc: str, tk: dict) -> None:
        with self._khoa:
            self._d["thong_ke"] = {**self._d["thong_ke"], buoc: tk}

    def doc(self) -> dict:
        with self._khoa:
            return {**self._d, "thong_ke": dict(self._d["thong_ke"])}


class PipelineRunner(BaseService):
    def __init__(self, cac_buoc: list[PipelineStep] | None = None, raw: Path | None = None, interim: Path | None = None,
                 processed: Path | None = None) -> None:
        super().__init__()
        self._buoc = cac_buoc or [ExtractStep(), CleanStep(), ValidateStep()]
        self._raw, self._interim, self._out = Path(raw or RAW_DIR), Path(interim or INTERIM_DIR), Path(processed or PROCESSED_DIR)
        self._state = PipelineState()

    def _tham_so(self, dap_an: str | None) -> dict:
        return {"thu_muc_raw": self._raw, "thu_muc_ra": self._interim, "duong_pages": self._interim / "pages.jsonl",
                "duong_mapping": MAPPING_PATH, "duong_items": self._out / "financial_items.csv",
                "duong_dap_an": Path(dap_an) if dap_an else None}

    def _chay(self, dap_an: str | None) -> None:
        tham_so = self._tham_so(dap_an)
        try:
            for b in self._buoc:
                self._state.cap_nhat(buoc_hien_tai=b.ten_buoc)
                # mỗi bước ghi vào thư mục đúng của nó: extract -> interim, clean/validate -> processed
                kw = dict(tham_so)
                if b.ten_buoc != "extract":
                    kw["thu_muc_ra"] = self._out
                self._state.them_thong_ke(b.ten_buoc, b.run(**kw))
            self._state.cap_nhat(trang_thai="xong", buoc_hien_tai=None, ket_thuc=datetime.now().isoformat(timespec="seconds"))
        except Exception as loi:  # noqa: BLE001
            self.log.exception("Pipeline lỗi")
            self._state.cap_nhat(trang_thai="loi", loi=f"{type(loi).__name__}: {loi}",
                                 ket_thuc=datetime.now().isoformat(timespec="seconds"))

    def chay_nen(self, dap_an: str | None = None) -> dict:
        t = self._state.bat_dau()
        threading.Thread(target=self._chay, args=(dap_an,), daemon=True, name="finai-pipeline").start()
        return {"trang_thai": "dang_chay", "bat_dau": t}

    def chay_dong_bo(self, dap_an: str | None = None) -> dict:
        self._state.bat_dau()
        self._chay(dap_an)
        return self._state.doc()

    def trang_thai(self) -> dict:
        return self._state.doc()
