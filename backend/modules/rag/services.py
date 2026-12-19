"""
Hỏi đáp BCTC: số liệu có cấu trúc (financial_items, ratios) + thuyết minh (ChromaDB).

Nguyên tắc
- Số liệu lấy bằng truy vấn xác định từ dữ liệu của pipeline, đã định dạng sẵn (đồng và tỷ đồng) để LLM chỉ việc chép.
- Doanh nghiệp/năm lấy từ tham số hoặc câu hỏi; KHÔNG ngầm mặc định FPT/2024.
- Câu trả lời của LLM chạy qua cổng kiểm tra số (core.audit): số nào không có trong ngữ cảnh bị gắn cảnh báo.
- LLM lỗi thì vẫn trả số liệu tìm được (không bịa), thay vì một câu báo lỗi trông như câu trả lời.

Lớp
  EmbeddingModel (ABC) ── HashEmbedding, SentenceTransformerEmbedding ; EmbeddingFactory
  VectorStore          : ChromaDB lưu thuyết minh (nạp + truy vấn + thống kê)
  QueryScopeResolver   : xác định doanh nghiệp/năm từ câu hỏi (không đoán khi mơ hồ)
  FinancialContextBuilder : dựng khối số liệu có cấu trúc
  RagChatbot           : ghép tất cả
"""
from __future__ import annotations

import hashlib
import json
import logging
import math
import os
import re
import unicodedata
from abc import ABC, abstractmethod
from collections import Counter
from pathlib import Path
from typing import Iterable

import pandas as pd

from core.audit import NumberAuditor
from core.base import BaseService
from core.config import DATA_DIR
from core.database.repository import DataRepository
from core.exceptions import LLMError
from core.formatting import VnFormatter as F
from core.llm import LLMClient
from core.utils import AccountCode, VietnameseText

log = logging.getLogger("finai.rag")

TEN_BO_SUU_TAP = "thuyet_minh_bctc"
MODEL_MAC_DINH = "intfloat/multilingual-e5-small"
SO_CHIEU_HASH = 768

PROMPT_HE_THONG = """Bạn là trợ lý phân tích Báo cáo Tài chính (FinAI). Chỉ được dùng NGỮ CẢNH bên dưới.

Quy tắc bắt buộc:
1. Trả lời thẳng vào câu hỏi ở câu đầu tiên, ngắn gọn.
2. Chép NGUYÊN các con số có trong ngữ cảnh (cả số đồng và số tỷ đồng đã quy đổi sẵn). KHÔNG tự tính, tự quy đổi hay làm tròn lại.
3. Nêu rõ doanh nghiệp, năm và nguồn (tên báo cáo, mã số hoặc trang thuyết minh).
4. Số liệu có cấu trúc đáng tin hơn đoạn thuyết minh. Nếu hai nguồn mâu thuẫn, nói rõ và nêu cả hai.
5. Chỉ số ghi 'ước tính' phải được nêu là ước tính, kèm lý do trong ghi chú.
6. Nếu ngữ cảnh không có thông tin, trả lời đúng một câu: "Không tìm thấy trong dữ liệu đã nạp." Tuyệt đối không đoán.

--- NGỮ CẢNH ---
{ngu_canh}
"""

TU_BO_QUA = set("""cho toi biet cua nam la bao nhieu gi hay nay khong co nhung cac mot va trong the nao vui long xin hoi tinh
hien tai so cua ve duoc bi voi tu den o khi neu thi se da dang can phai nhu ky bao cao tai chinh nhat chi tieu
cong ty doanh nghiep khoan""".split())

