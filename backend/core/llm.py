"""
Kết nối LLM. LLMClient là giao diện trừu tượng; OllamaLLM là cài đặt gọi Ollama (Qwen) chạy local.

- Đặt num_ctx (mặc định 8192): Ollama mặc định chỉ 2048-4096 token và CẮT BỎ PHẦN ĐẦU prompt khi vượt.
- temperature mặc định 0: hỏi đáp số liệu cần tái lập được.
- Lỗi kết nối ném LLMError thay vì trả về một câu thông báo trông như câu trả lời hợp lệ.
"""
from __future__ import annotations

import logging
import os
from abc import ABC, abstractmethod

import httpx

from core.exceptions import LLMError

log = logging.getLogger("finai.llm")

LoiLLM = LLMError   # tên cũ, giữ cho mã đã import


class LLMClient(ABC):
    """Giao diện chung: thêm nhà cung cấp mới (Gemini, OpenAI...) chỉ cần kế thừa và cài đặt 2 phương thức."""

    @abstractmethod
    def generate(self, prompt: str, system_prompt: str = "", temperature: float = 0.0) -> str:
        """Sinh văn bản. Ném LLMError nếu lỗi."""

    @abstractmethod
    def kiem_tra(self) -> dict:
        """Ping nhanh cho /health: {san_sang, co_mo_hinh, mo_hinh, loi}."""


class OllamaLLM(LLMClient):
    """Wrapper quản lý giao tiếp với Ollama API."""

    def __init__(self, model_name: str | None = None, host: str | None = None, num_ctx: int | None = None,
                 timeout: float | None = None) -> None:
        self._model_name = model_name or os.getenv("OLLAMA_MODEL", "qwen2.5:latest")
        self._host = (host or os.getenv("OLLAMA_HOST", "http://localhost:11434")).rstrip("/")
        self._num_ctx = num_ctx or int(os.getenv("OLLAMA_NUM_CTX", "8192"))
        self._timeout = timeout or float(os.getenv("OLLAMA_TIMEOUT", "180"))   # lần gọi đầu phải nạp mô hình

    @property
    def model_name(self) -> str:
        return self._model_name

    def generate(self, prompt: str, system_prompt: str = "", temperature: float = 0.0) -> str:
        payload = {"model": self._model_name, "prompt": prompt, "system": system_prompt, "stream": False,
                   "options": {"temperature": temperature, "num_ctx": self._num_ctx}}
        try:
            with httpx.Client(timeout=self._timeout) as client:
                res = client.post(f"{self._host}/api/generate", json=payload)
                res.raise_for_status()
                data = res.json()
        except Exception as loi:  # noqa: BLE001
            log.error("Lỗi khi gọi Ollama (%s): %s", self._model_name, loi)
            raise LLMError(f"Không gọi được Ollama tại {self._host} (mô hình {self._model_name}): {loi}") from loi
        if data.get("error"):
            raise LLMError(str(data["error"]))
        return (data.get("response") or "").strip()

    def kiem_tra(self) -> dict:
        try:
            with httpx.Client(timeout=3.0) as client:
                ten = [m.get("name", "") for m in client.get(f"{self._host}/api/tags").json().get("models", [])]
        except Exception as loi:  # noqa: BLE001
            return {"san_sang": False, "co_mo_hinh": False, "mo_hinh": self._model_name, "loi": str(loi)}
        co = any(t == self._model_name or t.split(":")[0] == self._model_name.split(":")[0] for t in ten)
        return {"san_sang": True, "co_mo_hinh": co, "mo_hinh": self._model_name,
                "loi": "" if co else f"Chưa có mô hình. Chạy: ollama pull {self._model_name}"}
