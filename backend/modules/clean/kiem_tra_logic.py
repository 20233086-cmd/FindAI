"""
Chọn giá trị đúng giữa các nguồn trích và cảnh báo vi phạm cân đối BCTC.

Nguyên tắc: KHÔNG bịa số liệu. Mỗi giá trị chỉ lấy từ những gì OCR đã đọc được. Khi cùng một chỉ tiêu có nhiều
nguồn (cột năm nay của báo cáo năm T và cột năm trước của báo cáo năm T+1) mà giá trị lệch nhau, ta chọn nguồn
thỏa nhiều đẳng thức kế toán hơn. Việc suy luận số bị thiếu từ đẳng thức là tùy chọn (suy_luan=True) và luôn
được gắn nhãn để báo cáo độ chính xác không bị 'tự khớp'.
"""
from __future__ import annotations

import pandas as pd

# Mỗi quy tắc: danh sách (mã, hệ số[, tùy chọn]) với tổng hệ số x giá trị = 0.
# Thành phần tùy chọn thiếu thì coi như 0; thành phần bắt buộc thiếu thì bỏ qua cả quy tắc.
QUY_TAC: dict[str, list[list[tuple]]] = {
    "BS": [
        [("270", 1), ("100", -1), ("200", -1)],
        [("440", 1), ("300", -1), ("400", -1)],
        [("270", 1), ("440", -1)],
        [("100", 1), ("110", -1), ("120", -1), ("130", -1), ("140", -1), ("150", -1, True)],
        [("200", 1), ("210", -1), ("220", -1), ("230", -1, True), ("240", -1, True), ("250", -1), ("260", -1)],
        [("300", 1), ("310", -1), ("330", -1, True)],
        [("110", 1), ("111", -1), ("112", -1)],
        [("140", 1), ("141", -1), ("149", -1, True)],
        [("221", 1), ("222", -1), ("223", -1)],
        [("227", 1), ("228", -1), ("229", -1)],
        [("150", 1), ("151", -1), ("152", -1), ("153", -1, True), ("154", -1, True), ("155", -1, True)],
        [("120", 1), ("123", -1), ("121", -1, True), ("122", -1, True), ("124", -1, True)],
        [("130", 1), ("131", -1)] + [(m, -1, True) for m in ("132", "133", "134", "135", "136", "137", "139")],
        [("250", 1), ("252", -1), ("253", -1), ("254", -1, True), ("255", -1, True), ("251", -1, True)],
        [("240", 1), ("241", -1, True), ("242", -1)],
        [("310", 1), ("311", -1)] + [(str(m), -1, True) for m in range(312, 325)],
        [("330", 1), ("337", -1, True)] + [(str(m), -1, True) for m in (331, 332, 333, 334, 335, 336, 338, 339, 340, 341, 342, 343)],
        [("421", 1), ("421a", -1), ("421b", -1)],
        [("230", 1), ("231", -1), ("232", -1)],
        [("210", 1)] + [(m, -1, True) for m in ("211", "212", "213", "214", "215", "216", "219")],
        [("410", 1), ("411", -1), ("421", -1)] + [(str(m), -1, True) for m in (412, 413, 414, 415, 416, 417, 418, 419, 420, 429)],
        [("400", 1), ("410", -1), ("430", -1, True)],
    ],
    "IS": [
        [("10", 1), ("01", -1), ("02", 1, True)],
        [("20", 1), ("10", -1), ("11", 1)],
        [("30", 1), ("20", -1), ("21", -1), ("22", 1), ("24", -1, True), ("25", 1), ("26", 1)],
        [("40", 1), ("31", -1), ("32", 1)],
        [("50", 1), ("30", -1), ("40", -1)],
        [("60", 1), ("50", -1), ("51", 1), ("52", 1, True)],
        [("60", 1), ("61", -1), ("62", -1, True)],
    ],
    "CF": [
        [("50", 1), ("20", -1), ("30", -1), ("40", -1)],
        [("70", 1), ("60", -1), ("50", -1), ("61", -1, True), ("62", -1, True)],
        [("20", 1), ("08", -1)] + [(m, -1, True) for m in ("09", "10", "11", "12", "13", "14", "15", "16", "17")],
        [("30", 1)] + [(m, -1, True) for m in ("21", "22", "23", "24", "25", "26", "27")],
    ],
}
DUNG_SAI = 5.0  # đồng; số liệu BCTC là số nguyên nên chỉ cho lệch làm tròn rất nhỏ


