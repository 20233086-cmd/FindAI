"""
Tách dòng chỉ tiêu và dựng bảng financial_items từ BCTC.

Hỗ trợ hai bố cục dòng:
  (A) mã số đứng TRƯỚC tên chỉ tiêu (FPT):  "131  Phải thu ...  6  10.537.019.113.380  9.057.647.206.985"
  (B) mã số đứng SAU tên chỉ tiêu (VNM):    "Phải thu khách hàng  131  4.793.132.726.166  4.808.183.557.645"
Mỗi giá trị xuất hiện ở hai nguồn (cột năm nay của báo cáo năm T, cột năm trước của báo cáo năm T+1);
khi hai nguồn lệch nhau, hàm chon_ung_vien (kiem_tra_logic.py) chọn nguồn thỏa các đẳng thức kế toán.
"""
from __future__ import annotations

import re
import pandas as pd

from core.schema import COT_FINANCIAL_ITEMS, LOAI_BAO_CAO
from core.utils import bo_dau, log
from modules.clean.chuan_hoa_so import MAU_MA_SO, chuan_hoa_so, la_token_so
from modules.clean.kiem_tra_logic import chon_ung_vien
from modules.clean.mapping import tra_cuu_mapping


def chuan_hoa_van_ban(van_ban: str | None) -> str:
    """Đưa '\\n' dạng chữ (extract bản cũ ghi sai) về xuống dòng thật."""
    return (van_ban or "").replace("\\\\n", "\n").replace("\\n", "\n")


def phan_loai_trang(van_ban: str, loai_truoc: str | None, so_dong_ma_so: int, so_trang: int = 0) -> str | None:
    """Xác định trang thuộc BCTC chính (BS, IS, CF) hay Thuyết minh (TM)."""
    van_ban_sach = chuan_hoa_van_ban(van_ban)
    cac_dong = [d.strip() for d in van_ban_sach.splitlines() if d.strip()]
    if not cac_dong:
        return None

    dau = re.sub(r"\s+", " ", bo_dau("\n".join(cac_dong[:35])).lower())
    toan_van = re.sub(r"\s+", " ", bo_dau(van_ban_sach).lower())

    # 1. Thuyết minh (mẫu B 09) kiểm tra trước để tránh nhận nhầm
    if (re.search(r"\bb\s*0?9\s*[-–—−]?\s*dn", dau)
            or any(k in dau for k in ["mau so b 09", "mau b 09", "ban thuyet minh", "dac diem hoat dong",
                                      "chinh sach ke toan"])):
        return "TM"

    # 2. Các bảng chính: chấp nhận 'B 01 - DN', 'B01-DN' và tiêu đề đã bỏ dấu
    if (re.search(r"\bb\s*0?1\s*[-–—−]\s*dn", dau)
            or any(k in dau for k in ["mau so b 01", "bang can doi ke toan", "bao cao tinh hinh tai chinh"])):
        return "BS"
    if (re.search(r"\bb\s*0?2\s*[-–—−]\s*dn", dau)
            or any(k in dau for k in ["mau so b 02", "ket qua hoat dong kinh doanh"])):
        return "IS"
    if (re.search(r"\bb\s*0?3\s*[-–—−]\s*dn", dau)
            or any(k in dau for k in ["mau so b 03", "luu chuyen tien te"])):
        return "CF"

    dau_van = toan_van[:1500]
    # Trang BS 'tiếp theo' bị OCR làm méo tiêu đề: nhận qua cụm đặc trưng của phần nguồn vốn
    if "nguon von" in dau_van and ("no phai tra" in dau_van or "von chu so huu" in dau_van
                                   or "tai san ngan han" in dau_van):
        return "BS"
    if "doanh thu ban hang" in dau_van and ("loi nhuan gop" in dau_van or "loi nhuan thuan" in dau_van):
        return "IS"
    if "luu chuyen tien thuan" in dau_van or "luu chuyen tien tu hoat dong" in dau_van:
        return "CF"

    if so_trang > 20 and loai_truoc in LOAI_BAO_CAO:
        return "TM"
    if loai_truoc == "TM":
        return "TM"
    if loai_truoc in LOAI_BAO_CAO:
        if so_dong_ma_so >= 1 and "b 09" not in dau:
            return loai_truoc
        return "TM"
    return None


