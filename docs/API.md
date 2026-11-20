# FinAI - Danh sách API đã chốt (v1)

Quy ước chung
- Gốc: `http://localhost:8000`, mọi đường dẫn bắt đầu bằng `/api/v1`. Tài liệu tự sinh: `/docs`.
- `ma_dn` viết hoa (FPT, VNM...), `ky` là năm (số nguyên). Chưa có dữ liệu → HTTP 404/503 kèm `{"detail": "..."}`.
- Số tiền trong `items` tính bằng **đồng**; trong `scenario`/`summary` tính bằng **tỷ đồng**.
- Tỷ lệ (ROE, biên...) là số thập phân (0.25 = 25%).
- Mỗi API thuộc đúng một module backend (`modules/<tên>/routers.py`); `main.py` chỉ gắn router.

| # | Method | Đường dẫn | Module | Mục đích |
|---|--------|-----------|--------|----------|
| 1 | GET | `/api/v1/health` | system | Trạng thái API, LLM, dữ liệu |
| 2 | GET | `/api/v1/danh-muc` | catalog | `{ma_dn: [các năm]}` |
| 3 | GET | `/api/v1/items` | catalog | Chỉ tiêu BCTC đã chuẩn hóa |
| 4 | GET | `/api/v1/ratios` | catalog | Bộ chỉ số tài chính (dạng dài) |
| 5 | GET | `/api/v1/standards` | standards | Danh sách chuẩn mực VAS / IFRS / US GAAP |
| 6 | POST | `/api/v1/standards/normalize` | standards | Đưa nhãn chỉ tiêu về mã chuẩn nội bộ |
| 7 | POST | `/api/v1/extract/upload` | extract | Tải lên PDF / Excel BCTC |
| 8 | GET | `/api/v1/extract/files` | extract | Danh sách tệp đã tải lên |
| 9 | POST | `/api/v1/pipeline/run` | pipeline | Chạy extract → clean → validate (nền) |
| 10 | GET | `/api/v1/pipeline/status` | pipeline | Trạng thái lần chạy gần nhất |
| 11 | GET | `/api/v1/validate/can-doi` | validate | Kiểm tra cân đối / mâu thuẫn dữ liệu |
| 12 | GET | `/api/v1/analysis/dupont` | analysis | DuPont + động lực ROE |
| 13 | GET | `/api/v1/analysis/trend` | analysis | Phân tích ngang (YoY) |
| 14 | GET | `/api/v1/analysis/structure` | analysis | Phân tích dọc (tỷ trọng) |
| 15 | GET | `/api/v1/analysis/benchmark` | analysis | Đối sánh với đối thủ / trung bình ngành |
| 16 | GET | `/api/v1/risk/scores` | risk | Altman Z-Score, Beneish M-Score |
| 17 | GET | `/api/v1/alerts` | alerts | Cảnh báo sớm theo quy tắc |
| 18 | GET | `/api/v1/scenario/base` | scenario | Dữ liệu cơ sở của mô phỏng |
| 19 | POST | `/api/v1/scenario` | scenario | Mô phỏng độ nhạy 3 biến |
| 20 | GET | `/api/v1/summary` | summary | Tóm tắt điều hành 1 trang |
| 21 | POST | `/api/v1/rag/chat` | rag | Hỏi đáp tiếng Việt có trích dẫn |
| 22 | GET | `/api/v1/rag/stats` | rag | Thống kê kho vector |

## Chi tiết

### 1. GET /health
`{"trang_thai":"ok"|"suy_giam","llm":{"san_sang":bool,"co_mo_hinh":bool,"mo_hinh":str,"loi":str},"du_lieu":{"items":bool,"ratios":bool,"can_doi":bool}}`

### 2. GET /danh-muc
`{"FPT":[2023,2024,2025],"VNM":[2023,2024,2025]}`

