"""
Chatbot hỏi đáp BCTC: số liệu có cấu trúc (financial_items, ratios) + thuyết minh (ChromaDB).

Nguyên tắc:
- Số liệu lấy bằng truy vấn xác định từ dữ liệu của pipeline, đã định dạng sẵn (đồng và tỷ đồng) để LLM chỉ việc chép.
- Doanh nghiệp/năm lấy từ tham số hoặc câu hỏi; KHÔNG ngầm mặc định FPT/2024 như bản cũ (trả lời sai doanh nghiệp).
- Câu trả lời của LLM được chạy qua cổng kiểm tra số: số nào không có trong ngữ cảnh bị gắn cảnh báo.
- Ollama lỗi thì vẫn trả số liệu tìm được (không bịa), thay vì một câu báo lỗi trông như câu trả lời.
"""
from __future__ import annotations

import logging
import re
import unicodedata
from pathlib import Path

import pandas as pd

from core.llm import LoiLLM, llm_client
from modules.common import du_lieu as dl
from modules.common import kiem_so

log = logging.getLogger("finai.chatbot")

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


def dl_bo_dau(s: str | None) -> str:
    """Loại bỏ dấu tiếng Việt an toàn cho chuỗi (Xử lý được cả NaN/None/Float)."""
    if s is None or pd.isna(s):
        return ""
    s_str = str(s).lower().replace("đ", "d")
    s_norm = unicodedata.normalize("NFD", s_str)
    return "".join(c for c in s_norm if unicodedata.category(c) != "Mn")


def _tu(s: str | None) -> set[str]:
    """Tách từ an toàn, bỏ các cụm gây nhiễu và từ chung."""
    if s is None or pd.isna(s):
        return set()
    chuoi_bo_dau = dl_bo_dau(s)
    # 'ngân hàng' trong 'vay ngân hàng' chỉ bên cho vay, không phải chỉ tiêu
    s_sach = re.sub(r"\bngan hang\b", " ", chuoi_bo_dau)
    return {w for w in re.findall(r"[a-z]+", s_sach) if len(w) > 1 and w not in TU_BO_QUA}


# ---- Nhận diện doanh nghiệp / năm -------------------------------------------------------

def xac_dinh_pham_vi(cau_hoi: str, ma_dn: str | None, ky: int | str | None) -> dict:
    """Trả về {'ma_dn','ky','gia_dinh':[...],'can_lam_ro': str|None}. Không đoán doanh nghiệp khi mơ hồ."""
    muc_luc = dl.danh_muc()
    gia_dinh: list[str] = []
    if ma_dn:
        ma_dn = str(ma_dn).strip().upper()
    else:
        q = dl_bo_dau(cau_hoi)
        thay = {m for m in muc_luc if re.search(rf"\b{re.escape(m.lower())}\b", q)}
        thay |= {m for bd, m in dl.BI_DANH.items() if dl_bo_dau(bd) in q and m in muc_luc}
        if len(thay) == 1:
            ma_dn = next(iter(thay))
        elif len(muc_luc) == 1:
            ma_dn = next(iter(muc_luc))
        else:
            ds = ", ".join(sorted(muc_luc))
            return {"ma_dn": None, "ky": None, "gia_dinh": [], "can_lam_ro":
                    ("Bạn đang hỏi về doanh nghiệp nào? " if not thay else f"Câu hỏi nêu nhiều doanh nghiệp ({', '.join(sorted(thay))}). "
                     "Mỗi lần chỉ hỏi một doanh nghiệp. ") + f"Hiện có dữ liệu: {ds}."}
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


# ---- Số liệu có cấu trúc ---------------------------------------------------------------------

