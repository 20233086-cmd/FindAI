# -*- coding: utf-8 -*-
"""Kiểm thử 22 API v1 trên dữ liệu tổng hợp (không cần PDF/OCR/LLM)."""
import pytest

V = "/api/v1"
Q = {"ma_dn": "AAA", "ky": 2025}


def test_openapi_du_22_api(client):
    paths = client.get("/openapi.json").json()["paths"]
    assert sum(len(v) for k, v in paths.items() if k.startswith(V)) == 22


def test_health(client):
    j = client.get(f"{V}/health").json()
    assert j["trang_thai"] in {"ok", "suy_giam"} and j["du_lieu"]["items"] is True


def test_danh_muc(client):
    assert client.get(f"{V}/danh-muc").json() == {"AAA": [2023, 2024, 2025], "BBB": [2023, 2024, 2025]}


def test_items_ratios(client):
    it = client.get(f"{V}/items", params={**Q, "bao_cao": "IS"}).json()
    assert it and {r["bao_cao"] for r in it} == {"IS"}
    rt = client.get(f"{V}/ratios", params=Q).json()
    assert any(r["ten_chi_so"] == "roe" and r["gia_tri"] is not None for r in rt)


def test_chua_co_du_lieu_tra_loi_ro_rang(client_trong):
    r = client_trong.get(f"{V}/danh-muc")
    assert r.status_code in (404, 503) and "detail" in r.json()


def test_standards(client):
    assert {s["ma"] for s in client.get(f"{V}/standards").json()} >= {"VAS", "IFRS", "US_GAAP"}
    r = client.post(f"{V}/standards/normalize", json={"chuan_muc": "VAS", "bao_cao": "BS", "nhan": "Hàng tồn kho", "ma_so": "140"})
    assert r.status_code == 200 and r.json()["ma_chuan"] == "BS:140"


def test_validate_can_doi(client):
    r = client.get(f"{V}/validate/can-doi", params=Q)
    assert r.status_code == 200 and isinstance(r.json(), list)


def test_dupont_tong_dong_gop_bang_chenh_lech_roe(client):
    j = client.get(f"{V}/analysis/dupont", params=Q).json()
    assert j["roe"] and j["roe_truoc"] and len(j["nhan_to"]) == 3
    tong = sum(n["dong_gop_vao_roe"] for n in j["nhan_to"])
    assert tong == pytest.approx(j["roe"] - j["roe_truoc"], abs=1e-6)


def test_trend_structure_benchmark(client):
    t = client.get(f"{V}/analysis/trend", params={**Q, "bao_cao": "IS"}).json()
    dt = next(r for r in t if r["ma_so"] == "10")
    assert dt["ty_le_thay_doi"] == pytest.approx(1300 / 1200 - 1, abs=1e-6)
    s = client.get(f"{V}/analysis/structure", params={**Q, "bao_cao": "BS"}).json()
    assert s["co_so"]["ma_so"] == "270"
    b = client.get(f"{V}/analysis/benchmark", params=Q).json()
    assert b["peers"] == ["BBB"] and b["chi_so"]


def test_risk(client):
    j = client.get(f"{V}/risk/scores", params=Q).json()
    assert j["altman"]["z"] is not None and j["altman"]["vung"] in {"an_toan", "vung_xam", "nguy_co_cao"}
    assert j["beneish"]["nguong"] == -1.78


def test_alerts(client):
    j = client.get(f"{V}/alerts", params=Q).json()
    assert "canh_bao" in j and "dau_vao" in j


def test_scenario(client):
    base = client.get(f"{V}/scenario/base", params=Q).json()
    assert base["base_data"]["doanh_thu"] == pytest.approx(1300, rel=1e-6)    # tỷ đồng
    kq = client.post(f"{V}/scenario", json={**Q, "delta_interest": 0.01}).json()["ket_qua"]
    assert kq["delta_lntt"] < 0                                                # lãi vay tăng -> LNTT giảm


def test_scenario_thieu_du_lieu_422(client):
    r = client.post(f"{V}/scenario", json={"ma_dn": "AAA", "ky": 2019})
    assert r.status_code in (404, 422)


def test_summary_kiem_so(client):
    j = client.get(f"{V}/summary", params=Q).json()
    assert j["summary_text"] and j["audit_passed"] is True and j["nguon_van_ban"] == "mau"


def test_rag_chat_llm_loi_van_tra_so_lieu(client):
    j = client.post(f"{V}/rag/chat", json={"cau_hoi": "Doanh thu thuần của AAA năm 2025", "ma_dn": "AAA", "ky": 2025}).json()
    assert j["llm_ok"] is False and "1.200" in j["tra_loi"].replace(",", ".") or j["so_lieu_su_dung"]


def test_rag_chat_mo_ho_hoi_lai(client):
    j = client.post(f"{V}/rag/chat", json={"cau_hoi": "Doanh thu bao nhiêu?"}).json()
    assert j["can_lam_ro"]


def test_rag_cau_hoi_rong_422(client):
    assert client.post(f"{V}/rag/chat", json={"cau_hoi": "  "}).status_code == 422


def test_extract_upload_va_liet_ke(client, tmp_path, monkeypatch):
    import modules.extract.services as ex
    monkeypatch.setattr(ex, "UPLOAD_DIR", tmp_path, raising=False)
    r = client.post(f"{V}/extract/upload", data={"ma_dn": "AAA", "ky": "2025"}, files={"file": ("x.pdf", b"%PDF-1.4 test", "application/pdf")})
    assert r.status_code in (200, 201), r.text
    bad = client.post(f"{V}/extract/upload", data={"ma_dn": "AAA", "ky": "2025"}, files={"file": ("x.exe", b"MZ", "application/octet-stream")})
    assert bad.status_code == 422
    assert client.get(f"{V}/extract/files").status_code == 200


def test_pipeline_status(client):
    assert client.get(f"{V}/pipeline/status").json()["trang_thai"] in {"chua_chay", "dang_chay", "xong", "loi"}