# Cụm (không dấu) trong câu hỏi -> chỉ số trong ratios.csv
TU_KHOA_CHI_SO = [
    ("roe", "roe"), ("von chu so huu binh quan", "roe"), ("roa", "roa"), ("ros", "ros"),
    ("bien loi nhuan gop", "gross_margin"), ("bien loi nhuan rong", "ros"), ("bien loi nhuan hoat dong", "operating_margin"),
    ("thanh toan hien hanh", "current_ratio"), ("current ratio", "current_ratio"), ("thanh toan nhanh", "quick_ratio"),
    ("no tren von", "d_e"), ("d/e", "d_e"), ("don bay", "d_e"), ("ebitda", "ebitda"), ("no rong", "net_debt_ebitda"),
    ("dong tien tu do", "fcf"), ("tang truong doanh thu", "tang_truong_doanh_thu"),
    ("tang truong loi nhuan", "tang_truong_loi_nhuan_sau_thue"), ("vong quay hang ton kho", "vong_quay_hang_ton_kho"),
    ("so ngay ton kho", "so_ngay_ton_kho"), ("ky thu tien", "ky_thu_tien_binh_quan"), ("so ngay tra tien", "so_ngay_tra_tien"),
    ("chu ky chuyen doi tien", "ccc"), ("ccc", "ccc"), ("tra lai vay", "interest_coverage"), ("eps", "eps_co_ban"),
    ("lai co ban tren co phieu", "eps_co_ban"), ("dupont", "dupont_roe"), ("thue suat hieu dung", "thue_suat_hieu_dung"),
]


class TextTools:
    """Tiện ích văn bản cho kho vector."""

    @staticmethod
    def lam_sach(van_ban: str) -> str:
        """Chuẩn hóa NFC, đưa '\\n' dạng chữ về xuống dòng, gộp khoảng trắng OCR, bỏ dòng chỉ gồm ký tự rác."""
        t = unicodedata.normalize("NFC", van_ban or "").replace("\\\\n", "\n").replace("\\n", "\n")
        dong = []
        for d in t.splitlines():
            d = re.sub(r"[ \t ]+", " ", d).strip()
            if len(re.sub(r"[\W_]+", "", d)) >= 2:
                dong.append(d)
        return "\n".join(dong)

    @staticmethod
    def tu_khoa(s: str) -> set[str]:
        return {w for w in re.findall(r"[a-z0-9]+", VietnameseText.bo_dau(s)) if len(w) > 1}

    @staticmethod
    def phan_loai(van_ban: str) -> str:
        s = re.sub(r"\s", "", van_ban)
        return "bang_so" if s and sum(c.isdigit() for c in s) / len(s) > 0.45 else "van_ban"


# ---------------------------------------------------------------------------------------------------------------
# Embedding (đa hình)
# ---------------------------------------------------------------------------------------------------------------
class EmbeddingModel(ABC):
    """Một mô hình embedding: vector đã chuẩn hóa L2."""

    @property
    @abstractmethod
    def ten(self) -> str: ...

    @property
    @abstractmethod
    def so_chieu(self) -> int: ...

    @abstractmethod
    def ma_hoa_tai_lieu(self, ds: list[str]) -> list[list[float]]: ...

    @abstractmethod
    def ma_hoa_cau_hoi(self, ds: list[str]) -> list[list[float]]: ...


class HashEmbedding(EmbeddingModel):
    """Băm n-gram từ đã bỏ dấu. Không cần tải gì - CHỈ để chạy thử/kiểm thử, chất lượng ngữ nghĩa thấp."""

    ten = f"hash-{SO_CHIEU_HASH}"          # type: ignore[assignment]
    so_chieu = SO_CHIEU_HASH               # type: ignore[assignment]

    @staticmethod
    def _vector(van_ban: str) -> list[float]:
        tu = re.findall(r"[a-z0-9]+", VietnameseText.bo_dau(van_ban))
        dem = Counter(tu) + Counter(f"{a}_{b}" for a, b in zip(tu, tu[1:]))
        v = [0.0] * SO_CHIEU_HASH
        for w, c in dem.items():
            h = int.from_bytes(hashlib.blake2b(w.encode(), digest_size=8).digest(), "big")
            v[h % SO_CHIEU_HASH] += (1.0 if (h >> 63) & 1 else -1.0) * math.log1p(c)
        n = math.sqrt(sum(x * x for x in v)) or 1.0
        return [x / n for x in v]

    def ma_hoa_tai_lieu(self, ds): return [self._vector(d) for d in ds]
    def ma_hoa_cau_hoi(self, ds): return [self._vector(d) for d in ds]