def tim_chi_tieu(cau_hoi: str, items: pd.DataFrame, toi_da: int = 6) -> list[dict]:
    """Chọn các dòng financial_items liên quan nhất tới câu hỏi."""
    import math
    from collections import Counter

    if items.empty:
        return []

    ten_ma = {m.lower() for m in dl.TEN_DOANH_NGHIEP} | set(dl.BI_DANH)
    q = _tu(cau_hoi) - {w for w in dl_bo_dau(cau_hoi).split() if w in ten_ma}
    ma_nhac = {dl.chuan_ma(m) for m in re.findall(r"\bm[aã]\s*(?:s[oố])?\s*(\d{2,3}[ab]?)\b", cau_hoi.lower())}
    
    ung_vien = items.assign(ten=items["ten_chi_tieu"].fillna("").astype(str).str.replace(r" #\d+$", "", regex=True))
    ung_vien = ung_vien.drop_duplicates(["bao_cao", "ma_so_chuan", "ten_chi_tieu"])
    cac_ten = [_tu(t) for t in ung_vien["ten"]]
    
    df = Counter(w for n in cac_ten for w in n)
    if not df:
        return []

    idf = lambda w: math.log(1 + len(cac_ten) / df[w])  # noqa: E731
    q = {w for w in q if df[w] > 0}            # từ không xuất hiện ở tên chỉ tiêu nào (vd 'ngân hàng') bị bỏ qua
    doi_lap = [("ngan", "dai"), ("dai", "ngan"), ("dau", "cuoi"), ("cuoi", "dau")]   # (từ trong câu hỏi, từ bị loại)
    tong_q = sum(idf(w) for w in q)
    tu_chinh = max(q, key=idf) if q else None   # từ hiếm nhất (vd 'vay'): ứng viên không chứa nó thì lạc đề
    cham = []
    
    for r, n in zip(ung_vien.itertuples(), cac_ten):
        if r.ma_so_chuan in ma_nhac:
            cham.append((1.0, r))
            continue
        if not q or not n:
            continue
        if tu_chinh not in n:
            continue
        if any(a in q and b not in q and b in n for a, b in doi_lap):
            continue                              # vd hỏi 'vay ngắn hạn' thì không trả 'vay dài hạn'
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


def tim_chi_so(cau_hoi: str, ma_dn: str, ky: int) -> list[dict]:
    q = dl_bo_dau(cau_hoi)
    ten = list(dict.fromkeys(t for cum, t in TU_KHOA_CHI_SO if cum in q))
    if not ten:
        return []
    cs = dl.lay_chi_so(ma_dn, ky)
    return [{"ten": t, **cs[t]} for t in ten if t in cs]


def _dinh_dang_chi_so(c: dict) -> str:
    v, dv = c["gia_tri"], c.get("don_vi", "")
    if dv == "ti_le":
        return f"{dl.dinh_dang_so(v * 100, 2)}%"
    if dv == "lan":
        return f"{dl.dinh_dang_so(v, 2)} lần"
    if dv == "ngay":
        return f"{dl.dinh_dang_so(v, 1)} ngày"
    if dv == "dong":
        return dl.dinh_dang_tien(v)
    return dl.dinh_dang_so(v, 2)


def dung_ngu_canh_so(ma_dn: str, ky: int, cau_hoi: str, items_tat_ca: pd.DataFrame) -> tuple[str, list[dict]]:
    """Khối ngữ cảnh số liệu và danh sách dòng đã dùng (trả về cho giao diện để người dùng tự đối chiếu)."""
    if items_tat_ca.empty:
        return "", []

    it_ky = items_tat_ca[items_tat_ca["ky"].astype(str) == str(ky)]
    it_truoc = items_tat_ca[items_tat_ca["ky"].astype(str) == str(ky - 1)]
    dong, da_dung = [], []
    
    for c in tim_chi_tieu(cau_hoi, it_ky):
        s = f"- {dl.LOAI_BAO_CAO_TEN.get(c['bao_cao'], c['bao_cao'])} | Mã {c['ma_so']} | {c['ten']}: {dl.dinh_dang_tien(c['gia_tri'])}"
        truoc = it_truoc[(it_truoc["bao_cao"] == c["bao_cao"]) & (it_truoc["ma_so_chuan"] == c["ma_so"])]
        if len(truoc):
            s += f"; năm {ky - 1}: {dl.dinh_dang_tien(float(truoc.iloc[0]['gia_tri_chuan']))}"
        s += f" [{c['tep']}, trang {c['trang']}]"
        dong.append(s)
        da_dung.append({**c, "loai": "chi_tieu"})
        
    for c in tim_chi_so(cau_hoi, ma_dn, ky):
        s = f"- Chỉ số {c['ten']}: {_dinh_dang_chi_so(c)} ({c['trang_thai'].replace('_', ' ')})"
        if c["trang_thai"] == "uoc_tinh" and c["ghi_chu"]:
            s += f"; ghi chú: {c['ghi_chu']}"
        dong.append(s)
        da_dung.append({**c, "loai": "chi_so"})
        
    if not dong:
        return "", []
        
    return f"[SỐ LIỆU CÓ CẤU TRÚC - {dl.ten_doanh_nghiep(ma_dn)} ({ma_dn}), năm {ky}; đơn vị đồng]\n" + "\n".join(dong), da_dung