def doc_don_vi(van_ban: str) -> str | None:
    """Tìm đơn vị tiền của báo cáo trong phần đầu hoặc chân trang."""
    cac_dong = chuan_hoa_van_ban(van_ban).splitlines()
    dau = re.sub(r"\s+", " ", bo_dau("\n".join(cac_dong[:25] + cac_dong[-30:])).lower())
    m = re.search(r"(?:don vi tinh|don vi|dvt)\s*[:\-]?\s*([^\n\)]{0,40})", dau)
    if not m:
        return None
    doan = m.group(1)
    if "trieu" in doan:
        return "trieu_dong"
    if "nghin" in doan or "ngan" in doan:
        return "nghin_dong"
    if re.search(r"\bty\b", doan):
        return "ty_dong"
    if "vnd" in doan or "dong" in doan:
        return "dong"
    return None


# ---- Nhận dạng token --------------------------------------------------------

_GACH = {"-", "–", "—", "−"}
# Số tiền: phải có dấu phân cách hàng nghìn (loại năm '2025'); cho phép OCR sai nhóm, sẽ bị chuan_hoa_so đánh co_loi
_MAU_TIEN = re.compile(r"^\(?[-−–]?[\dOoIl|](?=[\dOoIl|.,]*[.,])[\dOoIl|.,]{3,}\)?$")
_MAU_MA = re.compile(r"^\d{2,3}[a-b]?$")
# Số thuyết minh: '6', '9(a)', 'V.1', 'VI.10', và các dạng OCR méo như 'VL1', 'VLI', 'V.4{c)', 'V-Afa)'
_MAU_GHI_CHU = re.compile(r"^(?:\d{1,2}(?:[\(\{\[][a-zA-Z0-9][\)\}\]])?|[A-Za-z]{1,3}[.\-]?[0-9IlLtT]{1,3}"
                          r"(?:[\(\{\[][a-zA-Z0-9]{1,3}[\)\}\]])?\.?)$")
_MAU_GHI_CHU_V = re.compile(r"^[IVX]{1,3}\.\d{1,2}", re.I)
_KY_TU_DAU_RAC = "§|=_'\"`´"


def _sach_token(tok: str) -> str:
    return tok.strip(".,:;|[]'_=°º*·•~^`´\"“”")


def _sach_tien(tok: str) -> str:
    """Bỏ ký tự rác dính đầu/cuối số tiền (ví dụ '§2.625.174.861.333', '12.345.678ã')."""
    t = tok.lstrip(_KY_TU_DAU_RAC)
    return re.sub(r"[^\d)]+$", "", t) if re.search(r"\d", t) else t


def _la_tien(tok: str) -> bool:
    return tok in _GACH or bool(_MAU_TIEN.match(_sach_tien(tok)))


def _la_rac_cuoi(tok: str) -> bool:
    """Token rác cuối dòng (dấu chấm, gạch dưới, ký tự con dấu/OCR...), không chứa chữ số."""
    return tok not in _GACH and not re.search(r"\d", tok) and len(tok) <= 3


def _la_rac_dau(tok: str) -> bool:
    """Token rác đứng trước mã số (dấu '|', '-', số thứ tự lạc...)."""
    s = _sach_token(tok)
    return len(s) <= 1 or not re.search(r"[A-Za-zÀ-ỹ]{2,}", s) and len(s) <= 2


def _la_ten_rac(ten: str) -> bool:
    """Tên chỉ tiêu có phải tiêu đề/chuỗi rác hay không (chỉ loại các mẫu chắc chắn là tiêu đề)."""
    if not ten:
        return True
    ten_u = bo_dau(ten).upper()
    if "CHIA SE VUOT QUA" in ten_u:
        return True
    if any(r in ten_u for r in ["DN/HN", "MA THUYET", "VND VND", "BANG CAN DOI KE TOAN", "MAU SO B"]):
        return True
    if re.fullmatch(r"[\d\.,\s\(\)\-+%\/\]\[]+", ten):
        return True
    if _MAU_GHI_CHU_V.match(ten.strip()) and len(ten.split()) <= 1:
        return True
    return False


def _bo_cong_thuc(ten: str) -> str:
    """Bỏ phần công thức trong tên: '(100 = 110 + 120)', '{30 = 20 + ...}'."""
    ten = re.sub(r"[\(\{][^)}]*[=+][^)}]*[\)\}]", " ", ten)
    return re.sub(r"\s+", " ", ten).strip(" .,;:|-_=")


def _gop_nhom_so(dong: str) -> str:
    """Nối các nhóm nghìn bị OCR tách bằng dấu cách: '42.347  .008.961' -> '42.347.008.961'."""
    return re.sub(r"(?<=\d)\s+(?=[.,]\d{3}(?!\d))", "", dong)