def _du_lieu_quy_tac(qt: list[tuple], gia_tri: dict[str, float]):
    """Trả về tổng sai lệch của quy tắc, hoặc None nếu thiếu thành phần bắt buộc."""
    tong = 0.0
    for t in qt:
        ma, he_so = t[0], t[1]
        tuy_chon = len(t) > 2 and t[2]
        if ma not in gia_tri:
            if tuy_chon:
                continue
            return None
        tong += he_so * gia_tri[ma]
    return tong


def _diem(ma: str, v: float, gia_tri: dict[str, float], bao_cao: str) -> int:
    """Điểm của một ứng viên: (số quy tắc thỏa) - (số quy tắc vi phạm) trong các quy tắc có chứa mã đó."""
    tam = dict(gia_tri)
    tam[ma] = v
    diem = 0
    for qt in QUY_TAC.get(bao_cao, []):
        if ma not in {t[0] for t in qt}:
            continue
        d = _du_lieu_quy_tac(qt, tam)
        if d is None:
            continue
        diem += 1 if abs(d) <= DUNG_SAI else -1
    return diem


def chon_ung_vien(tat_ca: pd.DataFrame) -> pd.DataFrame:
    """Gộp các dòng trùng khóa (ma_dn, ky, pham_vi, bao_cao, ma_so) về một dòng.

    Đầu vào có thêm cột 'uu_tien' (0 = nguồn là báo cáo cùng năm, 1 = cột năm trước của báo cáo năm sau).
    Giá trị hợp lệ giống nhau từ nhiều nguồn -> giữ nguyên. Lệch nhau -> chọn theo điểm cân đối, hòa thì theo uu_tien.
    """
    if tat_ca.empty:
        return tat_ca.drop(columns=["uu_tien"], errors="ignore")
    ket_qua = []
    for (ma_dn, ky, pham_vi, bao_cao), nhom in tat_ca.groupby(["ma_dn", "ky", "pham_vi", "bao_cao"], sort=False):
        # Khóa gồm mã số và số thứ tự khi báo cáo dùng trùng mã ('02', '02#2'...)
        khoa_dong = nhom["ma_so"] + nhom["ten_chi_tieu"].str.extract(r"( #\d+)$")[0].fillna("").str.replace(" #", "#")
        theo_ma = {m: g for m, g in nhom.groupby(khoa_dong, sort=False)}
        tam: dict[str, float] = {}
        xung_dot: dict[str, list[float]] = {}
        for m, g in theo_ma.items():
            hop = g[(~g["co_loi"]) & g["gia_tri_chuan"].notna()]
            if hop.empty:
                continue
            tam[m] = float(hop.sort_values(["uu_tien", "do_tin_cay"], ascending=[True, False]).iloc[0]["gia_tri_chuan"])
            gt = sorted({float(v) for v in hop["gia_tri_chuan"]})
            if len(gt) > 1:
                xung_dot[m] = gt
        ghi_chu: dict[str, str] = {}
        for _ in range(2):  # hai lượt để các xung đột phụ thuộc nhau ổn định
            for m, cac in xung_dot.items():
                diem = {v: _diem(m, v, tam, bao_cao) for v in cac}
                cao = max(diem.values())
                tot = [v for v, d in diem.items() if d == cao]
                if len(tot) == 1 and cao > min(diem.values()):
                    tam[m] = tot[0]
                    ghi_chu[m] = f"các nguồn lệch nhau {cac}; chọn giá trị thỏa cân đối kế toán"
                else:
                    ghi_chu[m] = f"các nguồn lệch nhau {cac}; không phân định được bằng cân đối, giữ nguồn ưu tiên"
        for m, g in theo_ma.items():
            if m in tam:
                g_chon = g[(~g["co_loi"]) & (g["gia_tri_chuan"].astype(float) == tam[m])]
                dong = g_chon.sort_values(["uu_tien", "do_tin_cay"], ascending=[True, False]).iloc[0].copy()
                if m in ghi_chu:
                    dong["ly_do_sua"] = "; ".join(x for x in (str(dong["ly_do_sua"] or ""), ghi_chu[m]) if x and x != "nan")
                    dong["do_tin_cay"] = min(float(dong["do_tin_cay"]), 0.8 if "chọn giá trị" in ghi_chu[m] else 0.6)
            else:
                dong = g.sort_values(["uu_tien", "do_tin_cay"], ascending=[True, False]).iloc[0].copy()
            ket_qua.append(dong)
    return pd.DataFrame(ket_qua).drop(columns=["uu_tien"]).reset_index(drop=True)


