from __future__ import annotations

from fastapi import APIRouter

from modules.pipeline.schemas import RunRequest, RunResponse, StatusResponse
from modules.pipeline.services import PipelineRunner

router = APIRouter(prefix="/pipeline", tags=["pipeline"])
_runner = PipelineRunner()


@router.post("/run", status_code=202, response_model=RunResponse)
def chay(body: RunRequest | None = None) -> dict:
    """Chạy extract → clean → validate ở nền. Đang chạy rồi thì trả 409."""
    return _runner.chay_nen(body.dap_an if body else None)


@router.get("/status", response_model=StatusResponse)
def trang_thai() -> dict:
    """Trạng thái lần chạy gần nhất."""
    return _runner.trang_thai()