class SentenceTransformerEmbedding(EmbeddingModel):
    """Mô hình thật (mặc định multilingual-e5-small; họ e5 cần tiền tố 'passage: ' / 'query: ')."""

    def __init__(self, ten_mo_hinh: str) -> None:
        from sentence_transformers import SentenceTransformer
        self._ten = ten_mo_hinh
        self._mo_hinh = SentenceTransformer(ten_mo_hinh)
        self._mo_hinh.max_seq_length = min(512, self._mo_hinh.max_seq_length or 512)
        la_e5 = "e5" in ten_mo_hinh.lower()
        self._tl, self._ch = ("passage: ", "query: ") if la_e5 else ("", "")

    @property
    def ten(self) -> str: return self._ten

    @property
    def so_chieu(self) -> int: return int(self._mo_hinh.get_sentence_embedding_dimension())

    def _ma_hoa(self, tien_to: str, ds: list[str]) -> list[list[float]]:
        return self._mo_hinh.encode([tien_to + d for d in ds], batch_size=16, normalize_embeddings=True,
                                    show_progress_bar=False).tolist()

    def ma_hoa_tai_lieu(self, ds): return self._ma_hoa(self._tl, ds)
    def ma_hoa_cau_hoi(self, ds): return self._ma_hoa(self._ch, ds)


class EmbeddingFactory:
    """FINAI_EMBED_BACKEND = auto (mặc định) | st | hash. auto: không nạp được mô hình thì cảnh báo và dùng hash."""

    @staticmethod
    def create() -> EmbeddingModel:
        backend = os.getenv("FINAI_EMBED_BACKEND", "auto").strip().lower()
        if backend not in {"auto", "st", "hash"}:
            raise ValueError("FINAI_EMBED_BACKEND chỉ nhận auto, st hoặc hash")
        if backend == "hash":
            return HashEmbedding()
        ten = os.getenv("FINAI_EMBED_MODEL", MODEL_MAC_DINH)
        try:
            return SentenceTransformerEmbedding(ten)
        except Exception as loi:  # noqa: BLE001
            if backend == "st":
                raise RuntimeError(f"Không nạp được mô hình embedding '{ten}': {loi}") from loi
            log.warning("Không nạp được mô hình '%s' (%s); dùng embedding 'hash' CHỈ ĐỂ THỬ NGHIỆM.", ten, loi)
            return HashEmbedding()