def kiem_tra_can_doi_bctc(df_items: pd.DataFrame, suy_luan: bool = False) -> tuple[list[dict], pd.DataFrame]:
    """Cảnh báo các quy tắc cân đối bị vi phạm. Không sửa số liệu (trừ khi suy_luan=True).

    suy_luan=True: nếu một quy tắc chỉ thiếu đúng một thành phần bắt buộc thì tính nó từ các thành phần còn lại và
    thêm dòng mới, gắn nhãn 'suy luận' với độ tin cậy 0.5. Mặc định tắt vì giá trị suy luận luôn thỏa quy tắc
    dùng để suy ra nó, làm kết quả đối chiếu cân đối thiếu ý nghĩa.
    """
    canh_bao: list[dict] = []
    df = df_items.copy()
    df["ma_so"] = df["ma_so"].astype(str).str.strip()
    dong_moi: list[dict] = []
    hop_le = df[(~df["co_loi"]) & df["gia_tri_chuan"].notna()]

    for (ma_dn, ky, pham_vi, bao_cao), nhom in hop_le.groupby(["ma_dn", "ky", "pham_vi", "bao_cao"]):
        gia_tri = {m: float(v) for m, v in zip(nhom["ma_so"], nhom["gia_tri_chuan"])}
        mau = nhom.iloc[0].to_dict()
        for qt in QUY_TAC.get(bao_cao, []):
            d = _du_lieu_quy_tac(qt, gia_tri)
            if d is not None:
                if abs(d) > DUNG_SAI:
                    canh_bao.append({"ma_dn": ma_dn, "ky": ky, "pham_vi": pham_vi, "bao_cao": bao_cao,
                                     "loi": "Vi phạm " + " ".join(f"{'+' if t[1] > 0 else '-'}{t[0]}" for t in qt)
                                            + f" (lệch {d:,.0f})"})
                continue
            if not suy_luan:
                continue
            thieu = [t for t in qt if t[0] not in gia_tri and not (len(t) > 2 and t[2])]
            if len(thieu) != 1:
                continue
            t_thieu = thieu[0]
            rest = sum(t[1] * gia_tri[t[0]] for t in qt if t[0] in gia_tri)
            v = -rest / t_thieu[1]
            gia_tri[t_thieu[0]] = v
            moi = dict(mau)
            moi.update({"ma_so": t_thieu[0], "ten_chi_tieu": "", "gia_tri_goc": "", "gia_tri_chuan": v,
                        "do_tin_cay": 0.5, "co_loi": False,
                        "ly_do_sua": "suy luận từ đẳng thức kế toán (không đọc được từ báo cáo)"})
            dong_moi.append(moi)
    if dong_moi:
        df = pd.concat([df, pd.DataFrame(dong_moi)], ignore_index=True)
    return canh_bao, df
