export function chiSoTheoTen(rows) {
  const m = {};
  (rows || []).forEach((r) => { if (!(r.ten_chi_so in m) || m[r.ten_chi_so].gia_tri == null) m[r.ten_chi_so] = r; });
  return m;
}

export const NHAN_CHI_SO = {
  roe: 'ROE', roa: 'ROA', ros: 'ROS (biên lợi nhuận ròng)', gross_margin: 'Biên lợi nhuận gộp', operating_margin: 'Biên lợi nhuận hoạt động',
  ebitda_margin: 'Biên EBITDA', ebitda: 'EBITDA', eps_co_ban: 'EPS cơ bản', current_ratio: 'Thanh toán hiện hành', quick_ratio: 'Thanh toán nhanh',
  cash_ratio: 'Thanh toán tiền mặt', interest_coverage: 'Khả năng trả lãi vay', d_e: 'Nợ / Vốn chủ', debt_to_assets: 'Nợ / Tổng tài sản',
  vay_tren_von_chu: 'Vay / Vốn chủ', net_debt_ebitda: 'Nợ ròng / EBITDA', net_debt_ebitda_gom_dau_tu_ngan_han: 'Nợ ròng / EBITDA (gồm đầu tư ngắn hạn)',
  vong_quay_hang_ton_kho: 'Vòng quay hàng tồn kho', so_ngay_ton_kho: 'Số ngày tồn kho', ky_thu_tien_binh_quan: 'Kỳ thu tiền bình quân',
  so_ngay_tra_tien: 'Số ngày trả tiền', ccc: 'Chu kỳ chuyển đổi tiền mặt (CCC)', vong_quay_tai_san: 'Vòng quay tài sản', vong_quay_tscd: 'Vòng quay TSCĐ',
  tang_truong_doanh_thu: 'Tăng trưởng doanh thu', tang_truong_loi_nhuan_sau_thue: 'Tăng trưởng LNST', tang_truong_tong_tai_san: 'Tăng trưởng tổng tài sản',
  tang_truong_phai_thu_khach_hang: 'Tăng trưởng phải thu KH', tang_truong_hang_ton_kho: 'Tăng trưởng hàng tồn kho', cfo: 'Dòng tiền kinh doanh (CFO)',
  ocf_tren_lnst: 'CFO / LNST', capex: 'Chi đầu tư TSCĐ', fcf: 'Dòng tiền tự do (FCF)', fcf_margin: 'Biên FCF',
};
export const nhan = (ten) => NHAN_CHI_SO[ten] || ten.replace(/_/g, ' ');