# ---------------------------------------------------------------------------------------------------------------
# Kho vector
# ---------------------------------------------------------------------------------------------------------------
class VectorStore:
    """ChromaDB: embedding tự tính rồi đưa vào Chroma; tên mô hình + số chiều ghi vào metadata để không trộn không gian."""

    def __init__(self, thu_muc_db: Path | None = None, ham: EmbeddingModel | None = None) -> None:
        self._thu_muc = Path(thu_muc_db or os.getenv("FINAI_CHROMA_DIR", DATA_DIR / "chroma"))
        self._ham = ham

    @property
    def ham(self) -> EmbeddingModel:
        if self._ham is None:
            self._ham = EmbeddingFactory.create()
        return self._ham

    def _client(self):
        import chromadb
        self._thu_muc.mkdir(parents=True, exist_ok=True)
        return chromadb.PersistentClient(path=str(self._thu_muc))

    def _bo_suu_tap(self, client, tao_moi: bool):
        if tao_moi:
            try:
                client.delete_collection(TEN_BO_SUU_TAP)
            except Exception:  # noqa: BLE001
                pass
        bst = client.get_or_create_collection(TEN_BO_SUU_TAP, embedding_function=None, metadata={
            "hnsw:space": "cosine", "mo_hinh_embedding": self.ham.ten, "so_chieu": self.ham.so_chieu})
        da_nap = (bst.metadata or {}).get("mo_hinh_embedding")
        if da_nap and da_nap != self.ham.ten:
            raise RuntimeError(f"Bộ sưu tập được nạp bằng '{da_nap}' nhưng đang dùng '{self.ham.ten}'. "
                               "Nạp lại với reset hoặc đặt FINAI_EMBED_MODEL/FINAI_EMBED_BACKEND như lúc nạp.")
        return bst

    @staticmethod
    def _pham_vi_tu_id(chunk_id: str) -> str:
        m = re.match(r"^[A-Za-z0-9]+-\d{4}-(hop_nhat|rieng_le)-\d+$", chunk_id or "")
        return m.group(1) if m else "khong_ro"

    @classmethod
    def chuan_bi_chunk(cls, chunk: dict) -> dict | None:
        """Làm sạch một chunk và dựng (id, văn bản để embedding, văn bản lưu, metadata). None nếu không dùng được."""
        van_ban = TextTools.lam_sach(chunk.get("van_ban", ""))
        chu_cai = sum(c.isalpha() for c in re.sub(r"\s", "", van_ban))
        if len(van_ban) < 40 or chu_cai < 0.15 * len(re.sub(r"\s", "", van_ban)):
            return None
        muc = re.sub(r"\s+", " ", unicodedata.normalize("NFC", str(chunk.get("muc_thuyet_minh", "")))).strip()
        ma_dn, ky, cid = str(chunk["ma_dn"]).upper(), int(chunk["ky"]), str(chunk["chunk_id"])
        return {"id": cid, "de_nhung": f"{ma_dn} năm {ky} - {muc}\n{van_ban}", "van_ban": van_ban,
                "metadata": {"ma_dn": ma_dn, "ky": ky, "pham_vi": cls._pham_vi_tu_id(cid), "muc_thuyet_minh": muc,
                             "trang_bat_dau": int(chunk.get("trang_bat_dau", 0)),
                             "trang_ket_thuc": int(chunk.get("trang_ket_thuc", 0)), "tep": str(chunk.get("tep", "")),
                             "loai_noi_dung": TextTools.phan_loai(van_ban), "so_ky_tu": len(van_ban)}}

    def nap_chunks(self, duong_chunks: Path, reset: bool = True, kich_thuoc_lo: int = 64) -> dict:
        """Nạp chunks.jsonl. Idempotent (upsert theo chunk_id); reset=False xóa chunk cũ của (dn, kỳ, phạm vi) có trong tệp mới."""
        client = self._client()
        bst = self._bo_suu_tap(client, tao_moi=reset)
        with open(duong_chunks, encoding="utf-8") as f:
            tho = [json.loads(d) for d in f if d.strip()]
        chuan_bi = list({x["id"]: x for x in (self.chuan_bi_chunk(c) for c in tho) if x}.values())
        if not reset:
            for dn, ky, pv in sorted({(x["metadata"]["ma_dn"], x["metadata"]["ky"], x["metadata"]["pham_vi"]) for x in chuan_bi}):
                bst.delete(where={"$and": [{"ma_dn": dn}, {"ky": ky}, {"pham_vi": pv}]})
        lo_max = min(kich_thuoc_lo, client.get_max_batch_size())
        for i in range(0, len(chuan_bi), lo_max):
            lo = chuan_bi[i:i + lo_max]
            bst.upsert(ids=[x["id"] for x in lo], embeddings=self.ham.ma_hoa_tai_lieu([x["de_nhung"] for x in lo]),
                       documents=[x["van_ban"] for x in lo], metadatas=[x["metadata"] for x in lo])
        return {"so_chunk_doc": len(tho), "so_chunk_nap": len(chuan_bi), "so_bo_qua": len(tho) - len(chuan_bi),
                "tong_trong_db": bst.count(), "mo_hinh": self.ham.ten, "so_chieu": self.ham.so_chieu}

    @staticmethod
    def _bo_loc(ma_dn, ky, loai_noi_dung, pham_vi) -> dict | None:
        dk = []
        if ma_dn:
            dk.append({"ma_dn": str(ma_dn).upper()})
        if ky not in (None, ""):
            dk.append({"ky": int(ky)})
        if loai_noi_dung:
            dk.append({"loai_noi_dung": loai_noi_dung})
        if pham_vi:
            dk.append({"pham_vi": pham_vi})
        return None if not dk else dk[0] if len(dk) == 1 else {"$and": dk}

    def truy_van(self, cau_hoi: str, k: int = 5, ma_dn: str | None = None, ky: int | str | None = None,
                 loai_noi_dung: str | None = None, pham_vi: str | None = None, trong_so_tu_khoa: float = 0.25) -> list[dict]:
        """Tối đa k đoạn gần nhất, xếp lại bằng 0.75 x cosine + 0.25 x tỉ lệ từ khóa trùng (bộ lọc áp dụng trong Chroma)."""
        bst = self._bo_suu_tap(self._client(), tao_moi=False)
        if bst.count() == 0:
            return []
        kq = bst.query(query_embeddings=self.ham.ma_hoa_cau_hoi([cau_hoi]), n_results=min(max(k * 4, 20), bst.count()),
                       where=self._bo_loc(ma_dn, ky, loai_noi_dung, pham_vi), include=["documents", "metadatas", "distances"])
        tu_hoi = TextTools.tu_khoa(cau_hoi)
        ra = []
        for cid, doc, md, kc in zip(kq["ids"][0], kq["documents"][0], kq["metadatas"][0], kq["distances"][0]):
            cos = 1.0 - float(kc)
            trung = len(tu_hoi & TextTools.tu_khoa(md.get("muc_thuyet_minh", "") + " " + doc)) / len(tu_hoi) if tu_hoi else 0.0
            ra.append({"id": cid, "diem": (1 - trong_so_tu_khoa) * cos + trong_so_tu_khoa * trung, "cosine": cos,
                       "tu_khoa": trung, "ma_dn": md["ma_dn"], "ky": md["ky"], "muc": md["muc_thuyet_minh"],
                       "trang_bat_dau": md["trang_bat_dau"], "trang_ket_thuc": md["trang_ket_thuc"], "tep": md["tep"],
                       "loai_noi_dung": md["loai_noi_dung"], "van_ban": doc})
        ra.sort(key=lambda r: r["diem"], reverse=True)
        return ra[:k]

    @staticmethod
    def xay_ngu_canh(ket_qua: Iterable[dict], toi_da_ky_tu: int = 6000) -> str:
        """Ghép các đoạn tìm được thành khối ngữ cảnh có nguồn trích dẫn [DN năm, trang, mục]."""
        phan, tong = [], 0
        for r in ket_qua:
            trang = (f"trang {r['trang_bat_dau']}" if r["trang_bat_dau"] == r["trang_ket_thuc"]
                     else f"trang {r['trang_bat_dau']}-{r['trang_ket_thuc']}")
            khoi = f"[{r['ma_dn']} {r['ky']}, {trang}, mục: {r['muc']}]\n{r['van_ban']}"
            if tong + len(khoi) > toi_da_ky_tu and phan:
                break
            phan.append(khoi)
            tong += len(khoi)
        return "\n\n---\n\n".join(phan)

    def thong_ke(self) -> dict:
        try:
            bst = self._client().get_collection(TEN_BO_SUU_TAP, embedding_function=None)
        except Exception:  # noqa: BLE001 - chưa nạp, hoặc chưa cài chromadb
            return {"ton_tai": False}
        md = bst.get(include=["metadatas"])["metadatas"]
        return {"ton_tai": True, "tong": bst.count(), "mo_hinh": (bst.metadata or {}).get("mo_hinh_embedding"),
                "theo_dn_ky": dict(sorted(Counter(f"{m['ma_dn']}-{m['ky']}" for m in md).items())),
                "theo_loai": dict(Counter(m["loai_noi_dung"] for m in md))}