def _lay_so_cuoi(tok: list[str]) -> tuple[list[str], list[str]]:
    """Bóc tối đa 2 số tiền ở cuối dòng. Trả về (phần còn lại, [số năm nay, số năm trước]).

    - Token rác nằm giữa hai số ('.', '=', '_') được bỏ qua.
    - Dấu '-' đứng giữa hai số thật là nhiễu OCR (không phải ô trống), nên bỏ.
    - Số có ký tự rác dính ở đầu (ví dụ '§2.625...', vốn là một chữ số bị đọc sai) bị đánh dấu '?' để chuan_hoa_so
      coi là lỗi và nguồn khác (cột năm trước của báo cáo năm sau) được dùng thay vì đoán chữ số.
    """
    tok = list(tok)
    so: list[str] = []
    while tok and len(so) < 2:
        if _la_rac_cuoi(tok[-1]):
            tok.pop()
        elif _la_tien(tok[-1]):
            raw = tok.pop()
            if raw in _GACH:
                so.insert(0, raw)
            else:
                gia_tri = _sach_tien(raw)
                so.insert(0, ("?" + gia_tri) if raw[:1] in _KY_TU_DAU_RAC else gia_tri)
        else:
            break
    # [số, '-', số]: dấu gạch giữa là nhiễu, lấy số thật bên trái
    if len(so) == 2 and so[0] in _GACH and tok and tok[-1] not in _GACH and _la_tien(tok[-1]):
        so[0] = _sach_tien(tok.pop())
    return tok, so


def _ma_dau_dong(tok: list[str]):
    """(chỉ số mã, mã) nếu dòng bắt đầu bằng mã số, cho phép tối đa 2 token rác đứng trước."""
    for i0 in range(min(3, len(tok))):
        c = _sach_token(tok[i0])
        if _MAU_MA.match(c):
            return (i0, c) if all(_la_rac_dau(t) for t in tok[:i0]) else None
        if not _la_rac_dau(tok[i0]):
            return None
    return None


def _bo_ghi_chu_cuoi(tok: list[str]) -> list[str]:
    tok = list(tok)
    while tok and _MAU_GHI_CHU.match(_sach_token(tok[-1])) and len(tok) > 1:
        tok.pop()
    return tok


def _co_chu(ten: str) -> bool:
    return bool(re.search(r"[A-Za-zÀ-ỹ]{2,}", ten))


def _tach_mot_dong(dong: str) -> dict | None:
    """Tách một dòng OCR thành (mã số, tên, số năm nay, số năm trước) cho cả bố cục A và B."""
    tok, so = _lay_so_cuoi(_gop_nhom_so(dong).split())
    if len(so) < 2 or not tok:
        return None

    # Bố cục A: mã số ở đầu dòng
    r = _ma_dau_dong(tok)
    if r:
        i0, ma = r
        ten = _bo_cong_thuc(" ".join(_bo_ghi_chu_cuoi(tok[i0 + 1:])))
        if _co_chu(ten):
            return {"ma_so": ma, "ten_goc": ten, "so_nay": so[0], "so_truoc": so[1]}

    # Bố cục B: mã số đứng sau tên, trước (ghi chú +) số liệu
    j, dem = len(tok) - 1, 0
    while j >= 0 and dem < 3:
        c = _sach_token(tok[j])
        if _MAU_MA.match(c):
            break
        if _MAU_GHI_CHU.match(c) or not re.search(r"[A-Za-z0-9À-ỹ]", tok[j]) or len(c) <= 1:
            j -= 1
            dem += 1
            continue
        j = -1
        break
    if j >= 0:
        ten = _bo_cong_thuc(" ".join(tok[:j]))
        ten = re.sub(r"^[^\w\(]+", "", ten).strip()
        return {"ma_so": _sach_token(tok[j]), "ten_goc": ten, "so_nay": so[0], "so_truoc": so[1]}

    # Không đọc được mã (OCR hỏng): để ánh xạ theo tên
    ten = re.sub(r"^[^\w\(]+", "", _bo_cong_thuc(" ".join(_bo_ghi_chu_cuoi(tok)))).strip()
    if len(re.findall(r"[A-Za-zÀ-ỹ]", ten)) >= 10:
        return {"ma_so": "", "ten_goc": ten, "so_nay": so[0], "so_truoc": so[1]}
    return None


