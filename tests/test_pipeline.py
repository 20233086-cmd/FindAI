"""
Bộ kiểm thử cho pipeline xử lý dữ liệu (backend/core, backend/modules)

Chạy từ thư mục gốc dự án:  pytest -v

Toàn bộ dữ liệu dùng để thử là GIẢ LẬP (công ty "TEST", số liệu tự đặt, cân đối sẵn), được sinh thành PDF thật
bằng reportlab. Mục đích là kiểm tra code chạy đúng logic, KHÔNG phản ánh chất lượng trên BCTC thật.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

import types

import cli
from core import config, schema, utils
from modules.clean import bao_cao, chuan_hoa_so, chunker, mapping
from modules.clean import runner as clean_runner
from modules.extract import extractor
from modules.validate import can_doi, chi_so, do_chinh_xac, tra_cuu
from modules.validate import runner as validate_runner

# Gom mọi hàm/hằng của các module vào một không gian tên "fp" để các ca thử gọi ngắn gọn
fp = types.SimpleNamespace()
for _m in (config, schema, utils, extractor, chuan_hoa_so, mapping, bao_cao, chunker, clean_runner, tra_cuu, can_doi,
           chi_so, do_chinh_xac, validate_runner):
    vars(fp).update({k: v for k, v in vars(_m).items() if not k.startswith("__")})
fp.main = cli.main

reportlab = pytest.importorskip("reportlab")
from reportlab.lib import colors  # noqa: E402
from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.lib.styles import ParagraphStyle  # noqa: E402
from reportlab.pdfbase import pdfmetrics  # noqa: E402
from reportlab.pdfbase.ttfonts import TTFont  # noqa: E402
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle  # noqa: E402

TR = 1_000_000  # số liệu mẫu tính theo triệu rồi nhân lên thành đồng

# ---------------------------------------------------------------------------
# Dữ liệu giả lập: 3 năm, các khoản "lá" tự đặt; tổng được tính ra để luôn cân đối
# ---------------------------------------------------------------------------
LA = {
    2022: {"BS": dict(m111=200, m112=200, m120=150, m131=400, m132=80, m136=200, m137=-40, m141=500, m149=-10,
                      m151=50, m152=30, m210=0, m221=600, m227=250, m230=0, m240=80, m250=250, m261=90,
                      m311=350, m320=600, m338=350, m411=1000),
           "IS": dict(m01=800, m02=10, m11=480, m21=25, m22=40, m23=30, m24=3, m25=60, m26=80, m31=15, m32=8,
                      m51=25, m52=2, m62=8),
           "CF": dict(m02=50, m03=8, m06=30, m30=-80, m40=-10, m61=0, tien_dau=350)},
    2023: {"BS": dict(m111=270, m112=200, m120=180, m131=450, m132=90, m136=220, m137=-45, m141=560, m149=-15,
                      m151=55, m152=35, m210=0, m221=650, m227=280, m230=0, m240=90, m250=280, m261=95,
                      m311=380, m320=650, m338=380, m411=1000),
           "IS": dict(m01=900, m02=15, m11=540, m21=28, m22=45, m23=35, m24=4, m25=70, m26=90, m31=18, m32=9,
                      m51=28, m52=3, m62=9),
           "CF": dict(m02=55, m03=9, m06=35, m30=-90, m40=-15, m61=0, tien_dau=None)},
    2024: {"BS": dict(m111=300, m112=200, m120=200, m131=500, m132=100, m136=250, m137=-50, m141=620, m149=-20,
                      m151=60, m152=40, m210=0, m221=700, m227=300, m230=0, m240=100, m250=300, m261=100,
                      m311=400, m320=700, m338=400, m411=1000),
           "IS": dict(m01=1000, m02=20, m11=600, m21=30, m22=50, m23=40, m24=5, m25=80, m26=100, m31=20, m32=10,
                      m51=30, m52=5, m62=10),
           "CF": dict(m02=60, m03=10, m06=40, m30=-100, m40=-20, m61=0, tien_dau=None)},
}


def tinh_bctc(nam: int) -> dict[str, dict[str, int]]:
    """Tính đầy đủ BS/IS/CF của một năm (đơn vị đồng) từ các khoản lá; tổng luôn cân đối."""
    b = {k: v * TR for k, v in LA[nam]["BS"].items()}
    bs = {"111": b["m111"], "112": b["m112"]}
    bs["110"] = bs["111"] + bs["112"]
    bs["120"] = b["m120"]
    for ma in ("131", "132", "136", "137"):
        bs[ma] = b["m" + ma]
    bs["130"] = bs["131"] + bs["132"] + bs["136"] + bs["137"]
    bs["141"], bs["149"] = b["m141"], b["m149"]
    bs["140"] = bs["141"] + bs["149"]
    bs["151"], bs["152"] = b["m151"], b["m152"]
    bs["150"] = bs["151"] + bs["152"]
    bs["100"] = bs["110"] + bs["120"] + bs["130"] + bs["140"] + bs["150"]
    bs["210"], bs["221"], bs["227"] = b["m210"], b["m221"], b["m227"]
    bs["220"] = bs["221"] + bs["227"]
    bs["230"], bs["240"], bs["250"], bs["261"] = b["m230"], b["m240"], b["m250"], b["m261"]
    bs["260"] = bs["261"]
    bs["200"] = bs["210"] + bs["220"] + bs["230"] + bs["240"] + bs["250"] + bs["260"]
    bs["270"] = bs["100"] + bs["200"]
    bs["311"], bs["320"], bs["338"], bs["411"] = b["m311"], b["m320"], b["m338"], b["m411"]
    bs["310"] = bs["311"] + bs["320"]
    bs["330"] = bs["338"]
    bs["300"] = bs["310"] + bs["330"]
    bs["421"] = bs["270"] - bs["300"] - bs["411"]          # khoản "cân" để tài sản = nguồn vốn
    bs["410"] = bs["411"] + bs["421"]
    bs["400"] = bs["410"]
    bs["440"] = bs["300"] + bs["400"]

    i = {k: v * TR for k, v in LA[nam]["IS"].items()}
    is_ = {"01": i["m01"], "02": i["m02"]}
    is_["10"] = is_["01"] - is_["02"]
    is_["11"] = i["m11"]
    is_["20"] = is_["10"] - is_["11"]
    is_["21"], is_["22"], is_["23"], is_["24"] = i["m21"], i["m22"], i["m23"], i["m24"]
    is_["25"], is_["26"] = i["m25"], i["m26"]
    is_["30"] = is_["20"] + is_["21"] - is_["22"] + is_["24"] - is_["25"] - is_["26"]
    is_["31"], is_["32"] = i["m31"], i["m32"]
    is_["40"] = is_["31"] - is_["32"]
    is_["50"] = is_["30"] + is_["40"]
    is_["51"], is_["52"] = i["m51"], i["m52"]
    is_["60"] = is_["50"] - is_["51"] - is_["52"]
    is_["62"] = i["m62"]
    is_["61"] = is_["60"] - is_["62"]

    c = {k: (v * TR if v is not None else None) for k, v in LA[nam]["CF"].items()}
    tien_dau = c["tien_dau"] if c["tien_dau"] is not None else tinh_bctc(nam - 1)["BS"]["110"]
    cf = {"01": is_["50"], "02": c["m02"], "03": c["m03"], "06": c["m06"]}
    cf["08"] = cf["01"] + cf["02"] + cf["03"] + cf["06"]
    cf["60"], cf["61"], cf["70"] = tien_dau, c["m61"], bs["110"]
    cf["50"] = cf["70"] - cf["60"] - cf["61"]
    cf["30"], cf["40"] = c["m30"], c["m40"]
    cf["20"] = cf["50"] - cf["30"] - cf["40"]
    return {"BS": bs, "IS": is_, "CF": cf}


def dinh_dang(n: int) -> str:
    """Định dạng số theo kiểu BCTC Việt Nam: 1.234.567; âm trong ngoặc; 0 thành dấu gạch."""
    if n == 0:
        return "-"
    s = f"{abs(n):,}".replace(",", ".")
    return f"({s})" if n < 0 else s


TEN = {f"{m['bao_cao']}:{m['ma_so']}": m["ten_chuan"] for m in fp.tao_mapping_mac_dinh()["chi_tieu"].values()}
THU_TU_BS_TS = ["100", "110", "111", "112", "120", "130", "131", "132", "136", "137", "140", "141", "149", "150",
                "151", "152", "200", "210", "220", "221", "227", "230", "240", "250", "260", "261", "270"]
THU_TU_BS_NV = ["300", "310", "311", "320", "330", "338", "400", "410", "411", "421", "440"]
THU_TU_IS = ["01", "02", "10", "11", "20", "21", "22", "23", "24", "25", "26", "30", "31", "32", "40", "50", "51",
             "52", "60", "61", "62"]
THU_TU_CF = ["01", "02", "03", "06", "08", "20", "30", "40", "50", "60", "61", "70"]


def _font() -> None:
    """Đăng ký phông DejaVu để PDF có tiếng Việt."""
    if "DV" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("DV", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"))
        pdfmetrics.registerFont(TTFont("DVB", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"))


def _bang(loai: str, thu_tu: list[str], nay: dict, truoc: dict, tieu_de_cot: tuple[str, str]) -> Table:
    """Dựng bảng báo cáo có kẻ ô: Chỉ tiêu | Mã số | Thuyết minh | Số kỳ này | Số kỳ trước."""
    du_lieu = [["CHỈ TIÊU", "Mã số", "Thuyết minh", tieu_de_cot[0], tieu_de_cot[1]]]
    for ma in thu_tu:
        du_lieu.append([TEN[f"{loai}:{ma}"], ma, "", dinh_dang(nay[ma]), dinh_dang(truoc[ma])])
    t = Table(du_lieu, colWidths=[230, 35, 50, 90, 90], rowHeights=13)
    t.setStyle(TableStyle([("FONT", (0, 0), (-1, -1), "DV", 6.5), ("FONT", (0, 0), (-1, 0), "DVB", 6.5),
                           ("GRID", (0, 0), (-1, -1), 0.4, colors.black),
                           ("ALIGN", (3, 0), (4, -1), "RIGHT")]))
    return t


def tao_pdf_bctc(duong_dan: Path, nam: int, ten_cty: str = "CÔNG TY CỔ PHẦN TEST") -> int:
    """Sinh PDF giả lập: BS (2 trang, trang 2 không có tiêu đề), IS, CF và 4 trang thuyết minh. Trả về số trang."""
    _font()
    nay, truoc = tinh_bctc(nam), tinh_bctc(nam - 1)
    cot = (f"Số cuối năm {nam}", f"Số đầu năm {nam - 1}")
    cot_kd = (f"Năm {nam}", f"Năm {nam - 1}")
    td = ParagraphStyle("td", fontName="DVB", fontSize=9, leading=12)
    tx = ParagraphStyle("tx", fontName="DV", fontSize=8, leading=11)
    th = ParagraphStyle("th", fontName="DVB", fontSize=8.5, leading=12, spaceBefore=6)

    def dau_trang(canvas, _doc):
        """Vẽ tên công ty ở đầu mỗi trang và số trang ở cuối trang (để thử chức năng loại dòng lặp)."""
        canvas.setFont("DV", 7)
        canvas.drawString(40, 815, ten_cty)
        canvas.drawString(290, 25, str(canvas.getPageNumber()))

    def doan(chu_de: str) -> str:
        """Đoạn văn mẫu đủ dài (> 40 ký tự) cho thuyết minh."""
        return (f"{chu_de}: nội dung mô tả giả lập dùng để kiểm thử việc cắt đoạn thuyết minh theo tiêu đề, "
                f"không phải số liệu thật của bất kỳ doanh nghiệp nào trong năm {nam}.")

    cau_truc = [
        Paragraph("BẢNG CÂN ĐỐI KẾ TOÁN HỢP NHẤT", td), Paragraph(f"Tại ngày 31 tháng 12 năm {nam}", tx),
        Paragraph("Đơn vị tính: VND", tx), Spacer(1, 6),
        _bang("BS", THU_TU_BS_TS, nay["BS"], truoc["BS"], cot), PageBreak(),
        _bang("BS", THU_TU_BS_NV, nay["BS"], truoc["BS"], cot), PageBreak(),
        Paragraph("BÁO CÁO KẾT QUẢ HOẠT ĐỘNG KINH DOANH HỢP NHẤT", td), Paragraph(f"Năm {nam}", tx),
        Paragraph("Đơn vị tính: VND", tx), Spacer(1, 6),
        _bang("IS", THU_TU_IS, nay["IS"], truoc["IS"], cot_kd), PageBreak(),
        Paragraph("BÁO CÁO LƯU CHUYỂN TIỀN TỆ HỢP NHẤT", td), Paragraph("(Theo phương pháp gián tiếp)", tx),
        Paragraph("Đơn vị tính: VND", tx), Spacer(1, 6),
        _bang("CF", THU_TU_CF, nay["CF"], truoc["CF"], cot_kd), PageBreak(),
        Paragraph("THUYẾT MINH BÁO CÁO TÀI CHÍNH HỢP NHẤT", td),
        Paragraph("1. THÔNG TIN KHÁI QUÁT", th), Paragraph(doan("Hình thức sở hữu vốn"), tx),
        Paragraph("2. CƠ SỞ LẬP BÁO CÁO TÀI CHÍNH", th), Paragraph(doan("Chuẩn mực kế toán áp dụng"), tx),
        PageBreak(),
        Paragraph("3. CÁC CHÍNH SÁCH KẾ TOÁN QUAN TRỌNG", th), Paragraph(doan("Nguyên tắc ghi nhận doanh thu"), tx),
        Paragraph("3.1 Ước tính kế toán", th), Paragraph(doan("Các ước tính và giả định"), tx), PageBreak(),
        Paragraph("4. TIỀN VÀ CÁC KHOẢN TƯƠNG ĐƯƠNG TIỀN", th), Paragraph(doan("Tiền gửi ngân hàng"), tx),
        PageBreak(),
        Paragraph("5. VAY VÀ NỢ THUÊ TÀI CHÍNH", th), Paragraph(doan("Vay ngắn hạn và dài hạn"), tx),
    ]
    SimpleDocTemplate(str(duong_dan), pagesize=A4, topMargin=40, bottomMargin=40).build(
        cau_truc, onFirstPage=dau_trang, onLaterPages=dau_trang)
    from pypdf import PdfReader
    return len(PdfReader(str(duong_dan)).pages)


def tao_pdf_trang_scan(duong_dan: Path) -> None:
    """Sinh PDF 1 trang chỉ có hình chữ nhật (không có lớp chữ) để mô phỏng trang scan cần OCR."""
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(duong_dan), pagesize=A4)
    c.rect(50, 50, 400, 600, fill=1)
    c.save()


# ---------------------------------------------------------------------------
# Fixture dùng chung: chạy toàn bộ pipeline một lần trên PDF giả lập
# ---------------------------------------------------------------------------
@pytest.fixture(scope="session")
def pipeline(tmp_path_factory):
    """Tạo 2 PDF giả lập (2023, 2024), chạy extract rồi clean; trả về các đường dẫn và kết quả."""
    goc = tmp_path_factory.mktemp("finai")
    raw = goc / "raw" / "TEST"
    raw.mkdir(parents=True)
    so_trang = {}
    for nam in (2023, 2024):
        so_trang[nam] = tao_pdf_bctc(raw / f"TEST_{nam}_hop_nhat_bctc.pdf", nam)
    interim, processed = goc / "interim", goc / "processed"
    thong_ke_extract = fp.trich_xuat_thu_muc(goc / "raw", interim, None, ham_ocr=lambda anh: ("", None))
    fp.ghi_mapping(goc / "vas_mapping.json", fp.tao_mapping_mac_dinh())
    thong_ke_clean = fp.chay_clean(interim / "pages.jsonl", goc / "vas_mapping.json", processed)
    return {"goc": goc, "interim": interim, "processed": processed, "so_trang": so_trang,
            "extract": thong_ke_extract, "clean": thong_ke_clean, "mapping": goc / "vas_mapping.json"}


# ---------------------------------------------------------------------------
# Kiểm thử hàm thuần túy
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("chuoi, mong_doi, toi_da_tin_cay", [
    ("1.234.567", 1234567, 1.0), ("(1.234)", -1234, 1.0), ("-1.234", -1234, 1.0), ("-", 0, 1.0),
    ("1.234,56", 1234.56, 1.0), ("0,5", 0.5, 1.0), ("12O.345", 120345, 0.7), ("l.0OO", 1000, 0.7),
    ("45,678", 45678, 0.6), ("1,234.56", 1234.56, 0.8), ("  98.765  ", 98765, 1.0),
])
def test_chuan_hoa_so_doc_duoc(chuoi, mong_doi, toi_da_tin_cay):
    """Các dạng số hợp lệ/lỗi OCR phổ biến phải đọc đúng giá trị và hạ độ tin cậy khi phải đoán."""
    kq = fp.chuan_hoa_so(chuoi)
    assert kq.gia_tri == pytest.approx(mong_doi)
    assert kq.do_tin_cay <= toi_da_tin_cay + 1e-9
    if toi_da_tin_cay < 1.0:
        assert kq.ly_do, "phải ghi lý do khi có sửa/đoán"


@pytest.mark.parametrize("chuoi", ["abc", "", "12.3456", "1.23.45", "1.2.3.4a", "l.OOO", "OO"])
def test_chuan_hoa_so_khong_doc_duoc(chuoi):
    """Chuỗi không phải số, đặt dấu sai vị trí hoặc chỉ toàn chữ giống số (không có chữ số thật) phải trả về None (sẽ bị gắn co_loi)."""
    assert fp.chuan_hoa_so(chuoi).gia_tri is None


def test_doc_ten_tep():
    """Tên tệp đúng quy ước được tách thành mã doanh nghiệp, năm, phạm vi; sai quy ước thì báo lỗi."""
    assert fp.doc_ten_tep("fpt_2024_hop_nhat_bctc.pdf") == {"ma_dn": "FPT", "ky": "2024", "pham_vi": "hop_nhat",
                                                             "loai": "bctc"}
    assert fp.doc_ten_tep("FPT_2023_rieng_le.pdf")["pham_vi"] == "rieng_le"
    with pytest.raises(ValueError):
        fp.doc_ten_tep("fpt_2024_bao_cao.pdf")


def test_doc_don_vi():
    """Nhận dạng đơn vị tiền từ dòng 'Đơn vị tính'."""
    assert fp.doc_don_vi("BẢNG CÂN ĐỐI\nĐơn vị tính: VND") == "dong"
    assert fp.doc_don_vi("Đơn vị: triệu đồng") == "trieu_dong"
    assert fp.doc_don_vi("(Đơn vị tính: nghìn đồng)") == "nghin_dong"
    assert fp.doc_don_vi("không có đơn vị nào ở đây") is None


def test_tra_cuu_mapping_theo_ma_va_theo_ten():
    """Khớp theo mã số trước; mã lạ thì khớp theo tên; không khớp thì để nguyên và báo chưa ánh xạ."""
    mp = fp.tao_mapping_mac_dinh()
    assert fp.tra_cuu_mapping(mp, "BS", "270", "TỔNG CỘNG TÀI SẢN")["cach_khop"] == "ma_so"
    kq = fp.tra_cuu_mapping(mp, "BS", "999", "Tổng cộng tài sản")
    assert kq["cach_khop"] == "ten" and kq["ten_noi_bo"] == "tong_tai_san"
    assert fp.tra_cuu_mapping(mp, "BS", "888", "Khoản mục kỳ lạ không có")["cach_khop"] == "khong_khop"


def test_mapping_ghi_doc_vong_tron(tmp_path):
    """Ghi vas_mapping.json rồi đọc lại phải giống bản gốc; khóa có cả loại báo cáo để IS/CF không trùng mã."""
    duong = tmp_path / "cfg" / "vas_mapping.json"
    fp.ghi_mapping(duong, fp.tao_mapping_mac_dinh())
    mp = fp.nap_mapping(duong)
    assert mp == fp.tao_mapping_mac_dinh()
    assert "IS:01" in mp["chi_tieu"] and "CF:01" in mp["chi_tieu"]


def test_phan_loai_trang_tiep_tuc():
    """Trang không có tiêu đề được coi là tiếp nối trang trước khi có từ 3 dòng mã số trở lên."""
    assert fp.phan_loai_trang("BẢNG CÂN ĐỐI KẾ TOÁN\n...", None, 0) == "BS"
    assert fp.phan_loai_trang("NGUỒN VỐN", "BS", 5) == "BS"
    assert fp.phan_loai_trang("NGUỒN VỐN", "BS", 1) is None
    assert fp.phan_loai_trang("THUYẾT MINH BÁO CÁO TÀI CHÍNH", "CF", 0) == "TM"


# ---------------------------------------------------------------------------
# Kiểm thử bước extract (PDF thật)
# ---------------------------------------------------------------------------
def test_extract_so_dong_bang_so_trang_pdf(pipeline):
    """Số dòng pages.jsonl phải đúng bằng tổng số trang PDF; mọi dòng có tệp và số trang; trang chữ là 'text'."""
    cac_trang = fp.doc_jsonl(pipeline["interim"] / "pages.jsonl")
    assert len(cac_trang) == sum(pipeline["so_trang"].values())
    assert all(t["tep"] and t["trang"] >= 1 for t in cac_trang)
    assert {t["nguon_trich"] for t in cac_trang} == {"text"}
    assert {t["pham_vi"] for t in cac_trang} == {"hop_nhat"}
    assert pipeline["extract"]["so_trang_loi"] == 0
    nhat_ky = pd.read_csv(pipeline["interim"] / "extract_log.csv")
    assert (nhat_ky["so_trang_pdf"] == nhat_ky["so_dong_ghi"]).all()


def test_extract_bang_tho_co_o_ma_so(pipeline):
    """Trang bảng cân đối phải bóc được bảng thô có hàng chứa mã số."""
    trang_bs = next(t for t in fp.doc_jsonl(pipeline["interim"] / "pages.jsonl")
                    if t["tep"].startswith("TEST_2024") and t["trang"] == 1)
    assert trang_bs["bang_tho"], "không bóc được bảng"
    hang = [h for b in trang_bs["bang_tho"] for h in b]
    assert any(len(h) >= 5 and h[1] == "270" for h in hang)


def test_extract_trang_scan_goi_ocr(tmp_path):
    """Trang không có lớp chữ phải được chuyển sang hàm OCR và ghi nguon_trich='ocr' cùng độ tin cậy."""
    pdf = tmp_path / "SCAN_2024_hop_nhat_bctc.pdf"
    tao_pdf_trang_scan(pdf)
    cac_trang, loi = fp.trich_xuat_pdf(pdf, fp.doc_ten_tep(pdf.name), ham_ocr=lambda anh: ("dòng OCR giả", 0.91))
    assert not loi and len(cac_trang) == 1
    assert cac_trang[0]["nguon_trich"] == "ocr" and cac_trang[0]["do_tin_cay_ocr"] == 0.91
    assert cac_trang[0]["van_ban"] == "dòng OCR giả"


def test_extract_trang_scan_khong_co_ocr_van_ghi_dong(tmp_path):
    """Không có OCR thì trang scan bị ghi nhận lỗi nhưng vẫn có đủ một dòng (số dòng = số trang)."""
    pdf = tmp_path / "SCAN_2024_hop_nhat_bctc.pdf"
    tao_pdf_trang_scan(pdf)
    cac_trang, loi = fp.trich_xuat_pdf(pdf, fp.doc_ten_tep(pdf.name), ham_ocr=None)
    assert len(cac_trang) == 1 and cac_trang[0]["nguon_trich"] == "loi" and len(loi) == 1


# ---------------------------------------------------------------------------
# Kiểm thử bước clean
# ---------------------------------------------------------------------------
@pytest.fixture(scope="session")
def items(pipeline):
    """Đọc financial_items.csv do bước clean sinh ra."""
    return fp.doc_items(pipeline["processed"] / "financial_items.csv")


def test_clean_cot_dung_quy_dinh(pipeline):
    """financial_items.csv phải có đúng các cột đã chốt, theo đúng thứ tự."""
    cot = list(pd.read_csv(pipeline["processed"] / "financial_items.csv", nrows=0).columns)
    assert cot == fp.COT_FINANCIAL_ITEMS


def test_clean_gia_tri_dung_voi_du_lieu_goc(items):
    """Mọi giá trị đọc ra từ PDF phải bằng đúng số liệu giả lập đã dùng để sinh PDF, ở cả kỳ này lẫn kỳ trước."""
    sai = []
    for r in items.itertuples():
        mong_doi = tinh_bctc(int(r.ky))[r.bao_cao][r.ma_so]
        if r.gia_tri_chuan != mong_doi:
            sai.append((r.tep, r.bao_cao, r.ma_so, r.ky, r.gia_tri_chuan, mong_doi))
    assert not sai, sai[:5]
    assert not items["co_loi"].any()
    assert set(items["don_vi"]) == {"dong"}


def test_clean_du_chi_tieu(items):
    """Báo cáo 2024 phải cho đủ chỉ tiêu BS (38), IS (21), CF (12) ở kỳ 2024; tương tự kỳ 2023."""
    n24 = items[(items["tep"].str.startswith("TEST_2024")) & (items["ky"] == "2024")].groupby("bao_cao").size()
    assert n24.to_dict() == {"BS": len(THU_TU_BS_TS) + len(THU_TU_BS_NV), "IS": len(THU_TU_IS),
                             "CF": len(THU_TU_CF)}
    assert set(items["ky"]) == {"2022", "2023", "2024"}


def test_clean_chua_anh_xa_rong(pipeline):
    """Mọi chỉ tiêu trong báo cáo giả lập đều có trong từ điển nên danh sách chưa ánh xạ phải rỗng."""
    assert len(pd.read_csv(pipeline["processed"] / "chua_anh_xa.csv")) == 0


def test_clean_chunks(pipeline):
    """Thuyết minh phải được cắt theo tiêu đề, có trang nguồn, và bỏ tên công ty/số trang lặp ở đầu/cuối trang."""
    chunks = fp.doc_jsonl(pipeline["processed"] / "chunks.jsonl")
    cac_muc = [c["muc_thuyet_minh"] for c in chunks if c["tep"].startswith("TEST_2024")]
    for mong_doi in ("1. THÔNG TIN KHÁI QUÁT", "2. CƠ SỞ LẬP BÁO CÁO TÀI CHÍNH", "3. CÁC CHÍNH SÁCH KẾ TOÁN QUAN TRỌNG",
                     "4. TIỀN VÀ CÁC KHOẢN TƯƠNG ĐƯƠNG TIỀN", "5. VAY VÀ NỢ THUÊ TÀI CHÍNH"):
        assert mong_doi in cac_muc, cac_muc
    assert all("CÔNG TY CỔ PHẦN TEST" not in c["van_ban"] for c in chunks)
    assert all(c["trang_bat_dau"] <= c["trang_ket_thuc"] for c in chunks)
    assert len({c["chunk_id"] for c in chunks}) == len(chunks)
    c5 = next(c for c in chunks if c["muc_thuyet_minh"].startswith("5.") and c["tep"].startswith("TEST_2024"))
    assert c5["trang_bat_dau"] == pipeline["so_trang"][2024]  # trang cuối của PDF


def test_clean_ocr_path_van_ban_loi_so(tmp_path):
    """Trang OCR (chỉ có văn bản, số bị nhầm ký tự) vẫn dựng được financial_items kèm lý do sửa và độ tin cậy thấp."""
    van_ban = ("BẢNG CÂN ĐỐI KẾ TOÁN\nĐơn vị tính: VND\n"
               "Tiền và các khoản tương đương tiền  110  5  12O.345  10.000\n"
               "Hàng tồn kho  140  6  45,678  (1.000)\n"
               "Tổng cộng tài sản  270  1.234.567  -\n")
    trang = {"ma_dn": "SCAN", "ky": "2024", "pham_vi": "hop_nhat", "tep": "SCAN_2024_hop_nhat_bctc.pdf", "trang": 1,
             "nguon_trich": "ocr", "van_ban": van_ban, "bang_tho": [], "do_tin_cay_ocr": 0.95}
    df, nhat_ky, _ = fp.tao_financial_items([trang], fp.tao_mapping_mac_dinh())
    gt = {(r.ma_so, r.ky): r for r in df.itertuples()}
    assert gt[("110", "2024")].gia_tri_chuan == 120345 and gt[("110", "2024")].do_tin_cay == 0.7
    assert gt[("110", "2023")].gia_tri_chuan == 10000
    assert gt[("140", "2024")].gia_tri_chuan == 45678 and gt[("140", "2024")].do_tin_cay == 0.6
    assert gt[("140", "2023")].gia_tri_chuan == -1000
    assert gt[("270", "2023")].gia_tri_chuan == 0
    assert gt[("110", "2024")].gia_tri_goc == "12O.345", "phải giữ nguyên giá trị gốc"
    assert len(nhat_ky) >= 2 and (nhat_ky["ly_do_sua"] != "").all()


# ---------------------------------------------------------------------------
# Kiểm thử bước validate
# ---------------------------------------------------------------------------
def test_can_doi_du_lieu_sach_deu_dat(items):
    """Dữ liệu giả lập cân đối sẵn thì mọi quy tắc phải 'dat' (không có 'lech')."""
    kq = fp.kiem_tra_can_doi(items)
    assert len(kq) > 0
    assert (kq["ket_qua"] == "lech").sum() == 0, kq[kq["ket_qua"] == "lech"]
    assert set(kq["quy_tac"]) >= {"BS01", "BS02", "BS03", "BS04", "BS05", "BS06", "IS01", "IS03", "IS06", "IS07",
                                  "CF01", "CF02", "X01"}


def test_can_doi_bat_dung_loi_co_y(items):
    """Chèn lỗi cố ý vào tổng tài sản và giá vốn: engine phải bắt đúng đúng các quy tắc liên quan, không tự sửa số."""
    bi_hong = items.copy()
    chi_so = bi_hong[(bi_hong["bao_cao"] == "BS") & (bi_hong["ma_so"] == "270") & (bi_hong["ky"] == "2024")
                     & bi_hong["tep"].str.startswith("TEST_2024")].index
    bi_hong.loc[chi_so, "gia_tri_chuan"] += 5_000_000
    chi_so_gv = bi_hong[(bi_hong["bao_cao"] == "IS") & (bi_hong["ma_so"] == "11") & (bi_hong["ky"] == "2024")
                        & bi_hong["tep"].str.startswith("TEST_2024")].index
    bi_hong.loc[chi_so_gv, "gia_tri_chuan"] -= 7_000_000
    kq = fp.kiem_tra_can_doi(bi_hong)
    lech = set(kq[(kq["ket_qua"] == "lech") & (kq["ky"] == "2024")]["quy_tac"])
    assert {"BS01", "BS02", "IS02"} <= lech
    assert "BS03" not in lech and "BS04" not in lech
    chenh = kq[(kq["quy_tac"] == "BS01") & (kq["ky"] == "2024")].iloc[0]["chenh_lech"]
    assert chenh == pytest.approx(5_000_000)
    assert items.loc[chi_so, "gia_tri_chuan"].iloc[0] == tinh_bctc(2024)["BS"]["270"], "dữ liệu gốc không bị đổi"


def test_dau_ky_cuoi_ky_truoc(items):
    """Số cuối kỳ 2023 (báo cáo 2023) phải khớp số đầu kỳ ghi trong báo cáo 2024; thêm một chỉ tiêu hồi tố thì bị lệch."""
    kq = fp.kiem_tra_dau_ky_cuoi_ky_truoc(items)
    assert len(kq) > 30 and (kq["ket_qua"] == "dat").all()
    hoi_to = items.copy()
    idx = hoi_to[(hoi_to["tep"].str.startswith("TEST_2024")) & (hoi_to["ky"] == "2023")
                 & (hoi_to["bao_cao"] == "BS") & (hoi_to["ma_so"] == "131")].index
    hoi_to.loc[idx, "gia_tri_chuan"] += 1_000_000
    kq2 = fp.kiem_tra_dau_ky_cuoi_ky_truoc(hoi_to)
    lech = kq2[kq2["ket_qua"] == "lech"]
    assert len(lech) == 1 and "131" in lech.iloc[0]["chi_tieu"]


def test_chi_so_khop_tinh_tay(items):
    """ROE, ROA, ROS, gross margin, current ratio, D/E, vòng quay, DuPont phải khớp phép tính tay từ số liệu gốc."""
    r = fp.tinh_chi_so(items)
    gt = {x.ten_chi_so: x for x in r[(r["ky"] == "2024") & (r["pham_vi"] == "hop_nhat")].itertuples()}
    n24, n23 = tinh_bctc(2024), tinh_bctc(2023)
    lnst, dt = n24["IS"]["60"], n24["IS"]["10"]
    vcsh_bq = (n24["BS"]["400"] + n23["BS"]["400"]) / 2
    ts_bq = (n24["BS"]["270"] + n23["BS"]["270"]) / 2
    htk_bq = (n24["BS"]["140"] + n23["BS"]["140"]) / 2
    assert gt["roe"].gia_tri == pytest.approx(lnst / vcsh_bq)
    assert gt["roa"].gia_tri == pytest.approx(lnst / ts_bq)
    assert gt["ros"].gia_tri == pytest.approx(lnst / dt)
    assert gt["gross_margin"].gia_tri == pytest.approx(n24["IS"]["20"] / dt)
    assert gt["current_ratio"].gia_tri == pytest.approx(n24["BS"]["100"] / n24["BS"]["310"])
    assert gt["d_e"].gia_tri == pytest.approx(n24["BS"]["300"] / n24["BS"]["400"])
    assert gt["vong_quay_hang_ton_kho"].gia_tri == pytest.approx(n24["IS"]["11"] / htk_bq)
    assert gt["dupont_roe"].gia_tri == pytest.approx(gt["roe"].gia_tri)
    assert gt["dupont_roe"].ghi_chu is None or pd.isna(gt["dupont_roe"].ghi_chu) or gt["dupont_roe"].ghi_chu == ""
    ebitda = n24["IS"]["50"] + n24["IS"]["23"] + n24["CF"]["02"]
    assert gt["ebitda"].gia_tri == pytest.approx(ebitda) and gt["ebitda"].trang_thai == "uoc_tinh"
    no_rong = n24["BS"]["320"] + n24["BS"]["338"] - n24["BS"]["110"]
    assert gt["net_debt_ebitda"].gia_tri == pytest.approx(no_rong / ebitda)
    assert gt["ky_thu_tien_binh_quan"].trang_thai == "uoc_tinh"
    assert gt["ccc"].trang_thai == "uoc_tinh"


def test_chi_so_thieu_so_dau_ky_thi_khong_xac_dinh(items):
    """Kỳ 2022 không có số cuối 2021 nên các chỉ số dùng số bình quân phải là 'khong_xac_dinh', không đoán số."""
    r = fp.tinh_chi_so(items)
    k22 = r[r["ky"] == "2022"].set_index("ten_chi_so")
    assert k22.loc["roe", "trang_thai"] == "khong_xac_dinh" and pd.isna(k22.loc["roe", "gia_tri"])
    assert k22.loc["ros", "trang_thai"] == "tinh_duoc"


def test_chia_an_toan_mau_so_bang_0():
    """Mẫu số bằng 0 hoặc thiếu số liệu không được trả về tỷ lệ."""
    assert fp._chia(10, 0)[0] is None and fp._chia(None, 5)[0] is None and fp._chia(10, 4)[0] == 2.5


# ---------------------------------------------------------------------------
# Kiểm thử đáp án chuẩn và đo độ chính xác
# ---------------------------------------------------------------------------
def tao_dap_an_dung(ky: int = 2024) -> pd.DataFrame:
    """Đáp án chuẩn hoàn hảo cho một năm, lấy trực tiếp từ số liệu giả lập."""
    hang = []
    thu_tu = {"BS": THU_TU_BS_TS + THU_TU_BS_NV, "IS": THU_TU_IS, "CF": THU_TU_CF}
    for loai, cac_ma in thu_tu.items():
        for ma in cac_ma:
            hang.append({"ma_dn": "TEST", "ky": str(ky), "pham_vi": "hop_nhat", "bao_cao": loai, "ma_so": ma,
                         "ten_chi_tieu": TEN[f"{loai}:{ma}"], "gia_tri_dap_an": tinh_bctc(ky)[loai][ma],
                         "don_vi": "dong", "trang_goc": 1})
    return pd.DataFrame(hang, columns=fp.COT_DAP_AN)


def test_do_chinh_xac_100_phan_tram_khi_dung(items, pipeline):
    """Đáp án trùng pipeline thì mọi dòng 'khop', không thiếu, không thừa (trong kỳ có đáp án)."""
    cac_trang = fp.doc_jsonl(pipeline["interim"] / "pages.jsonl")
    kq = fp.so_sanh_voi_dap_an(items, tao_dap_an_dung(2024), cac_trang)
    assert (kq["chi_tiet"]["ket_qua"] == "khop").all()
    assert kq["theo_bao_cao"]["ti_le_dung"].tolist() == [1.0, 1.0, 1.0]
    assert set(kq["theo_nguon_trich"]["nguon_trich"]) == {"text"}
    assert kq["thua"].empty


def test_do_chinh_xac_phat_hien_sai_va_thieu(items, pipeline):
    """Làm sai 2 giá trị đáp án và xóa 1 giá trị khỏi pipeline: báo cáo phải đếm đúng 2 sai, 1 thiếu theo từng nhóm."""
    cac_trang = fp.doc_jsonl(pipeline["interim"] / "pages.jsonl")
    dap_an = tao_dap_an_dung(2024)
    dap_an.loc[(dap_an["bao_cao"] == "BS") & (dap_an["ma_so"] == "270"), "gia_tri_dap_an"] += 1_000_000
    dap_an.loc[(dap_an["bao_cao"] == "IS") & (dap_an["ma_so"] == "60"), "gia_tri_dap_an"] -= 50_000_000
    thieu = items[~((items["bao_cao"] == "CF") & (items["ma_so"] == "70") & (items["ky"] == "2024"))]
    kq = fp.so_sanh_voi_dap_an(thieu, dap_an, cac_trang)
    th = kq["theo_bao_cao"].set_index("bao_cao")
    assert th.loc["BS", "sai"] == 1 and th.loc["IS", "sai"] == 1 and th.loc["CF", "thieu"] == 1
    assert th.loc["BS", "ti_le_dung"] == pytest.approx(1 - 1 / 38, abs=1e-4)  # tỷ lệ được làm tròn 4 chữ số


def test_do_chinh_xac_doi_don_vi(items):
    """Đáp án nhập theo triệu đồng vẫn so khớp được với pipeline tính theo đồng nhờ quy đổi đơn vị."""
    dap_an = tao_dap_an_dung(2024)
    dap_an["gia_tri_dap_an"] = dap_an["gia_tri_dap_an"] / 1_000_000
    dap_an["don_vi"] = "trieu_dong"
    kq = fp.so_sanh_voi_dap_an(items, dap_an)
    assert (kq["chi_tiet"]["ket_qua"] == "khop").all()


def test_ghi_bao_cao_xlsx(items, pipeline, tmp_path):
    """Báo cáo độ chính xác ghi ra Excel có đủ các sheet và có ghi chú không gộp một tỷ lệ duy nhất."""
    kq = fp.so_sanh_voi_dap_an(items, tao_dap_an_dung(2024), fp.doc_jsonl(pipeline["interim"] / "pages.jsonl"))
    duong = tmp_path / "bao_cao.xlsx"
    fp.ghi_bao_cao_do_chinh_xac(duong, kq)
    x = pd.ExcelFile(duong)
    assert {"Theo_bao_cao", "Theo_nguon_trich", "Theo_ky", "Chi_tiet_sai", "Chi_tiet_thieu", "Thua", "Ghi_chu"} <= set(
        x.sheet_names)


def test_lay_mau_kiem_tra_cheo_15_phan_tram():
    """Mẫu kiểm tra chéo ~15%, phân tầng theo (kỳ, loại báo cáo), tái lập được nhờ hạt giống cố định."""
    dap_an = pd.concat([tao_dap_an_dung(2023), tao_dap_an_dung(2024)], ignore_index=True)
    m1 = fp.chon_mau_kiem_tra_cheo(dap_an, 0.15)
    m2 = fp.chon_mau_kiem_tra_cheo(dap_an, 0.15)
    assert m1[["ky", "bao_cao", "ma_so"]].equals(m2[["ky", "bao_cao", "ma_so"]])
    assert set(zip(m1["ky"], m1["bao_cao"])) == {(k, b) for k in ("2023", "2024") for b in fp.LOAI_BAO_CAO}
    assert 0.12 <= len(m1) / len(dap_an) <= 0.22
    assert {"nguoi_kiem_tra", "gia_tri_theo_bao_cao_goc", "ket_luan"} <= set(m1.columns)


def test_tao_mau_dap_an_va_doc_lai(tmp_path):
    """Mẫu đáp án trống tạo được; sau khi điền một vài giá trị thì đọc lại chỉ giữ dòng đã có giá trị."""
    duong = tmp_path / "mau.xlsx"
    n = fp.tao_mau_dap_an(duong, fp.tao_mapping_mac_dinh(), "FPT", ["2023", "2024"], "hop_nhat")
    df = pd.read_excel(duong, dtype=object)
    assert n == len(df) and list(df.columns) == fp.COT_DAP_AN
    df.loc[0, "gia_tri_dap_an"] = 123
    df.loc[1, "gia_tri_dap_an"] = 456
    df.to_excel(duong, index=False)
    doc = fp.doc_dap_an(duong)
    assert len(doc) == 2 and doc["gia_tri_dap_an"].tolist() == [123, 456]


# ---------------------------------------------------------------------------
# Kiểm thử dòng lệnh chạy trọn chuỗi
# ---------------------------------------------------------------------------
def test_cli_chay_het(tmp_path):
    """Chạy `chay-het` bằng CLI (đường dẫn truyền tường minh) trên PDF giả lập, có đáp án chuẩn: ra đủ tệp và 100% khớp."""
    raw = tmp_path / "raw" / "TEST"
    raw.mkdir(parents=True)
    for nam in (2023, 2024):
        tao_pdf_bctc(raw / f"TEST_{nam}_hop_nhat_bctc.pdf", nam)
    dap_an = tmp_path / "gt" / "TEST_GroundTruth.xlsx"
    dap_an.parent.mkdir(parents=True)
    tao_dap_an_dung(2024).to_excel(dap_an, index=False)
    ma = tmp_path / "cfg" / "vas_mapping.json"

    assert fp.main(["tao-mapping", "--mapping", str(ma)]) == 0
    assert fp.main(["tao-mapping", "--mapping", str(ma)]) == 1, "không ghi đè khi chưa có --ghi-de"
    assert fp.main(["chay-het", "--raw", str(tmp_path / "raw"), "--interim", str(tmp_path / "interim"),
                    "--out", str(tmp_path / "processed"), "--mapping", str(ma),
                    "--danh-muc", str(tmp_path / "khong_co.csv"), "--dap-an", str(dap_an)]) == 0
    p = tmp_path / "processed"
    for ten in ("financial_items.csv", "chunks.jsonl", "ocr_fix_log.csv", "chua_anh_xa.csv", "co_can_doi.csv",
                "ratios.csv", "bao_cao_do_chinh_xac.xlsx"):
        assert (p / ten).exists(), ten
    assert (tmp_path / "interim" / "pages.jsonl").exists() and (tmp_path / "interim" / "extract_log.csv").exists()
    chi_tiet = pd.read_excel(p / "bao_cao_do_chinh_xac.xlsx", sheet_name="Theo_bao_cao")
    assert chi_tiet["ti_le_dung"].tolist() == [1.0, 1.0, 1.0]
    assert fp.main(["lay-mau", "--dap-an", str(dap_an), "--out", str(tmp_path / "mau.xlsx")]) == 0
    assert fp.main(["tao-mau-dap-an", "--ma-dn", "FPT", "--ky", "2024", "--mapping", str(ma),
                    "--out", str(tmp_path / "mau_trong.xlsx")]) == 0