# ---------------------------------------------------------------------------------------------------------------
# Chatbot
# ---------------------------------------------------------------------------------------------------------------
class QueryScopeResolver:
    """Xác định doanh nghiệp/năm từ tham số hoặc câu hỏi. Không đoán doanh nghiệp khi mơ hồ."""

    def __init__(self, kho: DataRepository) -> None:
        self._kho = kho

    def xac_dinh(self, cau_hoi: str, ma_dn: str | None, ky: int | str | None) -> dict:
        muc_luc = self._kho.danh_muc()
        gia_dinh: list[str] = []
        if ma_dn:
            ma_dn = str(ma_dn).strip().upper()
        else:
            q = VietnameseText.bo_dau_an_toan(cau_hoi)
            thay = {m for m in muc_luc if re.search(rf"\b{re.escape(m.lower())}\b", q)}
            thay |= {m for bd, m in self._kho.BI_DANH.items() if VietnameseText.bo_dau_an_toan(bd) in q and m in muc_luc}
            if len(thay) == 1:
                ma_dn = next(iter(thay))
            elif len(muc_luc) == 1:
                ma_dn = next(iter(muc_luc))
            else:
                ds = ", ".join(sorted(muc_luc))
                return {"ma_dn": None, "ky": None, "gia_dinh": [], "can_lam_ro":
                        ("Bạn đang hỏi về doanh nghiệp nào? " if not thay else
                         f"Câu hỏi nêu nhiều doanh nghiệp ({', '.join(sorted(thay))}). Mỗi lần chỉ hỏi một doanh nghiệp. ")
                        + f"Hiện có dữ liệu: {ds}."}
        if ma_dn not in muc_luc:
            return {"ma_dn": ma_dn, "ky": None, "gia_dinh": [], "can_lam_ro":
                    f"Chưa có dữ liệu cho '{ma_dn}'. Hiện có: {', '.join(sorted(muc_luc))}."}
        cac_ky = muc_luc[ma_dn]
        if ky in (None, ""):
            m = re.search(r"\b(20\d{2})\b", cau_hoi)
            ky = int(m.group(1)) if m else None
        if ky is None:
            ky = max(cac_ky)
            gia_dinh.append(f"Câu hỏi không nêu năm nên dùng năm mới nhất có dữ liệu: {ky}.")
        ky = int(ky)
        if ky not in cac_ky:
            return {"ma_dn": ma_dn, "ky": ky, "gia_dinh": [], "can_lam_ro":
                    f"Chưa có dữ liệu {ma_dn} năm {ky}. Các năm có: {', '.join(map(str, cac_ky))}."}
        return {"ma_dn": ma_dn, "ky": ky, "gia_dinh": gia_dinh, "can_lam_ro": None}


