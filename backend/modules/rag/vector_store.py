"""
Nạp thuyết minh (chunks.jsonl) vào ChromaDB và truy vấn có lọc theo doanh nghiệp/năm.

  Input : data/processed/chunks.jsonl
  Output: data/chroma/ (ChromaDB lưu trên đĩa, bộ sưu tập 'thuyet_minh_bctc')

Thiết kế
- Embedding tự tính rồi đưa vào Chroma (không dùng embedding function của Chroma): tránh cảnh Chroma tự tải mô hình
  tiếng Anh mặc định, và tránh xung đột cấu hình khi mở lại bộ sưu tập. Tên mô hình + số chiều được ghi vào metadata
  của bộ sưu tập; mở lại bằng mô hình khác sẽ báo lỗi thay vì trộn hai không gian vector.
- Mô hình mặc định: intfloat/multilingual-e5-small (đa ngôn ngữ, gồm tiếng Việt, 384 chiều, nhỏ nên chạy được trên CPU).
  Đổi bằng FINAI_EMBED_MODEL (ví dụ BAAI/bge-m3 cho chất lượng cao hơn, nặng hơn). Họ e5 cần tiền tố 'passage: ' / 'query: '.
- Phương án dự phòng 'hash' không cần tải gì (băm n-gram từ đã bỏ dấu). Chỉ dùng để chạy thử/kiểm thử: chất lượng ngữ nghĩa
  thấp hơn mô hình thật. FINAI_EMBED_BACKEND = auto (mặc định) | st | hash. Ở chế độ auto, nếu không nạp được mô hình thì
  cảnh báo và chuyển sang hash (ghi rõ trong metadata nên không bị nhầm).
- Truy vấn: lấy ứng viên bằng độ tương đồng cosine rồi xếp lại có pha điểm từ khóa (so khớp không dấu) để tìm tốt
  tên mục/chỉ tiêu/con số cụ thể, vốn là chỗ vector hay yếu.

Lệnh:
  python -m modules.rag.vector_store nap [--chunks đường_dẫn] [--giu-lai]
  python -m modules.rag.vector_store hoi "vay ngắn hạn ngân hàng nào" --dn VNM --ky 2024 -k 5
  python -m modules.rag.vector_store thong-ke
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import math
import os
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Callable, Iterable

log = logging.getLogger("finai.rag")

TEN_BO_SUU_TAP = "thuyet_minh_bctc"
MODEL_MAC_DINH = "intfloat/multilingual-e5-small"
SO_CHIEU_HASH = 768


# ---- Tiện ích văn bản --------------------------------------------------------

def bo_dau(s: str) -> str:
    s = unicodedata.normalize("NFD", (s or "").replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def lam_sach_van_ban(van_ban: str) -> str:
    """Chuẩn hóa NFC, đưa '\\n' dạng chữ về xuống dòng, gộp khoảng trắng OCR, bỏ dòng chỉ gồm ký tự rác."""
    t = unicodedata.normalize("NFC", van_ban or "").replace("\\\\n", "\n").replace("\\n", "\n")
    dong = []
    for d in t.splitlines():
        d = re.sub(r"[ \t\u00a0]+", " ", d).strip()
        if len(re.sub(r"[\W_]+", "", d)) >= 2:
            dong.append(d)
    return "\n".join(dong)


def tu_khoa(s: str) -> set[str]:
    """Tập từ không dấu, bỏ từ quá ngắn. Dùng cho điểm từ khóa và hash embedding."""
    return {w for w in re.findall(r"[a-z0-9]+", bo_dau(s).lower()) if len(w) > 1}


def phan_loai_noi_dung(van_ban: str) -> str:
    s = re.sub(r"\s", "", van_ban)
    return "bang_so" if s and sum(c.isdigit() for c in s) / len(s) > 0.45 else "van_ban"


# ---- Embedding ----------------------------------------------------------------

class HamNhung:
    """Bao một mô hình embedding: ma_hoa_tai_lieu / ma_hoa_cau_hoi trả về danh sách vector đã chuẩn hóa L2."""

    def __init__(self, ten: str, so_chieu: int, tai_lieu: Callable[[list[str]], list[list[float]]],
                 cau_hoi: Callable[[list[str]], list[list[float]]]):
        self.ten, self.so_chieu, self.ma_hoa_tai_lieu, self.ma_hoa_cau_hoi = ten, so_chieu, tai_lieu, cau_hoi


def _hash_vector(van_ban: str) -> list[float]:
    """Vector băm có dấu: từ đơn + cặp từ liền kề, trọng số log(1 + tf), chuẩn hóa L2. Không cần tải mô hình."""
    tu = re.findall(r"[a-z0-9]+", bo_dau(van_ban).lower())
    dem = Counter(tu) + Counter(f"{a}_{b}" for a, b in zip(tu, tu[1:]))
    v = [0.0] * SO_CHIEU_HASH
    for w, c in dem.items():
        h = int.from_bytes(hashlib.blake2b(w.encode(), digest_size=8).digest(), "big")
        v[h % SO_CHIEU_HASH] += (1.0 if (h >> 63) & 1 else -1.0) * math.log1p(c)
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


def _ham_hash() -> HamNhung:
    f = lambda ds: [_hash_vector(d) for d in ds]  # noqa: E731
    return HamNhung(f"hash-{SO_CHIEU_HASH}", SO_CHIEU_HASH, f, f)


def _ham_sentence_transformers(ten_mo_hinh: str) -> HamNhung:
    from sentence_transformers import SentenceTransformer

    mo_hinh = SentenceTransformer(ten_mo_hinh)
    mo_hinh.max_seq_length = min(512, mo_hinh.max_seq_length or 512)
    la_e5 = "e5" in ten_mo_hinh.lower()
    tien_to_tl, tien_to_ch = ("passage: ", "query: ") if la_e5 else ("", "")

    def ma_hoa(tien_to):
        return lambda ds: mo_hinh.encode([tien_to + d for d in ds], batch_size=16, normalize_embeddings=True,
                                         show_progress_bar=False).tolist()

    return HamNhung(ten_mo_hinh, int(mo_hinh.get_sentence_embedding_dimension()), ma_hoa(tien_to_tl), ma_hoa(tien_to_ch))


def khoi_tao_ham_nhung() -> HamNhung:
    backend = os.getenv("FINAI_EMBED_BACKEND", "auto").strip().lower()
    if backend not in {"auto", "st", "hash"}:
        raise ValueError("FINAI_EMBED_BACKEND chỉ nhận auto, st hoặc hash")
    if backend == "hash":
        return _ham_hash()
    ten = os.getenv("FINAI_EMBED_MODEL", MODEL_MAC_DINH)
    try:
        return _ham_sentence_transformers(ten)
    except Exception as loi:  # thiếu thư viện, không tải được mô hình, hết bộ nhớ...
        if backend == "st":
            raise RuntimeError(f"Không nạp được mô hình embedding '{ten}': {loi}") from loi
        log.warning("Không nạp được mô hình '%s' (%s); dùng embedding 'hash' CHỈ ĐỂ THỬ NGHIỆM. "
                    "Cài sentence-transformers và có mạng để tải mô hình thật.", ten, loi)
        return _ham_hash()


# ---- ChromaDB -----------------------------------------------------------------

def thu_muc_db_mac_dinh() -> Path:
    from core.config import DATA_DIR
    return Path(os.getenv("FINAI_CHROMA_DIR", DATA_DIR / "chroma"))


def _mo_client(thu_muc_db: Path | None):
    import chromadb

    thu_muc = Path(thu_muc_db) if thu_muc_db else thu_muc_db_mac_dinh()
    thu_muc.mkdir(parents=True, exist_ok=True)
    return chromadb.PersistentClient(path=str(thu_muc))


def _mo_bo_suu_tap(client, ham: HamNhung, tao_moi: bool):
    """Mở (hoặc tạo) bộ sưu tập và kiểm tra mô hình embedding khớp với lúc nạp."""
    if tao_moi:
        try:
            client.delete_collection(TEN_BO_SUU_TAP)
        except Exception:
            pass
    bst = client.get_or_create_collection(
        TEN_BO_SUU_TAP, embedding_function=None,
        metadata={"hnsw:space": "cosine", "mo_hinh_embedding": ham.ten, "so_chieu": ham.so_chieu})
    da_nap = (bst.metadata or {}).get("mo_hinh_embedding")
    if da_nap and da_nap != ham.ten:
        raise RuntimeError(
            f"Bộ sưu tập được nạp bằng '{da_nap}' nhưng đang dùng '{ham.ten}'. Nạp lại với --reset hoặc đặt "
            f"FINAI_EMBED_MODEL/FINAI_EMBED_BACKEND như lúc nạp.")
    return bst


def doc_chunks(duong_dan: Path) -> list[dict]:
    with open(duong_dan, encoding="utf-8") as f:
        return [json.loads(d) for d in f if d.strip()]


def _pham_vi_tu_id(chunk_id: str) -> str:
    m = re.match(r"^[A-Za-z0-9]+-\d{4}-(hop_nhat|rieng_le)-\d+$", chunk_id or "")
    return m.group(1) if m else "khong_ro"


def chuan_bi_chunk(chunk: dict) -> dict | None:
    """Làm sạch một chunk và dựng (id, văn bản để embedding, văn bản lưu, metadata). None nếu không dùng được."""
    van_ban = lam_sach_van_ban(chunk.get("van_ban", ""))
    chu_cai = sum(c.isalpha() for c in re.sub(r"\s", "", van_ban))
    if len(van_ban) < 40 or chu_cai < 0.15 * len(re.sub(r"\s", "", van_ban)):
        return None
    muc = re.sub(r"\s+", " ", unicodedata.normalize("NFC", str(chunk.get("muc_thuyet_minh", "")))).strip()
    ma_dn, ky = str(chunk["ma_dn"]).upper(), int(chunk["ky"])
    cid = str(chunk["chunk_id"])
    return {
        "id": cid,
        "de_nhung": f"{ma_dn} năm {ky} - {muc}\n{van_ban}",
        "van_ban": van_ban,
        "metadata": {
            "ma_dn": ma_dn, "ky": ky, "pham_vi": _pham_vi_tu_id(cid), "muc_thuyet_minh": muc,
            "trang_bat_dau": int(chunk.get("trang_bat_dau", 0)), "trang_ket_thuc": int(chunk.get("trang_ket_thuc", 0)),
            "tep": str(chunk.get("tep", "")), "loai_noi_dung": phan_loai_noi_dung(van_ban),
            "so_ky_tu": len(van_ban),
        },
    }


def nap_chunks(duong_chunks: Path, thu_muc_db: Path | None = None, reset: bool = True, kich_thuoc_lo: int = 64,
               ham: HamNhung | None = None) -> dict:
    """Nạp chunks.jsonl vào ChromaDB. reset=True xóa bộ sưu tập cũ; reset=False cập nhật theo (ma_dn, ky, pham_vi).

    Idempotent: chạy lại cùng dữ liệu không nhân đôi (id = chunk_id, dùng upsert). Khi reset=False, các chunk cũ của
    những (ma_dn, ky, pham_vi) có trong tệp mới bị xóa trước khi nạp, để không sót chunk mồ côi sau khi cắt lại.
    """
    ham = ham or khoi_tao_ham_nhung()
    client = _mo_client(thu_muc_db)
    bst = _mo_bo_suu_tap(client, ham, tao_moi=reset)
    tho = doc_chunks(Path(duong_chunks))
    chuan_bi = [x for x in (chuan_bi_chunk(c) for c in tho) if x]
    # id trùng trong tệp (không nên xảy ra) -> giữ bản cuối
    theo_id = {x["id"]: x for x in chuan_bi}
    chuan_bi = list(theo_id.values())

    if not reset:
        for ma_dn, ky, pv in sorted({(x["metadata"]["ma_dn"], x["metadata"]["ky"], x["metadata"]["pham_vi"]) for x in chuan_bi}):
            bst.delete(where={"$and": [{"ma_dn": ma_dn}, {"ky": ky}, {"pham_vi": pv}]})

    lo_toi_da = min(kich_thuoc_lo, client.get_max_batch_size())
    for i in range(0, len(chuan_bi), lo_toi_da):
        lo = chuan_bi[i:i + lo_toi_da]
        bst.upsert(ids=[x["id"] for x in lo], embeddings=ham.ma_hoa_tai_lieu([x["de_nhung"] for x in lo]),
                   documents=[x["van_ban"] for x in lo], metadatas=[x["metadata"] for x in lo])
        log.info("Đã nạp %d/%d chunk", min(i + lo_toi_da, len(chuan_bi)), len(chuan_bi))
    return {"so_chunk_doc": len(tho), "so_chunk_nap": len(chuan_bi), "so_bo_qua": len(tho) - len(chuan_bi),
            "tong_trong_db": bst.count(), "mo_hinh": ham.ten, "so_chieu": ham.so_chieu}


def _bo_loc(ma_dn: str | None, ky: int | str | None, loai_noi_dung: str | None, pham_vi: str | None) -> dict | None:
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


def truy_van(cau_hoi: str, k: int = 5, ma_dn: str | None = None, ky: int | str | None = None,
             loai_noi_dung: str | None = None, pham_vi: str | None = None, thu_muc_db: Path | None = None,
             ham: HamNhung | None = None, trong_so_tu_khoa: float = 0.25) -> list[dict]:
    """Trả về tối đa k đoạn thuyết minh gần nhất, xếp lại bằng 0.75 x cosine + 0.25 x tỉ lệ từ khóa trùng.

    Mỗi kết quả: id, diem (0..1, càng cao càng liên quan), cosine, tu_khoa, ma_dn, ky, muc, trang_bat_dau, trang_ket_thuc,
    tep, loai_noi_dung, van_ban. Bộ lọc ma_dn/ky áp dụng trong Chroma nên không bị chunk của doanh nghiệp khác chen vào.
    """
    ham = ham or khoi_tao_ham_nhung()
    bst = _mo_bo_suu_tap(_mo_client(thu_muc_db), ham, tao_moi=False)
    if bst.count() == 0:
        return []
    kq = bst.query(query_embeddings=ham.ma_hoa_cau_hoi([cau_hoi]), n_results=min(max(k * 4, 20), bst.count()),
                   where=_bo_loc(ma_dn, ky, loai_noi_dung, pham_vi), include=["documents", "metadatas", "distances"])
    tu_hoi = tu_khoa(cau_hoi)
    ra = []
    for cid, doc, md, kc in zip(kq["ids"][0], kq["documents"][0], kq["metadatas"][0], kq["distances"][0]):
        cos = 1.0 - float(kc)
        trung = len(tu_hoi & tu_khoa(md.get("muc_thuyet_minh", "") + " " + doc)) / len(tu_hoi) if tu_hoi else 0.0
        ra.append({"id": cid, "diem": (1 - trong_so_tu_khoa) * cos + trong_so_tu_khoa * trung, "cosine": cos,
                   "tu_khoa": trung, "ma_dn": md["ma_dn"], "ky": md["ky"], "muc": md["muc_thuyet_minh"],
                   "trang_bat_dau": md["trang_bat_dau"], "trang_ket_thuc": md["trang_ket_thuc"], "tep": md["tep"],
                   "loai_noi_dung": md["loai_noi_dung"], "van_ban": doc})
    ra.sort(key=lambda r: r["diem"], reverse=True)
    return ra[:k]


def xay_ngu_canh(ket_qua: Iterable[dict], toi_da_ky_tu: int = 6000) -> str:
    """Ghép các đoạn tìm được thành khối ngữ cảnh có nguồn trích dẫn [DN năm, trang, mục] cho prompt của chatbot."""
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


def thong_ke(thu_muc_db: Path | None = None) -> dict:
    client = _mo_client(thu_muc_db)
    try:
        bst = client.get_collection(TEN_BO_SUU_TAP, embedding_function=None)
    except Exception:
        return {"ton_tai": False}
    md = bst.get(include=["metadatas"])["metadatas"]
    return {"ton_tai": True, "tong": bst.count(), "mo_hinh": (bst.metadata or {}).get("mo_hinh_embedding"),
            "theo_dn_ky": dict(sorted(Counter(f"{m['ma_dn']}-{m['ky']}" for m in md).items())),
            "theo_loai": dict(Counter(m["loai_noi_dung"] for m in md))}


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    p = argparse.ArgumentParser(description="Vector DB cho thuyết minh BCTC")
    sub = p.add_subparsers(dest="lenh", required=True)
    n = sub.add_parser("nap", help="Nạp chunks.jsonl vào ChromaDB")
    n.add_argument("--chunks", type=Path)
    n.add_argument("--db", type=Path)
    n.add_argument("--giu-lai", action="store_true", help="Không xóa bộ sưu tập; cập nhật theo (dn, kỳ, phạm vi)")
    h = sub.add_parser("hoi", help="Truy vấn thử")
    h.add_argument("cau_hoi")
    h.add_argument("--dn")
    h.add_argument("--ky", type=int)
    h.add_argument("-k", type=int, default=5)
    h.add_argument("--db", type=Path)
    t = sub.add_parser("thong-ke")
    t.add_argument("--db", type=Path)
    a = p.parse_args(argv)
    if a.lenh == "nap":
        from core.config import PROCESSED_DIR
        print(nap_chunks(a.chunks or PROCESSED_DIR / "chunks.jsonl", a.db, reset=not a.giu_lai))
    elif a.lenh == "hoi":
        for r in truy_van(a.cau_hoi, a.k, a.dn, a.ky, thu_muc_db=a.db):
            print(f"{r['diem']:.3f} (cos {r['cosine']:.3f}, từ khóa {r['tu_khoa']:.2f}) {r['ma_dn']} {r['ky']} "
                  f"tr.{r['trang_bat_dau']}-{r['trang_ket_thuc']} | {r['muc'][:60]}\n    {r['van_ban'][:160]!r}")
    else:
        print(json.dumps(thong_ke(a.db), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