def _tach_dong_tu_bang(cac_bang: list) -> list[dict]:
    """Tách các dòng báo cáo từ bảng thô (trang PDF có lớp chữ)."""
    ket_qua = []
    for bang in cac_bang or []:
        for hang in bang:
            vi_tri = next((i for i, o in enumerate(hang[:4]) if re.match(r"^\d{2,3}[a-b]?$", str(o).strip())), None)
            if vi_tri is None:
                continue
            ten = " ".join(o for o in hang[:vi_tri] if o).strip()
            if _la_ten_rac(ten):
                continue
            so = [o for o in hang[vi_tri + 1:] if o and la_token_so(str(o))]
            if not so:
                continue
            nay, truoc = (so[-2], so[-1]) if len(so) >= 2 else (so[0], None)
            ket_qua.append({"ma_so": str(hang[vi_tri]).strip(), "ten_goc": ten, "so_nay": nay, "so_truoc": truoc})
    return ket_qua


def _tach_dong_tu_van_ban(van_ban: str) -> list[dict]:
    """Tách các dòng báo cáo từ văn bản OCR.

    Dòng tiêu đề không có hai số tiền nên tự bị loại. Tên chỉ tiêu bị ngắt dòng ở bố cục A (mã + tên ở dòng
    trên, số liệu ở dòng dưới) được ghép lại.
    """
    ket_qua = []
    cac_dong = [d.strip() for d in chuan_hoa_van_ban(van_ban).splitlines() if d.strip()]
    i = 0
    while i < len(cac_dong):
        kq = _tach_mot_dong(cac_dong[i])
        if kq is not None:
            i += 1
        else:
            tok = _gop_nhom_so(cac_dong[i]).split()
            r = _ma_dau_dong(tok)
            if r and i + 1 < len(cac_dong):
                phan_con_lai, so = _lay_so_cuoi(_gop_nhom_so(cac_dong[i + 1]).split())
                if len(so) == 2 and _ma_dau_dong(phan_con_lai) is None:
                    ten = _bo_cong_thuc(" ".join(tok[r[0] + 1:] + _bo_ghi_chu_cuoi(phan_con_lai)))
                    if _co_chu(ten):
                        kq = {"ma_so": r[1], "ten_goc": ten, "so_nay": so[0], "so_truoc": so[1]}
                        i += 1
            i += 1
        if kq is None:
            continue
        if kq["ten_goc"] and _la_ten_rac(kq["ten_goc"]):
            continue
        ket_qua.append(kq)
    return ket_qua


def tach_dong_bao_cao(trang: dict) -> list[dict]:
    tu_bang = _tach_dong_tu_bang(trang.get("bang_tho") or [])
    if len(tu_bang) >= 3:
        return tu_bang
    tu_van_ban = _tach_dong_tu_van_ban(trang.get("van_ban") or "")
    return tu_van_ban if len(tu_van_ban) > len(tu_bang) else tu_bang


def phan_loai_cac_trang(cac_trang: list[dict]) -> list[tuple[dict, str | None, list[dict]]]:
    ket_qua = []
    sap_xep = sorted(cac_trang, key=lambda t: (t["tep"], t["trang"]))
    tep_hien_tai, loai_truoc = None, None
    da_thay_cf, da_het_bctc = False, False
    for trang in sap_xep:
        if trang["tep"] != tep_hien_tai:
            tep_hien_tai, loai_truoc = trang["tep"], None
            da_thay_cf, da_het_bctc = False, False
        cac_dong = tach_dong_bao_cao(trang)
        so_trang = trang.get("trang", 0)
        loai = phan_loai_trang(trang.get("van_ban", ""), loai_truoc, len(cac_dong), so_trang)
        # Thứ tự cố định BS -> IS -> CF -> thuyết minh: đã gặp thuyết minh sau CF thì mọi trang sau là thuyết minh
        # (tránh bảng vốn chủ sở hữu/thuế trong thuyết minh bị nhận nhầm là BS/IS).
        if da_het_bctc or so_trang > 30:
            loai = "TM"
        if loai == "CF":
            da_thay_cf = True
        elif loai == "TM" and da_thay_cf:
            da_het_bctc = True
        ket_qua.append((trang, loai, cac_dong if loai in LOAI_BAO_CAO else []))
        if loai is not None:
            loai_truoc = loai
    return ket_qua