class FinancialContextBuilder:
    """Dựng khối ngữ cảnh số liệu có cấu trúc (chỉ tiêu BCTC + chỉ số) cho câu hỏi."""

    def __init__(self, kho: DataRepository) -> None:
        self._kho = kho

    @staticmethod
    def _tu(s) -> set[str]:
        """Tách từ an toàn, bỏ cụm gây nhiễu và từ chung ('ngân hàng' trong 'vay ngân hàng' chỉ bên cho vay)."""
        if s is None or (not isinstance(s, str) and pd.isna(s)):
            return set()
        sach = re.sub(r"\bngan hang\b", " ", VietnameseText.bo_dau_an_toan(s))
        return {w for w in re.findall(r"[a-z]+", sach) if len(w) > 1 and w not in TU_BO_QUA}

    def tim_chi_tieu(self, cau_hoi: str, items: pd.DataFrame, toi_da: int = 6) -> list[dict]:
        if items.empty:
            return []
        ten_ma = {m.lower() for m in self._kho.TEN_DOANH_NGHIEP} | set(self._kho.BI_DANH)
        q = self._tu(cau_hoi) - {w for w in VietnameseText.bo_dau_an_toan(cau_hoi).split() if w in ten_ma}
        ma_nhac = {AccountCode.chuan(m) for m in re.findall(r"\bm[aã]\s*(?:s[oố])?\s*(\d{2,3}[ab]?)\b", cau_hoi.lower())}
        ung_vien = items.assign(ten=items["ten_chi_tieu"].fillna("").astype(str).str.replace(r" #\d+$", "", regex=True))
        ung_vien = ung_vien.drop_duplicates(["bao_cao", "ma_so_chuan", "ten_chi_tieu"])
        cac_ten = [self._tu(t) for t in ung_vien["ten"]]
        df = Counter(w for n in cac_ten for w in n)
        if not df:
            return []
        idf = lambda w: math.log(1 + len(cac_ten) / df[w])  # noqa: E731
        q = {w for w in q if df[w] > 0}
        doi_lap = [("ngan", "dai"), ("dai", "ngan"), ("dau", "cuoi"), ("cuoi", "dau")]
        tong_q = sum(idf(w) for w in q)
        tu_chinh = max(q, key=idf) if q else None
        cham = []
        for r, n in zip(ung_vien.itertuples(), cac_ten):
            if r.ma_so_chuan in ma_nhac:
                cham.append((1.0, r))
                continue
            if not q or not n or tu_chinh not in n:
                continue
            if any(a in q and b not in q and b in n for a, b in doi_lap):
                continue
            chung = sum(idf(w) for w in q & n)
            if chung:
                cham.append((0.65 * chung / tong_q + 0.35 * chung / sum(idf(w) for w in n), r))
        if not cham:
            return []
        cham.sort(key=lambda x: -x[0])
        nguong = max(0.55, 0.85 * cham[0][0])
        return [{"diem": d, "bao_cao": r.bao_cao, "ma_so": r.ma_so_chuan, "ten": r.ten_chi_tieu, "gia_tri": float(r.gia_tri_chuan),
                 "tep": r.tep, "trang": int(r.trang) if pd.notna(r.trang) else None}
                for d, r in cham if d >= nguong][:toi_da]

    def tim_chi_so(self, cau_hoi: str, ma_dn: str, ky: int) -> list[dict]:
        q = VietnameseText.bo_dau_an_toan(cau_hoi)
        ten = list(dict.fromkeys(t for cum, t in TU_KHOA_CHI_SO if cum in q))
        if not ten:
            return []
        cs = self._kho.chi_so_ky(ma_dn, ky)
        return [{"ten": t, **cs[t]} for t in ten if t in cs]

    @staticmethod
    def _dinh_dang_chi_so(c: dict) -> str:
        v, dv = c["gia_tri"], c.get("don_vi", "")
        if dv == "ti_le":
            return f"{F.so(v * 100, 2)}%"
        if dv == "lan":
            return f"{F.so(v, 2)} lần"
        if dv == "ngay":
            return f"{F.so(v, 1)} ngày"
        if dv == "dong":
            return F.tien(v)
        return F.so(v, 2)

    def dung(self, ma_dn: str, ky: int, cau_hoi: str, items_tat_ca: pd.DataFrame) -> tuple[str, list[dict]]:
        """Khối ngữ cảnh số liệu và danh sách dòng đã dùng (trả về giao diện để người dùng tự đối chiếu)."""
        if items_tat_ca.empty:
            return "", []
        it_ky = items_tat_ca[items_tat_ca["ky"].astype(str) == str(ky)]
        it_truoc = items_tat_ca[items_tat_ca["ky"].astype(str) == str(ky - 1)]
        dong, da_dung = [], []
        for c in self.tim_chi_tieu(cau_hoi, it_ky):
            s = f"- {self._kho.LOAI_BAO_CAO_TEN.get(c['bao_cao'], c['bao_cao'])} | Mã {c['ma_so']} | {c['ten']}: {F.tien(c['gia_tri'])}"
            truoc = it_truoc[(it_truoc["bao_cao"] == c["bao_cao"]) & (it_truoc["ma_so_chuan"] == c["ma_so"])]
            if len(truoc):
                s += f"; năm {ky - 1}: {F.tien(float(truoc.iloc[0]['gia_tri_chuan']))}"
            dong.append(s + f" [{c['tep']}, trang {c['trang']}]")
            da_dung.append({**c, "loai": "chi_tieu"})
        for c in self.tim_chi_so(cau_hoi, ma_dn, ky):
            s = f"- Chỉ số {c['ten']}: {self._dinh_dang_chi_so(c)} ({c['trang_thai'].replace('_', ' ')})"
            if c["trang_thai"] == "uoc_tinh" and c["ghi_chu"]:
                s += f"; ghi chú: {c['ghi_chu']}"
            dong.append(s)
            da_dung.append({**c, "loai": "chi_so"})
        if not dong:
            return "", []
        return (f"[SỐ LIỆU CÓ CẤU TRÚC - {self._kho.ten_doanh_nghiep(ma_dn)} ({ma_dn}), năm {ky}; đơn vị đồng]\n"
                + "\n".join(dong), da_dung)