### 3. GET /items?ma_dn&ky&bao_cao(BS|IS|CF)
Mảng `{ma_dn,ky,pham_vi,bao_cao,ma_so,ten_chi_tieu,gia_tri_goc,gia_tri_chuan,don_vi,tep,trang,do_tin_cay,co_loi,ly_do_sua}`.

### 4. GET /ratios?ma_dn&ky&pham_vi
Mảng `{ma_dn,ky,pham_vi,ten_chi_so,gia_tri|null,don_vi,trang_thai("tinh_duoc"|"uoc_tinh"|"khong_xac_dinh"),ma_cong_thuc,nguon_dau_vao,ghi_chu}`.

### 5. GET /standards
`[{"ma":"VAS","ten":"Chuẩn mực kế toán Việt Nam","muc_do_ho_tro":"day_du"|"khung","ghi_chu":str}, ...]`

### 6. POST /standards/normalize
Body `{"chuan_muc":"VAS"|"IFRS"|"US_GAAP","bao_cao":"BS"|"IS"|"CF","nhan":str,"ma_so":str|null}`
→ `{"chuan_muc","nhan","ma_chuan":"BS:131"|null,"ten_chuan":str|null,"do_tin_cay":0..1,"cach_khop":str,"ghi_chu":str}`

### 7. POST /extract/upload  (multipart/form-data)
Trường: `file` (.pdf/.xlsx/.xls), `ma_dn`, `ky`, `pham_vi` (`hop_nhat`|`rieng_le`, mặc định `hop_nhat`).
→ `{"ten_tep":"FPT_2024_hop_nhat_bctc.pdf","dinh_dang":"pdf"|"excel","kich_thuoc":int,"ma_dn","ky","pham_vi"}`

### 8. GET /extract/files
`[{"ten_tep","ma_dn","ky","pham_vi","dinh_dang","kich_thuoc"}]`

### 9. POST /pipeline/run
Body `{"dap_an":str|null}` → HTTP 202 `{"trang_thai":"dang_chay","bat_dau":iso}`. Đang chạy rồi → 409.

### 10. GET /pipeline/status
`{"trang_thai":"chua_chay"|"dang_chay"|"xong"|"loi","buoc_hien_tai":"extract"|"clean"|"validate"|null,"bat_dau":iso|null,"ket_thuc":iso|null,"thong_ke":{"extract":{},"clean":{},"validate":{}},"loi":str|null}`

### 11. GET /validate/can-doi?ma_dn&ky&ket_qua(dat|lech|thieu_du_lieu)
Mảng `{ma_dn,ky,pham_vi,quy_tac,chi_tieu,gia_tri_a,gia_tri_b,chenh_lech,dung_sai,ket_qua}`.

### 12. GET /analysis/dupont?ma_dn&ky
```
{"ma_dn","ky","roe":float|null,"roe_truoc":float|null,
 "nhan_to":[{"ma":"bien_loi_nhuan"|"vong_quay_tai_san"|"don_bay_tai_chinh","ten":str,"gia_tri":float|null,"gia_tri_truoc":float|null,
             "thay_doi_tuong_doi":float|null,"dong_gop_vao_roe":float|null}],
 "dong_luc_chinh":{"ma":str,"ten":str,"nhan_xet":str}|null,
 "ghi_chu":str}
```
`dong_gop_vao_roe` = phần ROE tăng/giảm do nhân tố đó (phân rã logarit, tổng ≈ ROE − ROE_trước).

### 13. GET /analysis/trend?ma_dn&ky&bao_cao(BS|IS|CF)
Mảng `{ma_so,ten_chi_tieu,gia_tri,gia_tri_truoc,chenh_lech,ty_le_thay_doi|null}` (đồng; so với năm `ky-1`). Dữ liệu là báo cáo năm nên chỉ có YoY.

### 14. GET /analysis/structure?ma_dn&ky&bao_cao
`{"co_so":{"ma_so":"270"|"10","ten":str,"gia_tri":float},"dong":[{ma_so,ten_chi_tieu,gia_tri,ty_trong}]}` (BS lấy 270 làm cơ sở; IS/CF lấy 10).