# ---- Hỏi đáp ---------------------------------------------------------------------------------

def _tra_loi_khong_llm(cau_hoi: str, khoi_so: str, loi: str) -> str:
    return ("Không gọi được mô hình ngôn ngữ nên tôi chỉ liệt kê số liệu tìm được cho câu hỏi của bạn "
            f"(lỗi: {loi}).\n\n{khoi_so}" if khoi_so else
            f"Không gọi được mô hình ngôn ngữ và không có số liệu có cấu trúc khớp câu hỏi (lỗi: {loi}).")


def hoi_dap_rag(cau_hoi: str, ma_dn: str | None = None, ky: int | str | None = None, k: int = 5,
                thu_muc_db: Path | None = None) -> dict:
    """Trả lời một câu hỏi. Trả về dict: cau_hoi, tra_loi, trich_dan, so_lieu_su_dung, gia_dinh, da_kiem_so,
    canh_bao_so, llm_ok, can_lam_ro."""
    kq = {"cau_hoi": cau_hoi, "tra_loi": "", "trich_dan": [], "so_lieu_su_dung": [], "gia_dinh": [],
          "da_kiem_so": None, "canh_bao_so": [], "llm_ok": None, "can_lam_ro": None}
          
    try:
        pv = xac_dinh_pham_vi(cau_hoi, ma_dn, ky)
    except FileNotFoundError as loi:
        kq["tra_loi"] = str(loi)
        return kq
        
    kq["gia_dinh"] = pv["gia_dinh"]
    if pv["can_lam_ro"]:
        kq.update(tra_loi=pv["can_lam_ro"], can_lam_ro=pv["can_lam_ro"])
        return kq
        
    ma_dn, ky = pv["ma_dn"], pv["ky"]

    khoi_so, kq["so_lieu_su_dung"] = dung_ngu_canh_so(ma_dn, ky, cau_hoi, dl.doc_items(ma_dn))

    cac_chunks: list[dict] = []
    try:
        from modules.rag.vector_store import truy_van, xay_ngu_canh
        cac_chunks = truy_van(cau_hoi, k=k, ma_dn=ma_dn, ky=ky, thu_muc_db=thu_muc_db)
        khoi_tm = xay_ngu_canh(cac_chunks, toi_da_ky_tu=3000)
    except Exception as loi:  # noqa: BLE001 - vector DB chưa nạp/lỗi không được làm hỏng phần số liệu
        log.warning("Bỏ qua thuyết minh: %s", loi)
        khoi_tm = ""
        
    kq["trich_dan"] = [{"chunk_id": c["id"], "ma_dn": c["ma_dn"], "ky": c["ky"], "trang_bat_dau": c["trang_bat_dau"],
                        "trang_ket_thuc": c["trang_ket_thuc"], "muc": c["muc"], "cac_muc": c.get("cac_muc", ""),
                        "tep": c["tep"], "diem_tin_cay": round(c["diem"], 3)} for c in cac_chunks]

    if not khoi_so and not khoi_tm:
        kq["tra_loi"] = "Không tìm thấy trong dữ liệu đã nạp."
        return kq
        
    ngu_canh = "\n\n".join(x for x in (khoi_so, f"[THUYẾT MINH BCTC]\n{khoi_tm}" if khoi_tm else "") if x)

    try:
        tra_loi = llm_client.generate(prompt=f"Câu hỏi: {cau_hoi}", system_prompt=PROMPT_HE_THONG.format(ngu_canh=ngu_canh))
        kq["llm_ok"] = True
    except LoiLLM as loi:
        kq.update(tra_loi=_tra_loi_khong_llm(cau_hoi, khoi_so, str(loi)), llm_ok=False)
        return kq

    # Cổng kiểm tra số: mọi con số trong câu trả lời phải có trong ngữ cảnh
    sai = [x["so"] for x in kiem_so.kiem_tra_van_ban(tra_loi, kiem_so.so_trong_ngu_canh(ngu_canh), [ky, ky - 1])
           if x["trang_thai"] == "UNMATCHED"]
    kq.update(da_kiem_so=not sai, canh_bao_so=sai)
    
    if sai:
        tra_loi += ("\n\nLưu ý: các số sau không có trong dữ liệu nguồn, cần kiểm tra lại với báo cáo gốc: "
                    + ", ".join(dict.fromkeys(sai)))
                    
    kq["tra_loi"] = tra_loi
    return kq