class RagChatbot(BaseService):
    def __init__(self, kho: DataRepository, llm: LLMClient, store: VectorStore | None = None) -> None:
        super().__init__()
        self._kho, self._llm, self._store = kho, llm, store or VectorStore()
        self._scope, self._ctx = QueryScopeResolver(kho), FinancialContextBuilder(kho)

    @staticmethod
    def _tra_loi_khong_llm(khoi_so: str, loi: str) -> str:
        return ("Không gọi được mô hình ngôn ngữ nên tôi chỉ liệt kê số liệu tìm được cho câu hỏi của bạn "
                f"(lỗi: {loi}).\n\n{khoi_so}" if khoi_so else
                f"Không gọi được mô hình ngôn ngữ và không có số liệu có cấu trúc khớp câu hỏi (lỗi: {loi}).")

    def hoi_dap(self, cau_hoi: str, ma_dn: str | None = None, ky: int | str | None = None, k: int = 5) -> dict:
        kq = {"cau_hoi": cau_hoi, "tra_loi": "", "trich_dan": [], "so_lieu_su_dung": [], "gia_dinh": [],
              "da_kiem_so": None, "canh_bao_so": [], "llm_ok": None, "can_lam_ro": None}
        try:
            pv = self._scope.xac_dinh(cau_hoi, ma_dn, ky)
        except FileNotFoundError as loi:
            kq["tra_loi"] = str(loi)
            return kq
        kq["gia_dinh"] = pv["gia_dinh"]
        if pv["can_lam_ro"]:
            kq.update(tra_loi=pv["can_lam_ro"], can_lam_ro=pv["can_lam_ro"])
            return kq
        ma_dn, ky = pv["ma_dn"], pv["ky"]
        khoi_so, kq["so_lieu_su_dung"] = self._ctx.dung(ma_dn, ky, cau_hoi, self._kho.items(ma_dn))
        cac_chunks: list[dict] = []
        try:
            cac_chunks = self._store.truy_van(cau_hoi, k=k, ma_dn=ma_dn, ky=ky)
            khoi_tm = VectorStore.xay_ngu_canh(cac_chunks, toi_da_ky_tu=3000)
        except Exception as loi:  # noqa: BLE001 - vector DB chưa nạp/lỗi không được làm hỏng phần số liệu
            self.log.warning("Bỏ qua thuyết minh: %s", loi)
            khoi_tm = ""
        kq["trich_dan"] = [{"chunk_id": c["id"], "ma_dn": c["ma_dn"], "ky": c["ky"], "trang_bat_dau": c["trang_bat_dau"],
                            "trang_ket_thuc": c["trang_ket_thuc"], "muc": c["muc"], "cac_muc": c.get("cac_muc", ""),
                            "tep": c["tep"], "diem_tin_cay": round(c["diem"], 3)} for c in cac_chunks]
        if not khoi_so and not khoi_tm:
            kq["tra_loi"] = "Không tìm thấy trong dữ liệu đã nạp."
            return kq
        ngu_canh = "\n\n".join(x for x in (khoi_so, f"[THUYẾT MINH BCTC]\n{khoi_tm}" if khoi_tm else "") if x)
        try:
            tra_loi = self._llm.generate(prompt=f"Câu hỏi: {cau_hoi}", system_prompt=PROMPT_HE_THONG.format(ngu_canh=ngu_canh))
            kq["llm_ok"] = True
        except LLMError as loi:
            kq.update(tra_loi=self._tra_loi_khong_llm(khoi_so, str(loi)), llm_ok=False)
            return kq
        sai = [x["so"] for x in NumberAuditor.kiem_tra_van_ban(tra_loi, NumberAuditor.so_trong_ngu_canh(ngu_canh), [ky, ky - 1])
               if x["trang_thai"] == "UNMATCHED"]
        kq.update(da_kiem_so=not sai, canh_bao_so=sai)
        if sai:
            tra_loi += ("\n\n⚠️ Lưu ý: các số sau không có trong dữ liệu nguồn, cần kiểm tra lại với báo cáo gốc: "
                        + ", ".join(dict.fromkeys(sai)))
        kq["tra_loi"] = tra_loi
        return kq