### 15. GET /analysis/benchmark?ma_dn&ky&peers=VNM,FPT
`peers` bỏ trống → tất cả doanh nghiệp còn lại trong danh mục.
```
{"ma_dn","ky","peers":[str],"chi_so":[{"ten_chi_so","nhom":"sinh_loi"|"thanh_khoan"|"don_bay"|"van_hanh"|"tang_truong",
  "gia_tri":float|null,"trung_binh_peers":float|null,"chenh_lech":float|null,"xep_hang":int|null,"tren_tong":int,"danh_gia":"tot_hon"|"kem_hon"|"tuong_duong"|"khong_so_sanh"}]}
```

### 16. GET /risk/scores?ma_dn&ky
```
{"ma_dn","ky",
 "altman":{"mo_hinh":"Z''-Score (phi sản xuất / thị trường mới nổi)","z":float|null,"vung":"an_toan"|"vung_xam"|"nguy_co_cao"|null,
           "thanh_phan":[{"ma","ten","gia_tri","he_so"}],"thieu":[str],"ghi_chu":str},
 "beneish":{"m":float|null,"nguong":-1.78,"ket_luan":"co_dau_hieu_thao_tung"|"it_kha_nang"|null,
            "chi_so":[{"ma":"DSRI"|"GMI"|"AQI"|"SGI"|"DEPI"|"SGAI"|"LVGI"|"TATA","gia_tri":float|null}],"thieu":[str],"ghi_chu":str}}
```

### 17. GET /alerts?ma_dn&ky
`{"ma_dn","ky","canh_bao":[{"quy_tac","muc_do":"HIGH"|"MEDIUM"|"INFO","gia_tri","nguon","mo_ta"}],"dau_vao":{...}}`

### 18. GET /scenario/base?ma_dn&ky
`{"base_data":{doanh_thu,cogs,lntt,chi_phi_lai,du_no_vay,khau_hao,chi_phi_co_dinh,thue_suat_hieu_dung},"thieu":[str],"suy_ra":[str],"nguon":str}` (tỷ đồng)

### 19. POST /scenario
Body `{"ma_dn","ky","delta_interest":0,"delta_material":0,"delta_fx":0,"ty_trong_nvl":1,"vi_the_ngoai_te_rong":0,"tax_rate":null,"ghi_de":{}}`
→ `{"ma_dn","ky","base_data","suy_ra","nhap_tay","ket_qua":{base_lntt,new_lntt,delta_lntt,new_lnst,delta_lnst,cfo_du_bao,break_even_point,thue_suat,tornado_data:[{bien_so,delta_lntt,muc_do_anh_huong}],gia_dinh:[str]}}`. Thiếu dữ liệu cơ sở → 422 `{"detail":{"thong_bao","thieu","base_data"}}`.

### 20. GET /summary?ma_dn&ky&dung_llm=false
`{"ma_dn","ky","summary_text":markdown,"word_count","trong_khoang_350_450","audit_passed","audit_log":[{metric,val_text,status}],"nguon_van_ban":"mau"|"llm","viet_lai":str}`

### 21. POST /rag/chat
Body `{"cau_hoi":str,"ma_dn":str|null,"ky":int|null,"k":5}` → `{"cau_hoi","tra_loi":str,"trich_dan":[{chunk_id,ma_dn,ky,trang_bat_dau,trang_ket_thuc,muc,cac_muc,tep,diem_tin_cay}],"so_lieu_su_dung":[...],"gia_dinh":[str],"da_kiem_so":bool|null,"canh_bao_so":[str],"llm_ok":bool|null,"can_lam_ro":str|null}`

### 22. GET /rag/stats
`{"ton_tai":bool,"tong":int,"mo_hinh":str,"theo_dn_ky":{"FPT-2024":int},"theo_loai":{}}` (`{"ton_tai":false}` nếu chưa nạp).
