"""Kiểm thử đơn vị các lớp lõi: chuẩn hóa số, đa hình extractor/embedding, cổng kiểm số, repository, mô hình rủi ro."""
from pathlib import Path

import pytest

from core.audit import NumberAuditor
from core.database.repository import RepositoryFactory
from core.exceptions import FinAIError, DataNotReadyError, ConflictError, MissingBaseDataError, InvalidInputError
from modules.clean.services import NumberNormalizer, NameMatcher
from modules.extract.services import DocumentExtractor, ExtractorRegistry, PdfExtractor, ExcelExtractor, OcrEngine
from modules.rag.services import HashEmbedding, EmbeddingModel, VectorStore, TextTools
from modules.risk.services import AltmanZModel  # noqa: F401  (xác nhận lớp tồn tại)


class TestNumberNormalizer:
    @pytest.mark.parametrize("raw,exp", [("1.234.567", 1234567), ("(1.234)", -1234), ("-", 0), ("12O", 120)])
    def test_chuan_hoa(self, raw, exp):
        assert NumberNormalizer.chuan_hoa(raw).gia_tri == exp

    def test_o_trong(self):
        r = NumberNormalizer.chuan_hoa("")
        assert r.gia_tri is None and r.do_tin_cay == 0.0

    def test_la_token_so(self):
        assert NumberNormalizer.la_token_so("1.000") and not NumberNormalizer.la_token_so("abc")


class TestNameMatcher:
    def test_tuong_dong(self):
        assert NameMatcher.do_tuong_dong_ten("Hàng tồn kho", "Hàng tồn kho") == pytest.approx(1.0)
        assert NameMatcher.do_tuong_dong_ten("Hàng tồn kho", "Doanh thu") < 0.6

    def test_tra_cuu_mapping_mac_dinh(self):
        m = NameMatcher.tao_mapping_mac_dinh()
        r = NameMatcher.tra_cuu_mapping(m, "BS", "140", "Hàng tồn kho")
        assert r and "ma_so" in str(r) or r


class TestDaHinh:
    def test_registry_chon_dung_lop(self, tmp_path):
        reg = ExtractorRegistry.mac_dinh()
        assert isinstance(reg.chon(Path("a.pdf")), PdfExtractor)
        assert isinstance(reg.chon(Path("a.xlsx")), ExcelExtractor)
        assert all(isinstance(e, DocumentExtractor) for e in (PdfExtractor(None), ExcelExtractor()))

    def test_registry_tu_choi_dinh_dang_la(self):
        with pytest.raises(ValueError):
            ExtractorRegistry.mac_dinh().chon(Path("a.docx"))

    def test_dang_ky_extractor_moi_khong_sua_registry(self):
        class TxtExtractor(DocumentExtractor):
            def ho_tro(self, p): return p.suffix == ".txt"
            def extract(self, *a, **k): return []
        assert isinstance(ExtractorRegistry([TxtExtractor()]).chon(Path("x.txt")), TxtExtractor)

    def test_ocr_la_truu_tuong(self):
        with pytest.raises(TypeError):
            OcrEngine()  # type: ignore[abstract]

    def test_embedding_hash(self):
        e = HashEmbedding()
        assert isinstance(e, EmbeddingModel)
        v = e.ma_hoa_cau_hoi(["doanh thu thuần"])[0]
        assert len(v) == e.so_chieu and sum(x * x for x in v) == pytest.approx(1.0)
        a, b = e.ma_hoa_tai_lieu(["doanh thu thuần năm 2025", "tài sản cố định hữu hình"])
        q = e.ma_hoa_cau_hoi(["doanh thu thuần"])[0]
        assert sum(x * y for x, y in zip(q, a)) > sum(x * y for x, y in zip(q, b))


class TestRagText:
    def test_chuan_bi_chunk_loai_rac(self):
        assert VectorStore.chuan_bi_chunk({"chunk_id": "AAA-2025-hop_nhat-1", "ma_dn": "aaa", "ky": 2025, "van_ban": "| | |"}) is None
        c = VectorStore.chuan_bi_chunk({"chunk_id": "AAA-2025-hop_nhat-1", "ma_dn": "aaa", "ky": 2025, "muc_thuyet_minh": "Hàng tồn kho",
                                        "van_ban": "Hàng tồn kho gồm nguyên vật liệu và thành phẩm của công ty tại ngày cuối năm."})
        assert c["metadata"]["ma_dn"] == "AAA" and c["metadata"]["pham_vi"] == "hop_nhat"

    def test_phan_loai(self):
        assert TextTools.phan_loai("1.234.567 2.345.678 3.456.789") == "bang_so"


class TestNumberAuditor:
    def test_so_co_trong_nguon_dat(self):
        r = NumberAuditor.kiem_tra_van_ban("Doanh thu 1.300 tỷ đồng.", [1300e9, 1300])
        assert r and all(x["trang_thai"] != "UNMATCHED" for x in r)

    def test_so_bia_bi_bat(self):
        r = NumberAuditor.kiem_tra_van_ban("Doanh thu 9.999 tỷ đồng.", [1300e9, 1300])
        assert any(x["trang_thai"] == "UNMATCHED" for x in r)

    def test_nam_khong_bi_coi_la_so_lieu(self):
        r = NumberAuditor.kiem_tra_van_ban("Năm 2025 doanh thu 1.300 tỷ.", [1300], [2025])
        assert not any(x["trang_thai"] == "UNMATCHED" for x in r)


class TestRepository:
    def test_quy_ve_dong_va_tra_cuu(self, thu_muc_du_lieu):
        kho = RepositoryFactory.create(thu_muc_du_lieu)
        it = kho.items("AAA", 2025)
        assert kho.lay_gia_tri(it, "IS", "10", dong=True) == pytest.approx(1300e9)
        assert kho.lay_gia_tri(it, "IS", "999") is None

    def test_chua_co_du_lieu(self, tmp_path):
        with pytest.raises(DataNotReadyError):
            RepositoryFactory.create(tmp_path).items()


class TestLoi:
    def test_ke_thua_va_ma_http(self):
        assert issubclass(MissingBaseDataError, InvalidInputError) and issubclass(InvalidInputError, FinAIError)
        assert (DataNotReadyError.status_code, ConflictError.status_code, InvalidInputError.status_code) == (404, 409, 422)
