const DASH = '—';
const ok = (v) => v !== null && v !== undefined && v !== '' && Number.isFinite(Number(v));

/** 1234567.891 -> "1.234.567,89" (kiểu Việt Nam). */
export function soVN(v, soLe = 2) {
  if (!ok(v)) return DASH;
  return Number(v).toLocaleString('de-DE', { minimumFractionDigits: soLe, maximumFractionDigits: soLe });
}

/** 0.2534 -> "25,34%". */
export function phanTram(v, soLe = 2) {
  return ok(v) ? `${soVN(Number(v) * 100, soLe)}%` : DASH;
}

/** Đồng -> "62.848,79 tỷ đồng". */
export function tyDong(dong, soLe = 2) {
  return ok(dong) ? `${soVN(Number(dong) / 1e9, soLe)} tỷ đồng` : DASH;
}

/** Số đã ở đơn vị tỷ đồng. */
export function tyDongSan(v, soLe = 2) {
  return ok(v) ? `${soVN(v, soLe)} tỷ đồng` : DASH;
}

export function lan(v, soLe = 2) {
  return ok(v) ? `${soVN(v, soLe)} lần` : DASH;
}

/** Định dạng theo đơn vị mà backend ghi trong ratios. */
export function theoDonVi(v, donVi) {
  if (!ok(v)) return DASH;
  switch (donVi) {
    case 'ti_le': return phanTram(v);
    case 'lan': return lan(v);
    case 'ngay': return `${soVN(v, 1)} ngày`;
    case 'dong': return tyDong(v);
    case 'dong_tren_co_phieu': return `${soVN(v, 0)} đồng/cp`;
    default: return soVN(v);
  }
}

export function ngayGio(iso) {
  if (!iso) return DASH;
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? DASH : d.toLocaleString('vi-VN');
}

export const TEN_NHOM = {
  sinh_loi: 'Sinh lời', thanh_khoan: 'Thanh khoản', don_bay: 'Đòn bẩy', van_hanh: 'Vận hành', tang_truong: 'Tăng trưởng',
};

/** Gán chỉ số vào nhóm hiển thị theo tên. */
export function nhomChiSo(ten) {
  if (/^(roe|roa|ros|gross|operating|ebitda_margin|eps|ban_hang|quan_ly|thue_suat|dupont)/.test(ten)) return 'sinh_loi';
  if (/^(current|quick|cash|interest)/.test(ten)) return 'thanh_khoan';
  if (/^(d_e|debt|vay_tren|net_debt)/.test(ten)) return 'don_bay';
  if (/^tang_truong/.test(ten)) return 'tang_truong';
  return 'van_hanh';
}
