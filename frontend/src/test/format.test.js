import { describe, it, expect } from 'vitest';
import { soVN, phanTram, tyDong, lan, theoDonVi, nhomChiSo } from '../utils/format.js';

describe('format', () => {
  it('số kiểu Việt Nam', () => {
    expect(soVN(1234567.891)).toBe('1.234.567,89');
    expect(soVN(null)).toBe('—');
    expect(soVN('abc')).toBe('—');
  });
  it('phần trăm, tỷ đồng, lần', () => {
    expect(phanTram(0.2534)).toBe('25,34%');
    expect(tyDong(62848794351367)).toBe('62.848,79 tỷ đồng');
    expect(lan(1.5)).toBe('1,50 lần');
    expect(phanTram(undefined)).toBe('—');
  });
  it('theo đơn vị và nhóm', () => {
    expect(theoDonVi(0.1, 'ti_le')).toBe('10,00%');
    expect(theoDonVi(45.55, 'ngay')).toBe('45,6 ngày');
    expect(nhomChiSo('roe')).toBe('sinh_loi');
    expect(nhomChiSo('current_ratio')).toBe('thanh_khoan');
    expect(nhomChiSo('tang_truong_doanh_thu')).toBe('tang_truong');
  });
});
