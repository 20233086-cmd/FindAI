# -*- coding: utf-8 -*-
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parents[1] / "backend"))

import synthetic  # noqa: E402
from core.dependencies import Dependencies  # noqa: E402
from core.llm import LLMClient  # noqa: E402
from core.exceptions import LLMError  # noqa: E402
from modules.validate.services import ValidateStep  # noqa: E402


class LLMGia(LLMClient):
    """LLM giả: luôn lỗi, để kiểm tra đường lui không bịa số."""
    def generate(self, prompt, system_prompt="", temperature=0.0):
        raise LLMError("LLM giả: không khả dụng")

    def kiem_tra(self):
        return {"san_sang": False, "co_mo_hinh": False, "mo_hinh": "gia", "loi": "gia"}


@pytest.fixture(scope="session")
def thu_muc_du_lieu(tmp_path_factory):
    d = tmp_path_factory.mktemp("processed")
    it = synthetic.ghi_items(d / "financial_items.csv")
    ValidateStep().run(duong_items=it, thu_muc_ra=d, duong_dap_an=None, duong_pages=None)
    return d


@pytest.fixture()
def client(thu_muc_du_lieu):
    from fastapi.testclient import TestClient
    from main import app
    app.dependency_overrides[Dependencies.thu_muc_xu_ly] = lambda: thu_muc_du_lieu
    app.dependency_overrides[Dependencies.llm] = lambda: LLMGia()
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture()
def client_trong(tmp_path):
    from fastapi.testclient import TestClient
    from main import app
    app.dependency_overrides[Dependencies.thu_muc_xu_ly] = lambda: tmp_path
    yield TestClient(app)
    app.dependency_overrides.clear()