def tao_financial_items(cac_trang: list[dict], mapping: dict) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    hang: list[dict] = []
    don_vi_theo_tep: dict[str, str] = {}
    chua_anh_xa: list[dict] = []

    for trang, loai, cac_dong in phan_loai_cac_trang(cac_trang):
        if loai not in LOAI_BAO_CAO:
            continue
        tep = trang["tep"]
        don_vi_moi = doc_don_vi(trang.get("van_ban", ""))
        if don_vi_moi:
            don_vi_theo_tep[tep] = don_vi_moi
        don_vi = don_vi_theo_tep.get(tep, "dong")
        ky = str(trang["ky"])
        ky_truoc = str(int(ky) - 1) if ky.isdigit() else ""
        tin_cay_ocr = trang.get("do_tin_cay_ocr")
        nam_tep = re.search(r"20\d{2}", tep)

        dem_ma: dict[tuple, int] = {}
        for d in cac_dong:
            anh_xa = tra_cuu_mapping(mapping, loai, d["ma_so"], d["ten_goc"])
            if anh_xa["cach_khop"] == "khong_khop":
                chua_anh_xa.append({"tep": tep, "trang": trang["trang"], "bao_cao": loai, "ma_so": d["ma_so"],
                                    "ten_goc": d["ten_goc"]})
                continue
            ma_so_chuan = str(anh_xa.get("ma_so") or d["ma_so"]).strip()
            if ma_so_chuan.isdigit() and len(ma_so_chuan) == 1:
                ma_so_chuan = ma_so_chuan.zfill(2)
            # Một số báo cáo (VNM, lưu chuyển tiền tệ) dùng trùng mã số cho nhiều dòng (02, 05, 36...):
            # đánh số thứ tự theo vị trí trong trang để ba nguồn trích vẫn khớp nhau
            thu_tu = dem_ma.get((loai, ma_so_chuan), 0) + 1
            dem_ma[(loai, ma_so_chuan)] = thu_tu
            ten_chi_tieu = anh_xa["ten_chuan"] if thu_tu == 1 else f"{anh_xa['ten_chuan']} #{thu_tu}"

            for ky_dung, so_goc in ((ky, d["so_nay"]), (ky_truoc, d["so_truoc"])):
                if so_goc is None or not ky_dung:
                    continue
                kq = chuan_hoa_so(so_goc)
                ly_do = [x for x in (kq.ly_do, anh_xa["ghi_chu"]) if x]
                gia_tri = kq.gia_tri
                # BCTC tính bằng đồng nên không có phần thập phân; chuỗi bị 'gộp' hoặc ra số lẻ là OCR hỏng:
                # coi là lỗi (thiếu) thay vì bịa ra một con số sai.
                if isinstance(gia_tri, float) and not float(gia_tri).is_integer():
                    ly_do.append("số thập phân bất thường trong BCTC tính bằng đồng, coi là lỗi OCR")
                    gia_tri = None
                elif "gộp chuỗi số" in kq.ly_do:
                    ly_do.append("chuỗi số bị OCR dính dấu, không tin cậy nên không dùng")
                    gia_tri = None
                tin_cay = min(kq.do_tin_cay if gia_tri is not None else 0.0, anh_xa["do_tin_cay"])
                if tin_cay_ocr is not None:
                    tin_cay = min(tin_cay, float(tin_cay_ocr))
                hang.append({
                    "ma_dn": trang["ma_dn"], "ky": ky_dung, "pham_vi": trang["pham_vi"], "bao_cao": loai,
                    "ma_so": ma_so_chuan, "ten_chi_tieu": ten_chi_tieu, "gia_tri_goc": so_goc,
                    "gia_tri_chuan": gia_tri, "don_vi": don_vi, "tep": tep, "trang": trang["trang"],
                    "do_tin_cay": round(tin_cay, 3), "co_loi": gia_tri is None,
                    "ly_do_sua": "; ".join(ly_do),
                    "uu_tien": 0 if nam_tep and nam_tep.group(0) == ky_dung else 1,
                })

    tat_ca = pd.DataFrame(hang, columns=COT_FINANCIAL_ITEMS + ["uu_tien"])
    items = chon_ung_vien(tat_ca)[COT_FINANCIAL_ITEMS].reset_index(drop=True)
    nhat_ky = items[items["ly_do_sua"] != ""][
        ["tep", "trang", "bao_cao", "ma_so", "gia_tri_goc", "gia_tri_chuan", "do_tin_cay", "ly_do_sua"]
    ].copy()
    return items, nhat_ky, pd.DataFrame(chua_anh_xa, columns=["tep", "trang", "bao_cao", "ma_so", "ten_goc"])
